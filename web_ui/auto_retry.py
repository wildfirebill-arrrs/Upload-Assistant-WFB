"""Automatic retry of failed trackers in finished WebUI upload sessions."""

import contextlib
import threading
import time
from collections.abc import Mapping
from typing import cast

from web_ui import session_state as session_state_mod
from web_ui import tracker_retry as tracker_retry_mod
from web_ui.context import console

AUTO_RETRY_POLL_SECONDS = 0.5

_worker_lock = threading.Lock()
_worker_started = False


def ensure_worker() -> None:
    """Start the background worker once."""
    global _worker_started
    with _worker_lock:
        if _worker_started:
            return
        _worker_started = True
    threading.Thread(target=_worker_loop, name="webui-auto-retry", daemon=True).start()


def _worker_loop() -> None:
    while True:
        try:
            run_due_auto_retries()
        except Exception as err:
            console.print(f"Auto-retry worker error: {err}", markup=False)
        time.sleep(AUTO_RETRY_POLL_SECONDS)


def schedule_after_finish(session_id: str, process_state: dict[str, object], *, now: float | None = None) -> None:
    """Schedule automatic retries for items whose trackers failed in this run."""
    from web_ui import sessions as sessions_mod

    delay_seconds, max_attempts = sessions_mod._webui_auto_retry_settings()
    items = cast(list[tuple[str, list[str]]], process_state.get("retry_items") or [])
    due = process_state.get("auto_retry_due")
    if not isinstance(due, dict):
        due = {}
        process_state["auto_retry_due"] = due
    due_map = cast(dict[int, float], due)
    counts = process_state.get("auto_retry_counts")
    if not isinstance(counts, dict):
        counts = {}
        process_state["auto_retry_counts"] = counts
    count_map = cast(dict[int, int], counts)
    if delay_seconds <= 0 or max_attempts <= 0 or not items:
        with sessions_mod._session_condition(process_state):
            due_map.clear()
        return
    current_time = time.time() if now is None else now
    scheduled: list[tuple[int, list[str], int, float]] = []
    with sessions_mod._session_condition(process_state):
        for item in range(1, len(items) + 1):
            failed = tracker_retry_mod.failed_trackers(process_state, item)
            resolved = tracker_retry_mod.resolve_item(process_state, item) if failed else None
            attempt = int(count_map.get(item, 0))
            if failed and resolved is not None and attempt < max_attempts:
                retry_at = current_time + delay_seconds
                due_map[item] = retry_at
                scheduled.append((item, sorted(failed), attempt + 1, retry_at))
            else:
                due_map.pop(item, None)
    if not scheduled:
        return
    for item, trackers, attempt, retry_at in scheduled:
        minutes = delay_seconds / 60
        message = f"Auto-retry {attempt}/{max_attempts} for {', '.join(trackers)} in {minutes:g} minutes (item {item})."
        console.print(f"Session {session_id}: {message}", markup=False)
        sessions_mod._publish_session_event(process_state, {"type": "auto_retry_scheduled", "item": item, "trackers": trackers, "attempt": attempt, "retry_at": retry_at})
        sessions_mod._publish_session_event(process_state, {"type": "system", "data": message})
    ensure_worker()


def run_due_auto_retries(*, now: float | None = None) -> list[tuple[str, int, list[str]]]:
    """Start automatic retries whose due time has passed."""
    from web_ui import sessions as sessions_mod

    current_time = time.time() if now is None else now
    with session_state_mod.active_processes_lock:
        finished = [(session_id, state) for session_id, state in session_state_mod.active_processes.items() if "events_cond" in state and not session_state_mod._session_is_running(state)]
    launched: list[tuple[str, int, list[str]]] = []
    for session_id, state in finished:
        with sessions_mod._session_condition(state):
            due_obj = state.get("auto_retry_due")
            due = cast(Mapping[object, object], due_obj) if isinstance(due_obj, dict) else {}
            due_items = [item for item, retry_at in due.items() if isinstance(item, int) and isinstance(retry_at, (int, float)) and float(retry_at) <= current_time]
        for item in due_items:
            with sessions_mod._session_condition(state):
                failed = tracker_retry_mod.failed_trackers(state, item)
            if not failed:
                with sessions_mod._session_condition(state):
                    cast(dict[int, float], state["auto_retry_due"]).pop(item, None)
                continue
            try:
                trackers = tracker_retry_mod.launch_tracker_retry(session_id, item, sorted(failed), automatic=True)
            except tracker_retry_mod.RetryUnavailable as err:
                if err.status == 409:
                    continue
                with sessions_mod._session_condition(state):
                    due_map = state.get("auto_retry_due")
                    if isinstance(due_map, dict):
                        cast(dict[int, float], due_map).pop(item, None)
                message = f"Auto-retry skipped for item {item}: {err.message}."
                console.print(f"Session {session_id}: {message}", markup=False)
                with contextlib.suppress(Exception):
                    sessions_mod._publish_session_event(state, {"type": "system", "data": message})
                continue
            launched.append((session_id, item, trackers))
            break
    return launched
