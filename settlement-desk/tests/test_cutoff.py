import unittest

from tests.helpers import by_id, disp, run_baseline, run_rows


class CutoffIsInclusive(unittest.TestCase):
    def test_dec6_event_on_cutoff_day_is_included_and_d_becomes_exact(self):
        r = run_baseline("2026-12-06")
        self.assertEqual(disp(r, "event", "EV05"), "matched")
        self.assertEqual(disp(r, "sale", "D"), "exact")
        t = r.summary["totals_minor"]
        self.assertEqual(t["posted_gross"], 257000)
        self.assertEqual(t["matched_gross"], 252000)
        self.assertEqual(t["orphan_gross"], 5000)
        self.assertEqual(t["shortfall_plus_pending"], 50000)  # C 20000 + E 30000
        self.assertEqual(t["overpaid"], 2000)
        self.assertTrue(r.summary["all_checks_passed"])

    def test_day_before_event_it_is_excluded(self):
        r = run_baseline("2026-12-05")
        self.assertEqual(disp(r, "event", "EV05"), "excluded_future_dated")

    def test_events_posted_exactly_on_cutoff_are_in_scope(self):
        r = run_baseline("2026-12-03")  # EV03 and EV06 are posted on Dec 3
        self.assertEqual(disp(r, "event", "EV03"), "matched")
        self.assertEqual(disp(r, "event", "EV06"), "matched")
        self.assertEqual(disp(r, "event", "EV07"), "orphan")

    def test_events_after_cutoff_do_not_touch_totals(self):
        r = run_baseline("2026-12-02")
        self.assertEqual(disp(r, "event", "EV03"), "excluded_future_dated")
        self.assertEqual(disp(r, "sale", "B"), "partial")  # only EV02 (25000 of 60000) so far
        self.assertEqual(by_id(r, "sale", "B")["outstanding_minor"], "35000")
        self.assertTrue(r.summary["all_checks_passed"])

    def test_sale_after_cutoff_is_excluded_not_pending(self):
        r = run_baseline("2026-12-03")  # D is dated Dec 4
        self.assertEqual(disp(r, "sale", "D"), "excluded_after_cutoff")
        self.assertEqual(r.summary["totals_minor"]["expected"], 260000)
        self.assertEqual(r.summary["excluded_not_in_posted_totals"]["sales_after_cutoff"],
                         {"count": 1, "expected_minor": 40000})


class GraceBoundary(unittest.TestCase):
    # E: sale Dec 1, grace 2 days, due Dec 3. Overdue only when as-of is after Dec 3.
    def test_pending_on_due_date_overdue_the_day_after(self):
        self.assertEqual(disp(run_baseline("2026-12-02"), "sale", "E"), "pending")
        self.assertEqual(disp(run_baseline("2026-12-03"), "sale", "E"), "pending")
        self.assertEqual(disp(run_baseline("2026-12-04"), "sale", "E"), "overdue_unmatched")

    def test_grace_days_is_adjustable(self):
        r = run_baseline("2026-12-05", grace=4)  # E due Dec 5, still pending
        self.assertEqual(disp(r, "sale", "E"), "pending")

    def test_late_payment_after_grace_still_allocates_in_full(self):
        r = run_rows(["X,2026-12-01,S1,X01,10000,KES"],
                     ["EV9,2026-12-09,S1,X01,10000,100,9900,KES"], as_of="2026-12-09")
        self.assertEqual(disp(r, "sale", "X"), "exact")


if __name__ == "__main__":
    unittest.main()
