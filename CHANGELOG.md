# Changelog

## 0.1.0 - 2026-12-16

- Availability assertions: `assert_available_before`, `find_violations`
  (naive datetimes rejected, equality at the cutoff allowed).
- Source lineage: `SourceTracker`, `max_source_time`, `assert_lineage`
  for batch-auditing a feature matrix by its max-source-time stamps.
- Counterfactual invariance testing: `counterfactual_check` /
  `assert_counterfactual` with positive-control support.
- Timezone audit: `audit_timezones`, `to_utc` (DST fold/gap reported,
  never guessed; UTC cross-date counted).
- CLI: `cutoffcheck audit` for CSV tables, CI-friendly exit codes.
- Synthetic football example reproducing the same-weekend leakage trap.
