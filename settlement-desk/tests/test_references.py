import unittest

from tests.helpers import by_id, disp, run_rows

SALE = "A,2026-12-01,S1,A01,10000,KES"


def ev(event_id="E1", ref="A01", gross=10000, fee=100, net=9900, day="2026-12-02", store="S1", cur="KES"):
    return f"{event_id},{day},{store},{ref},{gross},{fee},{net},{cur}"


class KeyNormalisation(unittest.TestCase):
    def test_trim_and_uppercase_match(self):
        r = run_rows(["A,2026-12-01, s1 , a01 ,10000, kes "], [ev(ref="A01")])
        self.assertEqual(disp(r, "event", "E1"), "matched")

    def test_leading_zeros_are_preserved_not_stripped(self):
        r = run_rows(["A,2026-12-01,S1,007,10000,KES"], [ev(ref="7")])
        self.assertEqual(disp(r, "event", "E1"), "orphan")
        self.assertEqual(disp(r, "sale", "A"), "overdue_unmatched")
        r = run_rows(["A,2026-12-01,S1,007,10000,KES"], [ev(ref="007")])
        self.assertEqual(disp(r, "event", "E1"), "matched")

    def test_punctuation_is_preserved_not_stripped(self):
        r = run_rows(["A,2026-12-01,S1,A-01,10000,KES"], [ev(ref="A01")])
        self.assertEqual(disp(r, "event", "E1"), "orphan")

    def test_store_is_part_of_the_key(self):
        r = run_rows([SALE], [ev(store="S2")])
        self.assertEqual(disp(r, "event", "E1"), "orphan")
    def test_mixed_currency_is_rejected_before_totals(self):
        from settlement_desk.engine import InputError
        with self.assertRaisesRegex(InputError, "mixed-currency batch"):
            run_rows([SALE], [ev(cur="USD")])

    def test_one_currency_is_reported_in_summary(self):
        r = run_rows([SALE.replace("KES", "USD")], [ev(cur=" usd ")])
        self.assertEqual(disp(r, "event", "E1"), "matched")
        self.assertEqual(r.summary["currency"], "USD")

    def test_never_infer_a_match_from_amount(self):
        r = run_rows([SALE], [ev(ref="WRONG", gross=10000, fee=100, net=9900)])
        self.assertEqual(disp(r, "event", "E1"), "orphan")
        self.assertEqual(disp(r, "sale", "A"), "overdue_unmatched")
        self.assertEqual(r.links, [])

    def test_blank_reference_is_quarantined_on_either_side(self):
        r = run_rows(["A,2026-12-01,S1,   ,10000,KES"], [ev(ref="  ")])
        self.assertEqual(disp(r, "sale", "A"), "quarantined")
        self.assertEqual(disp(r, "event", "E1"), "quarantined")
        self.assertIn("MISSING_REFERENCE", by_id(r, "event", "E1")["reason_codes"])


class DuplicateIds(unittest.TestCase):
    def test_all_copies_of_a_duplicate_event_id_are_quarantined(self):
        r = run_rows([SALE], [ev("E1"), ev("E1"), ev("E2", ref="Z9", gross=500, fee=10, net=490)])
        dups = [x for x in r.decisions if x["record_id"] == "E1"]
        self.assertEqual(len(dups), 2)
        self.assertTrue(all(x["disposition"] == "quarantined" for x in dups))
        self.assertTrue(all("DUPLICATE_ID" in x["reason_codes"] for x in dups))
        self.assertEqual(r.links, [])  # neither copy allocated
        self.assertEqual(disp(r, "sale", "A"), "overdue_unmatched")
        t = r.summary["totals_minor"]
        self.assertEqual(t["posted_gross"], 500)  # only E2 counts
        self.assertEqual(r.summary["quarantined_not_in_any_total"]["events"]["count"], 2)
        self.assertTrue(r.summary["all_checks_passed"])

    def test_duplicate_id_match_is_case_and_space_insensitive(self):
        r = run_rows([SALE], [ev("ev1"), ev(" EV1 ")])
        self.assertEqual(sum(1 for x in r.decisions if x["disposition"] == "quarantined"), 2)

    def test_duplicate_sale_id_quarantines_all_copies_and_holds_events(self):
        r = run_rows([SALE, "A,2026-12-01,S1,A01,10000,KES"], [ev()])
        sales = [x for x in r.decisions if x["record_type"] == "sale"]
        self.assertTrue(all(x["disposition"] == "quarantined" for x in sales))
        self.assertEqual(disp(r, "event", "E1"), "held_quarantined_sale")
        t = r.summary["totals_minor"]
        self.assertEqual((t["expected"], t["held_unassigned_gross"], t["matched_gross"]), (0, 10000, 0))
        self.assertTrue(r.summary["all_checks_passed"])

    def test_missing_id_is_quarantined(self):
        r = run_rows([SALE], [ev(event_id="")])
        self.assertEqual(disp(r, "event", ""), "quarantined")


