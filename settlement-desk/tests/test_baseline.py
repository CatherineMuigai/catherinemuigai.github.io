import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import BASELINE, ROOT, by_id, disp, run_baseline


class BaselineAtDec5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run_baseline("2026-12-05")
        cls.t = cls.r.summary["totals_minor"]

    def test_sale_states(self):
        expected = {"A": "exact", "B": "exact", "C": "partial", "D": "pending",
                    "E": "overdue_unmatched", "F": "overpaid"}
        for sale_id, state in expected.items():
            self.assertEqual(disp(self.r, "sale", sale_id), state, sale_id)

    def test_event_dispositions(self):
        for ev in ("EV01", "EV02", "EV03", "EV04", "EV06"):
            self.assertEqual(disp(self.r, "event", ev), "matched", ev)
        self.assertEqual(disp(self.r, "event", "EV05"), "excluded_future_dated")
        self.assertEqual(disp(self.r, "event", "EV07"), "orphan")

    def test_totals_match_the_brief(self):
        t = self.t
        self.assertEqual(t["expected"], 300000)
        self.assertEqual(t["posted_gross"], 217000)
        self.assertEqual(t["matched_gross"], 212000)
        self.assertEqual(t["orphan_gross"], 5000)
        self.assertEqual(t["held_unassigned_gross"], 0)
        self.assertEqual(t["posted_net"], 212700)
        self.assertEqual(t["posted_fees"], 4300)
        self.assertEqual(t["shortfall_plus_pending"], 90000)
        self.assertEqual(t["overpaid"], 2000)

    def test_identities(self):
        t = self.t
        self.assertEqual(t["posted_gross"], t["posted_net"] + t["posted_fees"])
        self.assertEqual(t["posted_gross"], t["matched_gross"] + t["orphan_gross"] + t["held_unassigned_gross"])
        self.assertTrue(self.r.summary["all_checks_passed"])

    def test_a_fee_does_not_break_the_match(self):
        a = by_id(self.r, "sale", "A")
        self.assertEqual((a["amount_minor"], a["allocated_minor"], a["fee_minor"], a["net_minor"]),
                         ("100000", "100000", "2000", "98000"))

    def test_split_payment_links_two_events_to_b(self):
        links = [l for l in self.r.links if l["sale_id"] == "B"]
        self.assertEqual(sorted(l["event_id"] for l in links), ["EV02", "EV03"])
        self.assertEqual(sum(l["allocated_gross_minor"] for l in links), 60000)

    def test_c_shortfall_is_20000(self):
        self.assertEqual(by_id(self.r, "sale", "C")["outstanding_minor"], "20000")

    def test_overpayment_is_not_netted_against_shortfall(self):
        # F is over by 2000. C is still short by 20000, E still 30000, D still pending 40000.
        self.assertEqual(by_id(self.r, "sale", "C")["outstanding_minor"], "20000")
        self.assertEqual(by_id(self.r, "sale", "E")["outstanding_minor"], "30000")
        self.assertEqual(self.t["actual_shortfall"], 50000)
        self.assertEqual(self.t["pending"], 40000)
        self.assertEqual(self.t["shortfall_plus_pending"], 90000)  # not 88000
        self.assertEqual(self.t["overpaid"], 2000)

    def test_every_event_has_at_most_one_allocation(self):
        ids = [l["event_id"] for l in self.r.links]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_input_row_has_one_decision(self):
        self.assertEqual(len(self.r.decisions), 6 + 7)

    def test_excluded_is_reported_apart_from_posted_totals(self):
        ex = self.r.summary["excluded_not_in_posted_totals"]["events_future_dated"]
        self.assertEqual(ex, {"count": 1, "gross_minor": 40000})

    def test_exceptions_list(self):
        got = {(e["exception_type"], e["record_id"]) for e in self.r.exceptions}
        self.assertEqual(got, {("EVENT_ORPHAN", "EV07"), ("SALE_OVERDUE_UNMATCHED", "E"),
                               ("SALE_OVERPAID", "F"), ("SALE_PARTIAL", "C")})


class CliAndDeterminism(unittest.TestCase):
    def run_cli(self, out):
        return subprocess.run(
            [sys.executable, "-m", "settlement_desk",
             "--sales", str(BASELINE / "sales.csv"), "--settlements", str(BASELINE / "settlements.csv"),
             "--as-of", "2026-12-05", "--out", str(out)],
            cwd=ROOT, capture_output=True, text=True)

    def test_cli_writes_four_files_and_is_deterministic(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            ra, rb = self.run_cli(a), self.run_cli(b)
            self.assertEqual(ra.returncode, 0, ra.stderr)
            self.assertEqual(rb.returncode, 0, rb.stderr)
            for name in ("decisions.csv", "links.csv", "exceptions.csv", "summary.json"):
                self.assertEqual((Path(a) / name).read_bytes(), (Path(b) / name).read_bytes(), name)
            summary = json.loads((Path(a) / "summary.json").read_text())
            self.assertEqual(summary["as_of"], "2026-12-05")
            self.assertEqual(summary["timezone"], "Africa/Nairobi")

    def test_raw_inputs_are_not_modified(self):
        paths = [BASELINE / "sales.csv", BASELINE / "settlements.csv"]
        before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        with tempfile.TemporaryDirectory() as out:
            self.run_cli(out)
        after = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        self.assertEqual(before, after)

    def test_bad_as_of_is_rejected(self):
        for bad in ("2026-12-5", "05/12/2026", "2026-02-30", ""):
            with tempfile.TemporaryDirectory() as out:
                r = subprocess.run(
                    [sys.executable, "-m", "settlement_desk", "--sales", str(BASELINE / "sales.csv"),
                     "--settlements", str(BASELINE / "settlements.csv"), "--as-of", bad, "--out", out],
                    cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(r.returncode, 2, bad)

    def test_missing_column_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "sales.csv"
            bad.write_text("sale_id,sale_date\nA,2026-12-01\n")
            r = subprocess.run(
                [sys.executable, "-m", "settlement_desk", "--sales", str(bad),
                 "--settlements", str(BASELINE / "settlements.csv"), "--as-of", "2026-12-05",
                 "--out", str(Path(tmp) / "o")], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("missing required column", r.stderr)


if __name__ == "__main__":
    unittest.main()
