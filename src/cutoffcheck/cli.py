"""Command line audit for CSV feature/source tables.

    cutoffcheck audit features.csv --available-col max_source_time --cutoff-col cutoff
    cutoffcheck audit sources.csv --available-col available_time --cutoff 2026-01-01T00:00:00Z

Exit code 0 = clean, 1 = violations found, 2 = usage/input error.
Empty available_time cells are treated as "no source" and skipped.
"""
from __future__ import annotations

import argparse
import csv
import sys

from .core import find_violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cutoffcheck")
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit", help="audit a CSV for post-cutoff availability")
    audit.add_argument("csv_path")
    audit.add_argument("--available-col", default="available_time")
    group = audit.add_mutually_exclusive_group(required=True)
    group.add_argument("--cutoff-col", help="column holding each row's cutoff")
    group.add_argument("--cutoff", help="single ISO-8601 cutoff for all rows")
    audit.add_argument("--id-col", default=None)
    args = parser.parse_args(argv)

    try:
        with open(args.csv_path, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if rows and args.available_col not in rows[0]:
        print(f"error: column {args.available_col!r} not in CSV header", file=sys.stderr)
        return 2
    if args.cutoff_col and rows and args.cutoff_col not in rows[0]:
        print(f"error: column {args.cutoff_col!r} not in CSV header", file=sys.stderr)
        return 2

    checked = [r for r in rows if (r.get(args.available_col) or "").strip()]
    try:
        violations = find_violations(
            checked,
            args.cutoff_col or args.cutoff,
            available_col=args.available_col,
            id_col=args.id_col,
        )
    except (ValueError, TypeError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if violations:
        print(f"FAIL: {len(violations)} of {len(checked)} rows available after cutoff")
        for v in violations[:50]:
            print(f"  {v}")
        if len(violations) > 50:
            print(f"  ... and {len(violations) - 50} more")
        return 1
    print(f"OK: {len(checked)} rows checked, none available after cutoff")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
