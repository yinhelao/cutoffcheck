"""Timezone conversion audit for local event times.

Kickoff/observation times usually arrive as local wall-clock strings.
Converting them wrong -- ignoring DST, guessing the zone, shifting the
calendar date -- silently moves records across cutoffs.  This audit makes
every conversion explicit and reports the dangerous cases instead of
papering over them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


@dataclass
class TzAuditEntry:
    local: datetime
    tz_name: str
    utc: datetime | None
    status: str  # "ok" | "ambiguous" | "nonexistent"
    crosses_utc_date: bool = False


@dataclass
class TzAuditReport:
    entries: list[TzAuditEntry] = field(default_factory=list)

    @property
    def ambiguous(self) -> list[TzAuditEntry]:
        return [e for e in self.entries if e.status == "ambiguous"]

    @property
    def nonexistent(self) -> list[TzAuditEntry]:
        return [e for e in self.entries if e.status == "nonexistent"]

    @property
    def cross_date(self) -> list[TzAuditEntry]:
        return [e for e in self.entries if e.crosses_utc_date]

    @property
    def ok(self) -> bool:
        return not self.ambiguous and not self.nonexistent

    def summary(self) -> str:
        return (
            f"{len(self.entries)} times audited: "
            f"{len(self.ambiguous)} ambiguous (DST fold), "
            f"{len(self.nonexistent)} nonexistent (DST gap), "
            f"{len(self.cross_date)} cross UTC date"
        )


def _classify(local_naive: datetime, tz: ZoneInfo) -> tuple[str, datetime | None]:
    """Round-trip both folds; a wall time is ambiguous if both folds map to
    different UTC instants that map back to it, nonexistent if neither does."""
    candidates: list[datetime] = []
    for fold in (0, 1):
        aware = local_naive.replace(tzinfo=tz, fold=fold)
        utc = aware.astimezone(timezone.utc)
        back = utc.astimezone(tz).replace(tzinfo=None)
        if back == local_naive and utc not in candidates:
            candidates.append(utc)
    if len(candidates) == 2:
        return "ambiguous", None
    if len(candidates) == 1:
        return "ok", candidates[0]
    return "nonexistent", None


def audit_timezones(
    local_times: list[datetime | str],
    tz_name: str,
) -> TzAuditReport:
    """Audit naive local wall times in one IANA zone.

    Aware inputs are rejected -- if a time already carries an offset it does
    not need (and must not get) a second interpretation.  Ambiguous and
    nonexistent times get ``utc=None``: the caller decides the policy
    (quarantine, conservative bound, ...), the audit never guesses.
    """
    tz = ZoneInfo(tz_name)
    report = TzAuditReport()
    for value in local_times:
        if isinstance(value, str):
            value = datetime.fromisoformat(value.strip())
        if value.tzinfo is not None and value.utcoffset() is not None:
            raise ValueError(f"expected naive local time, got aware {value!r}")
        status, utc = _classify(value, tz)
        crosses = bool(utc and utc.date() != value.date())
        report.entries.append(TzAuditEntry(value, tz_name, utc, status, crosses))
    return report


def to_utc(local_time: datetime | str, tz_name: str) -> datetime:
    """Convert one naive local time to UTC, raising on DST fold/gap."""
    report = audit_timezones([local_time], tz_name)
    entry = report.entries[0]
    if entry.utc is None:
        raise ValueError(
            f"{entry.local!r} in {tz_name} is {entry.status}; refusing to guess"
        )
    return entry.utc
