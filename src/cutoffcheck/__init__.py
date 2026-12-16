"""cutoffcheck: point-in-time leakage checks for feature engineering.

Four tools, one discipline -- a feature for a decision at time ``cutoff``
may only use information that was available at or before that cutoff:

- ``assert_available_before`` / ``find_violations``: availability assertions
- ``SourceTracker`` / ``assert_lineage``: max-source-time lineage stamps
- ``counterfactual_check``: mutate the future, demand identical features
- ``audit_timezones`` / ``to_utc``: explicit local-time conversion audit
"""
from .core import (
    LeakageError,
    SourceTracker,
    Violation,
    assert_available_before,
    assert_lineage,
    find_violations,
    max_source_time,
    parse_time,
)
from .counterfactual import (
    CounterfactualResult,
    assert_counterfactual,
    counterfactual_check,
)
from .tz_audit import TzAuditReport, audit_timezones, to_utc

__version__ = "0.1.0"

__all__ = [
    "CounterfactualResult",
    "LeakageError",
    "SourceTracker",
    "TzAuditReport",
    "Violation",
    "__version__",
    "assert_available_before",
    "assert_counterfactual",
    "assert_lineage",
    "audit_timezones",
    "counterfactual_check",
    "find_violations",
    "max_source_time",
    "parse_time",
    "to_utc",
]