class AmbiguousKeys(unittest.TestCase):
    def setUp(self):
        self.r = run_rows([SALE, "B,2026-12-01,S1,A01,10000,KES"], [ev()])

    def test_event_is_held_not_guessed(self):
        self.assertEqual(disp(self.r, "event", "E1"), "held_ambiguous_key")
        self.assertEqual(self.r.links, [])

    def test_both_sales_need_review_and_are_not_called_overdue_or_short(self):
        self.assertEqual(disp(self.r, "sale", "A"), "needs_review")
        self.assertEqual(disp(self.r, "sale", "B"), "needs_review")
        t = self.r.summary["totals_minor"]
        self.assertEqual(t["shortfall_plus_pending"], 0)
        self.assertEqual(t["needs_review_expected"], 20000)

    def test_held_gross_closes_the_identity(self):
        t = self.r.summary["totals_minor"]
        self.assertEqual(t["held_unassigned_gross"], 10000)
        self.assertEqual(t["posted_gross"], t["matched_gross"] + t["orphan_gross"] + t["held_unassigned_gross"])
        self.assertTrue(self.r.summary["all_checks_passed"])

    def test_one_event_never_links_to_two_sales(self):
        self.assertEqual([l for l in self.r.links if l["event_id"] == "E1"], [])

    def test_exact_amount_for_one_candidate_does_not_break_the_tie(self):
        r = run_rows([SALE, "B,2026-12-01,S1,A01,99999,KES"], [ev(gross=10000, fee=100, net=9900)])
        self.assertEqual(disp(r, "event", "E1"), "held_ambiguous_key")


class TimingAnomalyAndOrphan(unittest.TestCase):
    def test_future_only_sale_is_a_timing_anomaly_not_an_orphan(self):
        r = run_rows(["A,2026-12-04,S1,A01,10000,KES"], [ev(day="2026-12-03")], as_of="2026-12-03")
        self.assertEqual(disp(r, "event", "E1"), "held_timing_anomaly")
        self.assertEqual(disp(r, "sale", "A"), "excluded_after_cutoff")
        self.assertEqual(r.links, [])
        self.assertEqual(r.summary["totals_minor"]["held_unassigned_breakdown"]["held_timing_anomaly"], 10000)
        self.assertTrue(r.summary["all_checks_passed"])

    def test_no_known_sale_is_an_orphan_and_reported_separately(self):
        r = run_rows(["A,2026-12-04,S1,A01,10000,KES"],
                     [ev("E1", day="2026-12-03"), ev("E2", ref="NOPE", day="2026-12-03", gross=700, fee=10, net=690)],
                     as_of="2026-12-03")
        self.assertEqual(disp(r, "event", "E1"), "held_timing_anomaly")
        self.assertEqual(disp(r, "event", "E2"), "orphan")
        t = r.summary["totals_minor"]
        self.assertEqual((t["orphan_gross"], t["held_unassigned_gross"]), (700, 10000))

    def test_overlap_precedence_ambiguous_beats_timing(self):
        r = run_rows(["A,2026-12-04,S1,A01,10000,KES", "B,2026-12-05,S1,A01,10000,KES"],
                     [ev(day="2026-12-03")], as_of="2026-12-03")
        self.assertEqual(disp(r, "event", "E1"), "held_ambiguous_key")


class Validation(unittest.TestCase):
    def test_bad_amounts_are_quarantined_with_codes(self):
        cases = {
            "NONPOSITIVE_GROSS": ev("E1", gross=0, fee=0, net=0),
            "NEGATIVE_FEE": ev("E1", gross=10000, fee=-100, net=10100),
            "GROSS_NET_FEE_MISMATCH": ev("E1", gross=10000, fee=100, net=9800),
            "INVALID_GROSS": ev("E1", gross="100.50", fee=100, net=9900),
        }
        for code, line in cases.items():
            r = run_rows([SALE], [line])
            self.assertEqual(disp(r, "event", "E1"), "quarantined", code)
            self.assertIn(code, by_id(r, "event", "E1")["reason_codes"], code)
            self.assertEqual(r.summary["totals_minor"]["posted_gross"], 0, code)
            self.assertTrue(r.summary["all_checks_passed"], code)

    def test_nonpositive_sale_amount_is_quarantined(self):
        r = run_rows(["A,2026-12-01,S1,A01,0,KES"], [])
        self.assertEqual(disp(r, "sale", "A"), "quarantined")

    def test_non_iso_date_is_quarantined(self):
        r = run_rows(["A,01/12/2026,S1,A01,10000,KES"], [ev(day="2026-12-2")])
        self.assertEqual(disp(r, "sale", "A"), "quarantined")
        self.assertEqual(disp(r, "event", "E1"), "quarantined")

    def test_reversal_is_flagged_and_out_of_scope(self):
        r = run_rows([SALE], [ev("E1"), ev("R1", gross=-10000, fee=0, net=-10000)])
        self.assertEqual(disp(r, "event", "R1"), "excluded_reversal")
        self.assertEqual(disp(r, "sale", "A"), "exact")  # the reversal does not touch the sale
        self.assertIn(("EVENT_REVERSAL_OUT_OF_SCOPE", "R1"),
                      {(e["exception_type"], e["record_id"]) for e in r.exceptions})
        self.assertEqual(r.summary["excluded_not_in_posted_totals"]["events_reversal_out_of_scope"]["count"], 1)
        self.assertEqual(r.summary["totals_minor"]["posted_gross"], 10000)

    def test_event_type_column_marks_reversal(self):
        header = "event_id,posted_date,store_id,payment_ref,gross_minor,fee_minor,net_minor,currency,event_type"
        r = run_rows([SALE], [ev("E1") + ",REFUND"], extra_event_header=header)
        self.assertEqual(disp(r, "event", "E1"), "excluded_reversal")

    def test_overpaid_sale_is_not_offset_by_a_short_sale(self):
        r = run_rows(["A,2026-12-01,S1,A01,10000,KES", "B,2026-12-01,S1,B01,10000,KES"],
                     [ev("E1", ref="A01", gross=11000, fee=100, net=10900)])
        t = r.summary["totals_minor"]
        self.assertEqual((t["overpaid"], t["actual_shortfall"]), (1000, 10000))


if __name__ == "__main__":
    unittest.main()
