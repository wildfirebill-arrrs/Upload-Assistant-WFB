# Upload Assistant © 2026 Audionut & wastaken7 — Licensed under UAPL v1.0
"""SeedCore's check-slot API decides whether the upload's slot is free."""

import re
from collections.abc import Sequence
from datetime import date

from src.slot_rules.base import SlotKey, SlotRules, UnknownTraitError
from src.slot_rules.models import SlotDecision, Verdict
from src.slot_rules.profile import DV, ENCODE, REMUX, WEBDL, WEBRIP, ReleaseProfile

TRACKER = "SEEDCORE"
# Meta key where the SeedCore search stores its decision for ``evaluate_slots``.
SLOT_DECISION_KEY = "SEEDCORE_slot_decision"
GUIDE_DATE = date(2026, 12, 24)
WHY = (
    "SeedCore has one release slot for each release class (Remux, Encode or WEB-DL) "
    "and dynamic range (SDR, HDR or Dolby Vision). Each TV episode and each season pack "
    "has its own slots, and RO types share the slot of their non-RO pair."
)
_TV_MARKER = re.compile(r"(?<![A-Za-z0-9])S(\d{1,2})((?:E\d{1,3})*)(?![A-Za-z0-9])", re.IGNORECASE)


def site_decision(available: bool, message: str = "") -> SlotDecision:
    """Turn the check-slot answer into a slot decision."""
    if available:
        return SlotDecision(Verdict.ALLOW, message or "SeedCore says the slot for this release is free.", TRACKER, GUIDE_DATE, why=WHY)
    return SlotDecision(Verdict.BLOCK, message or "SeedCore says a release already holds this slot.", TRACKER, GUIDE_DATE, why=WHY)


def _tv_slot(name: str) -> str | None:
    """The episode or season pack marker in a TV release name, for example S01E04 or S01."""
    match = _TV_MARKER.search(name)
    if not match:
        return None
    return f"S{match.group(1)}{match.group(2).upper()}"


class SeedCoreSlotRules(SlotRules):
    """SeedCore release slots: one release for each class and dynamic range."""

    TRACKER = TRACKER

    SOURCES = {REMUX: "Remux", WEBDL: "WEB-DL", WEBRIP: "WEB-DL", ENCODE: "Encode"}

    def key(self, profile: ReleaseProfile) -> SlotKey | None:
        kind = self.require(profile.kind, "release type")
        release_class = self.SOURCES.get(kind)
        if release_class is None:
            return None
        hdr = self.require(profile.hdr, "dynamic range")
        if DV in hdr:
            dynamic_range = "Dolby Vision"
        elif hdr:
            dynamic_range = "HDR"
        else:
            dynamic_range = "SDR"
        tv = _tv_slot(profile.name)
        return (dynamic_range, release_class, tv) if tv else (dynamic_range, release_class)

    def decide(self, upload: ReleaseProfile, existing: Sequence[ReleaseProfile]) -> SlotDecision | None:
        kind = self.require(upload.kind, "release type")
        if kind not in self.SOURCES:
            return None
        upload_key = self.key(upload)
        label = " · ".join(str(part) for part in upload_key)
        occupants: list[ReleaseProfile] = []
        unknown: list[ReleaseProfile] = []
        for profile in existing:
            if profile.kind not in self.SOURCES:
                continue
            try:
                if self.key(profile) == upload_key:
                    occupants.append(profile)
            except UnknownTraitError:
                unknown.append(profile)
        if occupants:
            return self.decision(Verdict.BLOCK, "A release already holds this SeedCore slot.", occupants, slot=label, why=WHY)
        if unknown:
            return self.decision(
                Verdict.REVIEW,
                "The slot looks free, but some releases on SeedCore could not be identified.",
                unknown,
                slot=label,
                why="Their names or MediaInfo are missing details this check needs; compare them yourself.",
            )
        return self.decision(Verdict.ALLOW, "No release on SeedCore is using this slot yet.", slot=label, why=WHY)
