"""Shared helpers: build small CSV files in a temp folder and run the engine."""
import tempfile
from datetime import date
from pathlib import Path

from settlement_desk.engine import reconcile

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "fixtures" / "baseline"
SALES_HEADER = "sale_id,sale_date,store_id,payment_ref,expected_minor,currency"
EVENTS_HEADER = "event_id,posted_date,store_id,payment_ref,gross_minor,fee_minor,net_minor,currency"


def d(text):
    return date.fromisoformat(text)


def run_baseline(as_of="2026-12-05", grace=2):
    return reconcile(BASELINE / "sales.csv", BASELINE / "settlements.csv", d(as_of), grace)


def run_rows(sales_lines, event_lines, as_of="2026-12-05", grace=2, extra_event_header=None):
    """sales_lines / event_lines are raw CSV lines without the header."""
    tmp = tempfile.TemporaryDirectory()
    folder = Path(tmp.name)
    (folder / "sales.csv").write_text("\n".join([SALES_HEADER] + sales_lines) + "\n", encoding="utf-8")
    header = extra_event_header or EVENTS_HEADER
    (folder / "settlements.csv").write_text("\n".join([header] + event_lines) + "\n", encoding="utf-8")
    result = reconcile(folder / "sales.csv", folder / "settlements.csv", d(as_of), grace)
    tmp.cleanup()
    return result


def by_id(result, record_type, record_id):
    rows = [r for r in result.decisions if r["record_type"] == record_type and r["record_id"] == record_id]
    assert len(rows) == 1, f"expected exactly one decision for {record_type} {record_id}, got {len(rows)}"
    return rows[0]


def disp(result, record_type, record_id):
    return by_id(result, record_type, record_id)["disposition"]
