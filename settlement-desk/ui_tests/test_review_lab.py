"""UI smoke tests and CSV parity for the Streamlit entry point."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import io
import runpy
import unittest

from streamlit.testing.v1 import AppTest
from settlement_desk import reconcile
from settlement_desk.cli import write_outputs

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "review_lab.py"


class ReviewLabTest(unittest.TestCase):
    def app(self):
        return AppTest.from_file(str(APP)).run()

    def contains(self, at, phrase):
        return any(phrase in x.value for x in at.markdown)

    def test_baseline_boot_trace_and_cutoff(self):
        at = self.app()
        self.assertFalse(at.exception)
        self.assertEqual([m.value for m in at.metric],
                         ["KSh 2,170.00", "KSh 2,120.00", "KSh 500.00", "KSh 50.00"])
        self.assertTrue(self.contains(at, "Sale D is **pending**"))
        self.assertTrue(self.contains(at, "`sales.csv` line 4"))
        at.radio[1].set_value("Dec 6").run()
        self.assertFalse(at.exception)
        self.assertTrue(self.contains(at, "Sale D is **exact**"))
        self.assertTrue(self.contains(at, "**matched** at this cutoff"))
        self.assertEqual(at.metric[0].value, "KSh 2,570.00")

    def test_ambiguous_exact_amount_is_held(self):
        at = self.app()
        at.radio[0].set_value("Ambiguous reference").run()
        self.assertFalse(at.exception)
        self.assertEqual([m.value for m in at.metric][:2], ["KSh 450.00", "KSh 0.00"])
        self.assertTrue(self.contains(at, "`settlements.csv` line 2"))
        self.assertTrue(self.contains(at, "Related source rows"))
        original, candidates = at.dataframe[-2:]
        self.assertEqual(original.value.iloc[0]["payment_ref"], "000009")
        self.assertEqual(set(candidates.value["sale_id"]), {"TILL-7", "TILL-8"})
        self.assertEqual(set(candidates.value["Source line"]), {2, 3})
        self.assertTrue(at.get("download_button"))

    def test_export_matches_unchanged_cli(self):
        # AppTest runs the UI above; runpy retrieves the same serializer for
        # a byte-for-byte check against the engine's standard exporter.
        export = runpy.run_path(str(APP))["export_exceptions"]
        for sample in ("baseline", "ambiguous-demo"):
            folder = ROOT / "fixtures" / sample
            result = reconcile(folder / "sales.csv", folder / "settlements.csv", date(2026, 12, 5))
            with TemporaryDirectory() as tmp:
                write_outputs(result, tmp)
                data = export(result.exceptions)
                self.assertEqual(data, (Path(tmp) / "exceptions.csv").read_bytes())
                raw = list(csv.DictReader(io.StringIO(data.decode())))
                if sample == "ambiguous-demo":
                    self.assertIn("EVENT_HELD_AMBIGUOUS_KEY", {r["exception_type"] for r in raw})
                    self.assertFalse(result.links)


if __name__ == "__main__":
    unittest.main()
