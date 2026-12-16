import csv
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "examples"))

from cutoffcheck import (  # noqa: E402
    LeakageError,
    SourceTracker,
    assert_available_before,
    assert_counterfactual,
    assert_lineage,
    audit_timezones,
    counterfactual_check,
    find_violations,
    max_source_time,
    parse_time,
    to_utc,
)
from cutoffcheck.cli import main as cli_main  # noqa: E402
import synthetic_football as ex  # noqa: E402

UTC = timezone.utc
T = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)


class TestParseTime(unittest.TestCase):
    def test_iso_z(self):
        self.assertEqual(parse_time("2026-01-10T12:00:00Z"), T)

    def test_offset_converted(self):
        self.assertEqual(parse_time("2026-01-10T20:00:00+08:00"), T)

    def test_naive_rejected(self):
        with self.assertRaises(ValueError):
            parse_time(datetime(2026, 1, 10, 12, 0))
        with self.assertRaises(ValueError):
            parse_time("2026-01-10T12:00:00")


class TestAvailability(unittest.TestCase):
    def test_clean_and_boundary(self):
        rows = [{"available_time": T}, {"available_time": T - timedelta(hours=1)}]
        self.assertEqual(assert_available_before(rows, T), 2)

    def test_violation_reported(self):
        rows = [{"id": "x", "available_time": T + timedelta(seconds=60)}]
        violations = find_violations(rows, T, id_col="id")
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].late_by_seconds, 60)
        with self.assertRaises(LeakageError):
            assert_available_before(rows, T)

    def test_per_row_cutoff_column(self):
        rows = [
            {"available_time": "2026-01-10T11:00:00Z", "cutoff": "2026-01-10T12:00:00Z"},
            {"available_time": "2026-01-10T13:00:00Z", "cutoff": "2026-01-10T12:00:00Z"},
        ]
        self.assertEqual(len(find_violations(rows, "cutoff")), 1)


class TestLineage(unittest.TestCase):
    def test_tracker(self):
        tracker = SourceTracker()
        tracker.observe(T - timedelta(hours=2))
        tracker.observe(T - timedelta(hours=1))
        self.assertEqual(tracker.max_source_time, T - timedelta(hours=1))
        tracker.assert_within(T)
        with self.assertRaises(LeakageError):
            tracker.assert_within(T - timedelta(hours=2))

    def test_max_source_empty(self):
        self.assertIsNone(max_source_time([]))

    def test_assert_lineage_skips_empty_windows(self):
        rows = [
            {"max_source_time": None, "cutoff": T},
            {"max_source_time": T - timedelta(hours=1), "cutoff": T},
        ]
        self.assertEqual(assert_lineage(rows), 1)
        rows.append({"max_source_time": T + timedelta(hours=1), "cutoff": T})
        with self.assertRaises(LeakageError):
            assert_lineage(rows)


class TestCounterfactual(unittest.TestCase):
    def test_leaky_builder_caught(self):
        result = counterfactual_check(ex.build_leaky, ex.make_matches(), ex.mutate_future)
        self.assertFalse(result.invariant)
        self.assertFalse(result.ok)
        self.assertTrue(any("league_goals" in d for d in result.diffs))

    def test_strict_builder_passes_with_positive_control(self):
        result = assert_counterfactual(
            ex.build_strict, ex.make_matches(), ex.mutate_future,
            mutate_before=ex.mutate_past,
        )
        self.assertTrue(result.ok)
        self.assertTrue(result.positive_control_changed)

    def test_blind_test_fails_positive_control(self):
        # A constant builder is invariant but the control exposes blindness.
        result = counterfactual_check(
            lambda data: {"x": 1}, ex.make_matches(), ex.mutate_future,
            mutate_before=ex.mutate_past,
        )
        self.assertTrue(result.invariant)
        self.assertFalse(result.ok)

    def test_nan_cells_not_diffs(self):
        result = counterfactual_check(
            lambda data: {"x": float("nan")}, [1], lambda d: [2]
        )
        self.assertTrue(result.invariant)


class TestTimezoneAudit(unittest.TestCase):
    def test_london_summer_and_winter(self):
        self.assertEqual(to_utc("2026-08-15 12:30", "Europe/London"),
                         datetime(2026, 8, 15, 11, 30, tzinfo=UTC))
        self.assertEqual(to_utc("2026-01-15 12:30", "Europe/London"),
                         datetime(2026, 1, 15, 12, 30, tzinfo=UTC))

    def test_ambiguous_fold(self):
        # 2026-10-25 01:30 happens twice in London.
        report = audit_timezones(["2026-10-25 01:30"], "Europe/London")
        self.assertEqual(len(report.ambiguous), 1)
        self.assertIsNone(report.entries[0].utc)
        with self.assertRaises(ValueError):
            to_utc("2026-10-25 01:30", "Europe/London")

    def test_nonexistent_gap(self):
        # 2026-03-29 01:30 never happens in London.
        report = audit_timezones(["2026-03-29 01:30"], "Europe/London")
        self.assertEqual(len(report.nonexistent), 1)

    def test_cross_utc_date(self):
        report = audit_timezones(["2026-08-15 00:30"], "Asia/Shanghai")
        self.assertEqual(len(report.cross_date), 1)
        self.assertEqual(report.entries[0].utc,
                         datetime(2026, 8, 14, 16, 30, tzinfo=UTC))

    def test_aware_input_rejected(self):
        with self.assertRaises(ValueError):
            audit_timezones([T], "Europe/London")


class TestCli(unittest.TestCase):
    def _write_csv(self, rows):
        fd, path = tempfile.mkstemp(suffix=".csv")
        with os.fdopen(fd, "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        self.addCleanup(os.unlink, path)
        return path

    def test_cli_ok_and_fail(self):
        ok = self._write_csv([
            {"id": "1", "max_source_time": "2026-01-10T11:00:00Z",
             "cutoff": "2026-01-10T12:00:00Z"},
            {"id": "2", "max_source_time": "", "cutoff": "2026-01-10T12:00:00Z"},
        ])
        self.assertEqual(cli_main(["audit", ok, "--available-col", "max_source_time",
                                   "--cutoff-col", "cutoff", "--id-col", "id"]), 0)
        bad = self._write_csv([
            {"id": "3", "max_source_time": "2026-01-10T13:00:00Z",
             "cutoff": "2026-01-10T12:00:00Z"},
        ])
        self.assertEqual(cli_main(["audit", bad, "--available-col", "max_source_time",
                                   "--cutoff-col", "cutoff"]), 1)

    def test_cli_missing_column(self):
        path = self._write_csv([{"a": "1"}])
        self.assertEqual(cli_main(["audit", path, "--cutoff", "2026-01-10T12:00:00Z"]), 2)


if __name__ == "__main__":
    unittest.main()
