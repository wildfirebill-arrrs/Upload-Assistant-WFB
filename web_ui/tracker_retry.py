"""Retry the trackers that failed in a finished Web UI upload.

A retry runs ``upload.py`` again for one queue item with ``--trackers``
limited to the failed trackers. The release keeps its ``tmp/<name>`` folder,
so the new run reuses the screenshots, hosted image links and reviewed
description prepared by the first one.
"""

import json
import os
import secrets
import shlex
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

from web_ui import paths as paths_mod
from web_ui.context import console

# Options replaced by the retry's own tracker list, with the value they take.
_TRACKER_OPTIONS = frozenset({"-tk", "--trackers", "-rtk", "--trackers-remove", "-tpc", "--trackers-pass"})
# Options that would discard the prepared data or wait for a scheduled time.
_DROPPED_OPTIONS_WITH_VALUE = frozenset({"--upload-at"})
_DROPPED_FLAGS = frozenset({"-dtmp", "--delete-tmp", "-dm", "--delete-meta", "-cleanup", "--cleanup"})
# Options that turn the path into a list of releases; a retry cannot map them to one item.
_MULTI_ITEM_OPTIONS = frozenset({"--queue", "-su", "--site-upload", "--unit3d", "-sc", "--site-check"})
# Replaced by the Anonymous choice confirmed in the Web UI.
_ANON_FLAGS = frozenset({"-a", "--anon"})
# Options whose value must not reach logs or the session's event stream.
_SECRET_OPTIONS = frozenset({"--archive-password"})


def _option_name(arg: str) -> str:
    return arg.split("=", 1)[0] if arg.startswith("-") else ""


def is_retryable_args(args: Sequence[str]) -> bool:
    """Return whether a run with these arguments uploads exactly the listed paths."""
    return not any(_option_name(arg) in _MULTI_ITEM_OPTIONS for arg in args)


def strip_retry_args(args: Sequence[str], *, drop_anon: bool = False) -> list[str]:
    """Drop tracker selection and options that would discard prepared data."""
    kept: list[str] = []
    skip_value = False
    for arg in args:
        if skip_value:
            skip_value = False
            continue
        name = _option_name(arg)
        if name in _TRACKER_OPTIONS or name in _DROPPED_OPTIONS_WITH_VALUE:
            # "--trackers BLU" takes the next argument; "--trackers=BLU" does not.
            skip_value = "=" not in arg
            continue
        if name in _DROPPED_FLAGS or (drop_anon and name in _ANON_FLAGS):
            continue
        kept.append(arg)
    return kept


