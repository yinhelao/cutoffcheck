"""Point-in-time availability assertions and source-lineage tracking.

The core discipline: a feature computed for a decision at time ``cutoff``
may only use source records whose information was *available* at or before
that cutoff.  Event time is not availability time -- a match that kicked
off before the cutoff but finished after it was not knowable at the cutoff.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Optional, Union

TimeLike = Union[datetime, str]


class LeakageError(AssertionError):
    """Raised when records were used before they were available."""

    def __init__(self, violations: list["Violation"]):
        self.violations = violations
        lines = [f"{len(violations)} point-in-time violation(s):"]
        lines += [f"  - {v}" for v in violations[:20]]
        if len(violations) > 20:
            lines.append(f"  ... and {len(violations) - 20} more")
        super().__init__("\n".join(lines))


@dataclass(frozen=True)
class Violation:
    index: int
    available_time: datetime
    cutoff: datetime
    record_id: Any = None

    @property
    def late_by_seconds(self) -> float:
        return (self.available_time - self.cutoff).total_seconds()

    def __str__(self) -> str:
        who = f"record {self.record_id!r}" if self.record_id is not None else f"row {self.index}"
        return (
            f"{who}: available {self.available_time.isoformat()} "
            f"is {self.late_by_seconds:.0f}s after cutoff {self.cutoff.isoformat()}"
        )


def parse_time(value: TimeLike, *, name: str = "time") -> datetime:
    """Parse an aware datetime or ISO-8601 string. Naive times are rejected:
    guessing a timezone is how leakage bugs are born."""
    if isinstance(value, str):
        text = value.strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            value = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(f"{name}: cannot parse {value!r} as ISO-8601") from exc
    if not isinstance(value, datetime):
        raise TypeError(f"{name}: expected datetime or ISO-8601 string, got {type(value).__name__}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name}: naive datetime {value!r} has no timezone; refusing to guess")
    return value.astimezone(timezone.utc)


def _get(record: Any, key: Union[str, Callable[[Any], Any]]) -> Any:
    return key(record) if callable(key) else record[key]


def find_violations(
    records: Iterable[Mapping[str, Any]],
    cutoff: Union[TimeLike, str, Callable[[Any], Any]],
    *,
    available_col: Union[str, Callable[[Any], Any]] = "available_time",
    id_col: Optional[str] = None,
) -> list[Violation]:
    """Return every record whose available_time is after its cutoff.

    ``cutoff`` may be a single time for all records, a column name holding
    each record's own cutoff, or a callable extracting it from a record.
    Equality is allowed: available exactly at the cutoff is knowable.
    """
    violations: list[Violation] = []
    for i, record in enumerate(records):
        available = parse_time(_get(record, available_col), name=f"available_time[{i}]")
        if isinstance(cutoff, (datetime,)) or (isinstance(cutoff, str) and _looks_like_time(cutoff)):
            cut = parse_time(cutoff, name="cutoff")  # type: ignore[arg-type]
        else:
            cut = parse_time(_get(record, cutoff), name=f"cutoff[{i}]")  # type: ignore[arg-type]
        if available > cut:
            rid = record.get(id_col) if id_col else None
            violations.append(Violation(i, available, cut, rid))
    return violations


def _looks_like_time(text: str) -> bool:
    return any(ch.isdigit() for ch in text) and ("T" in text or "-" in text or ":" in text)


def assert_available_before(
    records: Iterable[Mapping[str, Any]],
    cutoff: Union[TimeLike, str, Callable[[Any], Any]],
    *,
    available_col: Union[str, Callable[[Any], Any]] = "available_time",
    id_col: Optional[str] = None,
) -> int:
    """Assert no record was available after its cutoff. Returns row count."""
    rows = list(records)
    violations = find_violations(rows, cutoff, available_col=available_col, id_col=id_col)
    if violations:
        raise LeakageError(violations)
    return len(rows)


@dataclass
class SourceTracker:
    """Track the latest source availability time feeding an aggregate.

    Wrap each source record you fold into a feature; ``max_source_time``
    is the lineage stamp to store next to the feature value.  If that stamp
    is after the feature's cutoff, the feature leaked -- no matter how
    innocent the aggregation code looks.
    """

    _max: Optional[datetime] = field(default=None, init=False)
    _count: int = field(default=0, init=False)

    def observe(self, available_time: TimeLike) -> None:
        t = parse_time(available_time, name="source available_time")
        if self._max is None or t > self._max:
            self._max = t
        self._count += 1

    def observe_record(
        self, record: Mapping[str, Any], available_col: Union[str, Callable[[Any], Any]] = "available_time"
    ) -> None:
        self.observe(_get(record, available_col))

    @property
    def max_source_time(self) -> Optional[datetime]:
        return self._max

    @property
    def count(self) -> int:
        return self._count

    def assert_within(self, cutoff: TimeLike) -> None:
        if self._max is not None:
            cut = parse_time(cutoff, name="cutoff")
            if self._max > cut:
                raise LeakageError([Violation(0, self._max, cut, "aggregate")])


def max_source_time(
    records: Iterable[Mapping[str, Any]],
    available_col: Union[str, Callable[[Any], Any]] = "available_time",
) -> Optional[datetime]:
    """Latest available_time among records, or None for an empty window."""
    tracker = SourceTracker()
    for record in records:
        tracker.observe_record(record, available_col)
    return tracker.max_source_time


def assert_lineage(
    features: Iterable[Mapping[str, Any]],
    *,
    max_source_col: str = "max_source_time",
    cutoff_col: str = "cutoff",
    id_col: Optional[str] = None,
) -> int:
    """Assert every feature row's lineage stamp is within its cutoff.

    Rows with a null max_source_time (empty aggregation window) are allowed:
    no source, no leakage.  This is the batch check to run over a whole
    feature matrix before training.
    """
    rows = list(features)
    checked = [r for r in rows if r.get(max_source_col) is not None]
    return assert_available_before(
        checked, cutoff_col, available_col=max_source_col, id_col=id_col
    )
