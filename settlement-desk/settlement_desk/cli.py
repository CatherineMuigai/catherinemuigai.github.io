"""Command line entry point.

Usage:
    python -m settlement_desk --sales S.csv --settlements E.csv --as-of 2026-12-05 --out out/

Exit codes: 0 ok, 2 bad input or arguments, 3 a reconciliation check failed.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .engine import (
    DECISION_COLUMNS, EXCEPTION_COLUMNS, LINK_COLUMNS, TIMEZONE,
    InputError, parse_date, reconcile,
)

OUTPUT_NAMES = ("decisions.csv", "links.csv", "exceptions.csv", "summary.json")


def _write_csv(path: Path, columns, rows) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_outputs(result, out_dir) -> list:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    _write_csv(out / "decisions.csv", DECISION_COLUMNS, result.decisions)
    _write_csv(out / "links.csv", LINK_COLUMNS, result.links)
    _write_csv(out / "exceptions.csv", EXCEPTION_COLUMNS, result.exceptions)
    with open(out / "summary.json", "w", newline="", encoding="utf-8") as fh:
        fh.write(json.dumps(result.summary, indent=2, sort_keys=True) + "\n")
    return [out / n for n in OUTPUT_NAMES]


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="settlement_desk",
        description="Reconcile a till export against a settlement export. Fictional data only.",
    )
    p.add_argument("--sales", required=True, help="path to sales.csv")
    p.add_argument("--settlements", required=True, help="path to settlements.csv")
    p.add_argument("--as-of", required=True, dest="as_of",
                   help=f"cutoff date YYYY-MM-DD, {TIMEZONE} calendar date, inclusive")
    p.add_argument("--out", required=True, help="output folder (four files are written here)")
    p.add_argument("--grace-days", type=int, default=2, dest="grace_days",
                   help="calendar days after sale_date before an unmatched sale is overdue (default 2)")
    return p


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    as_of = parse_date(args.as_of)
    if as_of is None:
        print(f"error: --as-of must be a real ISO date like 2026-12-05, got {args.as_of!r}", file=sys.stderr)
        return 2
    out_files = {(Path(args.out) / n).resolve() for n in OUTPUT_NAMES}
    for given in (args.sales, args.settlements):
        if Path(given).resolve() in out_files:
            print(f"error: input {given} would be overwritten by an output file", file=sys.stderr)
            return 2
    try:
        result = reconcile(args.sales, args.settlements, as_of, args.grace_days)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    write_outputs(result, args.out)

    s = result.summary
    t = s["totals_minor"]
    print(f"settlement desk {s['engine_version']}  as-of {s['as_of']} ({s['timezone']}, inclusive)  grace {s['grace_days']}d")
    print("sales by state: " + ", ".join(f"{k}={v['count']}" for k, v in s["sales_by_state"].items()))
    print("events:         " + ", ".join(f"{k}={v}" for k, v in s["events_by_disposition"].items()))
    for label, key in (
        ("expected", "expected"), ("posted gross", "posted_gross"), ("matched", "matched_gross"),
        ("orphan", "orphan_gross"), ("held/unassigned", "held_unassigned_gross"),
        ("fees", "posted_fees"), ("net", "posted_net"),
        ("shortfall + pending", "shortfall_plus_pending"), ("overpaid", "overpaid"),
    ):
        print(f"  {label:<20}{t[key]:>10}")
    failed = [k for k, ok in s["checks"].items() if not ok]
    print("checks: all passed" if not failed else "checks FAILED: " + ", ".join(failed))
    print(f"wrote {args.out}")
    return 0 if not failed else 3


if __name__ == "__main__":
    sys.exit(main())