def execution_items(validated_path: str) -> list[tuple[str, list[str]]]:
    """Return (path, item arguments) for each item of an execution, in queue order."""
    if not paths_mod._is_generated_queue(validated_path):
        return [(validated_path, [])]
    items: list[tuple[str, list[str]]] = []
    for line in Path(validated_path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            path, *item_args = shlex.split(line)
            items.append((path, item_args))
    return items


def retry_arguments(run_args: Sequence[str], item_args: Sequence[str], trackers: Sequence[str], *, anon: bool | None = None) -> list[str]:
    """Build the retry's arguments: the run's, then the item's (which override them), then the trackers.

    ``anon`` is the Anonymous choice confirmed in the Web UI; it replaces the
    original flag. The retried trackers already passed their checks once, so
    one passing tracker is enough to upload.
    """
    drop_anon = anon is not None
    args = [*strip_retry_args(run_args, drop_anon=drop_anon), *strip_retry_args(item_args, drop_anon=drop_anon)]
    if anon:
        args.append("--anon")
    return [*args, "--trackers", ",".join(trackers), "--trackers-pass", "1"]


def record_gui_event(process_state: dict[str, object], event: Mapping[str, object]) -> None:
    """Remember what a retry needs from a GUI event: each item's name and options, and each tracker's latest result."""
    kind = event.get("kind")
    if kind == "item":
        index, total, name = event.get("index"), event.get("total"), event.get("name")
        if not isinstance(index, int) or not isinstance(name, str):
            return
        items = cast(dict[int, dict[str, object]], process_state.setdefault("retry_item_info", {}))
        info = items.setdefault(index, {})
        info["name"] = name
        info["total"] = total if isinstance(total, int) else 0
        run_options = event.get("run_options")
        if isinstance(run_options, Mapping):
            anon = cast(Mapping[str, object], run_options).get("anon")
            if isinstance(anon, bool):
                info["anon"] = anon
        return
    if kind != "tracker":
        return
    tracker, status, item = event.get("tracker"), event.get("status"), event.get("item", 1)
    if not isinstance(tracker, str) or not isinstance(status, str) or not isinstance(item, int):
        return
    results = cast(dict[tuple[int, str], tuple[str, bool]], process_state.setdefault("tracker_results", {}))
    key = (item, tracker.upper())
    previous_status, previous_accepted = results.get(key, ("", False))
    if status == "pending" and previous_status not in ("", "pending"):
        # A retry reports its trackers as pending again; keep the last terminal
        # result so an interrupted retry leaves the tracker retryable.
        return
    # A torrent ID or link on a failed result means the site accepted the upload
    # before a later step (e.g. downloading its .torrent) failed; a final
    # snapshot of the same failure may not carry them again.
    accepted = bool(event.get("torrent_id") or event.get("link")) or (status == "failed" and previous_status == "failed" and previous_accepted)
    results[key] = (status, accepted)


def failed_trackers(process_state: Mapping[str, object], item: int) -> set[str]:
    """Return the trackers whose upload failed for this item (not skipped, dupes, banned or accepted by the site)."""
    results = cast(Mapping[tuple[int, str], tuple[str, bool]], process_state.get("tracker_results") or {})
    return {tracker for (result_item, tracker), (status, accepted) in results.items() if result_item == item and status == "failed" and not accepted}


def resolve_item(process_state: Mapping[str, object], item: int) -> tuple[str, list[str], int, bool | None] | None:
    """Return (path, item arguments, reported total, confirmed anonymous) of a reported item, or None.

    The uploader numbers the items it processes, which differs from the queue
    order when a resumed queue skips finished items, so the item is matched by
    the release name it reported. None when no single retryable release matches.
    """
    from src import webui_events

    info = cast(Mapping[int, Mapping[str, object]], process_state.get("retry_item_info") or {}).get(item)
    if not info:
        return None
    name = info.get("name")
    items = cast(list[tuple[str, list[str]]], process_state.get("retry_items") or [])
    matches = [(path, args) for path, args in items if webui_events.item_name(path) == name]
    if len(matches) != 1:
        return None
    path, item_args = matches[0]
    if not is_retryable_args(item_args):
        return None
    total, anon = info.get("total"), info.get("anon")
    return path, list(item_args), total if isinstance(total, int) and total >= item else item, anon if isinstance(anon, bool) else None


def redact_command(command: Sequence[str]) -> str:
    """Render a command for logs and the event stream without secret option values."""
    from src.cogs.redaction import Redaction
    from src.usenetcreate import _redact_command

    return str(Redaction.redact_value(_redact_command(list(command), _SECRET_OPTIONS)))


def supported_tracker_names() -> set[str]:
    """Return the tracker codes Upload Assistant can upload to."""
    from src.trackersetup import tracker_class_map

    return {str(name).upper() for name in tracker_class_map}


class RetryUnavailable(Exception):
    """A tracker retry was refused; ``status`` is the HTTP status the WebUI returns."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def launch_tracker_retry(session_id: str, item: int, trackers: Sequence[str], *, automatic: bool = False) -> list[str]:
    """Start a retry of failed trackers for one item in a finished session."""
    from src.webui_events import GUI_ITEM_POSITION_ENV, GUI_RETRY_TRACKERS_ENV
    from src.webui_paths import QUEUE_ENV, QUEUE_HASH_ENV, ROOTS_ENV
    from web_ui import context as context_mod
    from web_ui import processes as processes_mod
    from web_ui import session_state as session_state_mod
    from web_ui import sessions as sessions_mod

    selected = list(dict.fromkeys(name.strip().upper() for name in trackers if isinstance(name, str) and name.strip()))
    if not selected:
        raise RetryUnavailable(400, "Select at least one tracker to retry")
    with session_state_mod.active_processes_lock:
        process_state = session_state_mod.active_processes.get(session_id)
    if process_state is None or "events_cond" not in process_state:
        raise RetryUnavailable(404, "Session not found")
    if session_state_mod._session_is_running(process_state):
        raise RetryUnavailable(409, "Session is still running")
    with sessions_mod._session_condition(process_state):
        resolved = resolve_item(process_state, item)
        failed = failed_trackers(process_state, item)
        # Every run, retries included, gets a new token: unchanged at reservation means this failed set still holds.
        selected_run_token = process_state.get("run_token")
    if resolved is None:
        raise RetryUnavailable(400, "This upload cannot be retried")
    item_path, item_args, item_total, anon = resolved
    try:
        supported = supported_tracker_names()
    except Exception as err:
        raise RetryUnavailable(500, "Could not load trackers") from err
    if automatic:
        # The automatic retry uses all supported failed trackers of the item.
        selected = [name for name in selected if name in failed and name in supported]
        if not selected:
            raise RetryUnavailable(400, "No failed trackers to retry")
    else:
        invalid = [name for name in selected if name not in failed or name not in supported]
        if invalid:
            raise RetryUnavailable(400, f"Not a failed tracker of this upload: {', '.join(invalid)}")

    try:
        validated_path = paths_mod._validate_execution_path(item_path)
        paths_mod._assert_safe_resolved_path(validated_path)
        if paths_mod._is_generated_queue(validated_path):
            raise ValueError("Nested queues are not allowed")
        retry_args = retry_arguments(cast(list[str], process_state.get("retry_args") or []), item_args, selected, anon=anon)
        validated_args = paths_mod._validate_upload_assistant_args(retry_args)
    except (OSError, ValueError, TypeError) as err:
        raise RetryUnavailable(400, "The release path or arguments are no longer valid") from err

    command = [sys.executable, "-u", str(context_mod.CODE_DIR / "upload.py"), validated_path, *validated_args]
    env = processes_mod._webui_subprocess_env()
    env[ROOTS_ENV] = json.dumps(paths_mod._get_browse_roots())
    env.pop(QUEUE_ENV, None)
    env.pop(QUEUE_HASH_ENV, None)
    env[GUI_ITEM_POSITION_ENV] = f"{item}/{item_total}"
    env[GUI_RETRY_TRACKERS_ENV] = ",".join(selected)
    content_paths = frozenset({os.path.normcase(os.path.realpath(validated_path))})

    with session_state_mod.active_processes_lock:
        if (
            session_state_mod.active_processes.get(session_id) is not process_state
            or session_state_mod._session_is_running(process_state)
            or process_state.get("run_token") != selected_run_token
        ):
            raise RetryUnavailable(409, "Session changed; reload and try again")
        conflict = session_state_mod._execution_conflict_locked(session_id, content_paths)
        if conflict is not None:
            raise RetryUnavailable(409, conflict[1])
        now = time.time()
        with sessions_mod._session_condition(process_state):
            # The snapshot above may predate a retry that started and finished in
            # between under the same token; only reserve trackers that still failed.
            still_failed = failed_trackers(process_state, item)
            if process_state.get("run_token") != selected_run_token or not still_failed.issuperset(selected):
                raise RetryUnavailable(409, "Session changed; reload and try again")
            due = process_state.get("auto_retry_due")
            if isinstance(due, dict):
                cast(dict[int, float], due).pop(item, None)
            if automatic:
                counts = process_state.get("auto_retry_counts")
                if not isinstance(counts, dict):
                    counts = {}
                    process_state["auto_retry_counts"] = counts
                counts[item] = int(cast(dict[int, int], counts).get(item, 0)) + 1
            process_state.update(
                {
                    "run_token": secrets.token_hex(8),
                    "mode": "starting",
                    "process": None,
                    "launch": (command, Path(context_mod.STATE_DIR), env),
                    "execution_path": validated_path,
                    "content_paths": content_paths,
                    "scheduled": False,
                    "progress": {},
                    "awaiting_input": False,
                    "input_type": None,
                    "finished": False,
                    "exit_code": None,
                    "finished_at": None,
                    "awaiting_since": now,
                    "last_input_at": now,
                    "detached_at": now,
                }
            )

    # Item arguments never appeared in the original command line and may hold secrets.
    command_str = redact_command(command)
    console.print(f"Retrying trackers {', '.join(selected)} for session {session_id}: {command_str}", markup=False)
    retry_event: dict[str, object] = {"type": "retry", "item": item, "trackers": selected}
    if automatic:
        retry_event["auto"] = True
    sessions_mod._publish_session_event(process_state, retry_event)
    sessions_mod._publish_session_event(process_state, {"type": "system", "data": f"Executing: {command_str}"})
    try:
        sessions_mod._launch_session(session_id, process_state)
    except Exception as err:
        console.print(f"Could not start tracker retry for session {session_id}: {err}", markup=False)
        sessions_mod._publish_session_event(process_state, {"type": "error", "data": "Execution error"})
        sessions_mod._finish_session(process_state, None)
        raise RetryUnavailable(500, "Could not start the retry") from err
    return selected
