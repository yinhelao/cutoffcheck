# cutoffcheck

Point-in-time leakage checks for feature engineering.

[简体中文](README.zh-CN.md)

A feature computed for a decision at time `cutoff` may only use information
that was **available** at or before that cutoff. Event time is not
availability time: a match that kicked off before your cutoff but finished
after it was not knowable at the cutoff. Filtering by calendar date --
`match_date < prediction_date` -- leaks exactly this way when an earlier
event the same weekend finishes after your cutoff.

cutoffcheck gives you four small, dependency-free tools to enforce the
discipline and, more importantly, to *prove* your builder obeys it.

## Install

```bash
pip install cutoffcheck   # Python >= 3.10, no required dependencies
```

## 1. Availability assertions

```python
from cutoffcheck import assert_available_before

# Every source record must have been available by the cutoff.
assert_available_before(records, cutoff="2026-08-14T11:30:00Z")
# Per-row cutoffs work too:
assert_available_before(features, cutoff="cutoff", available_col="max_source_time")
```

Naive datetimes are rejected -- guessing a timezone is how leakage bugs are
born. Equality is allowed: available exactly at the cutoff is knowable.

## 2. Max-source lineage

Stamp every aggregate feature with the latest source availability time that
fed it, then audit the whole matrix by those stamps:

```python
from cutoffcheck import SourceTracker, assert_lineage

tracker = SourceTracker()
for match in window:
    tracker.observe(match["available_time"])
row = {"goals_last_5": total, "max_source_time": tracker.max_source_time, "cutoff": cutoff}

assert_lineage(feature_rows)  # raises if any stamp is after its cutoff
```

Empty windows stamp `None` and pass: no source, no leakage.

## 3. Counterfactual invariance tests

Assertions check the timestamps you recorded. Counterfactual tests check
the code you ran: mutate everything that was not knowable at the cutoff,
rebuild, and demand identical features. Pair with a positive control --
mutate the knowable past and demand the output *changes* -- so a builder
returning constants cannot pass.

```python
from cutoffcheck import assert_counterfactual

assert_counterfactual(
    build_features, data,
    mutate_after=scramble_future_results,   # must NOT move features
    mutate_before=scramble_past_results,    # MUST move features
)
```

See [`examples/synthetic_football.py`](examples/synthetic_football.py) for a
runnable reproduction of the same-weekend trap with fictional teams: the
date-filtered builder is caught, the availability-filtered one passes.

## 4. Timezone audit

Local wall-clock times (kickoffs, observation times) converted wrong --
DST ignored, zone guessed, date shifted -- silently move records across
cutoffs. The audit reports the dangerous cases instead of guessing:

```python
from cutoffcheck import audit_timezones, to_utc

report = audit_timezones(kickoff_strings, "Europe/London")
print(report.summary())   # ambiguous (DST fold), nonexistent (DST gap), cross-UTC-date
utc = to_utc("2026-08-15 12:30", "Europe/London")  # raises on fold/gap
```

## CLI

```bash
cutoffcheck audit features.csv --available-col max_source_time --cutoff-col cutoff
# OK: 2280 rows checked, none available after cutoff   (exit 0; violations exit 1)
```

## What this does not prove

cutoffcheck checks time-availability discipline. It cannot prove a dataset
is leakage-free: if your `available_time` values are wrong, the assertions
faithfully check the wrong numbers. Record availability honestly (when was
this actually knowable?), keep lineage stamps, and let the counterfactual
tests catch what timestamps miss.

## License

MIT
