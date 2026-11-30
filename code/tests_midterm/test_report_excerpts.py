from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from report_app.reference_catalog import selected_reports
from report_app.report_excerpts import REPORTS, selected_observations
from report_app.solar_data import SolarLibrary
from report_app.store import Store
from report_app.writing_references import chapter_notes


class ReportExcerptsTests(unittest.TestCase):
    def test_catalog_database_and_evidence_use_the_same_edition(self):
        with TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "research.db")
            SolarLibrary(store)
            library = SolarLibrary(store)
            sources = {s.get("reference_id"): s for s in library.summary()["sources"]}
            self.assertEqual(len(REPORTS), len({r["url"] for r in REPORTS}))
            for report in REPORTS:
                card, = selected_reports([report["id"]])
                source = sources[card["id"]]
                self.assertEqual(source["kind"], "study")
                self.assertEqual(source["observations"], int(bool(report["observation"])))
                self.assertEqual(library.passages(source["id"]), [
                    {"locator": report["locator"], "text": report["summary"]}])
                self.assertEqual(chapter_notes([card])[0]["章节位置"], report["locator"])

            plan = dict(regions=["China"], start=2022, end=2022, keywords=["装机"],
                        industry_reference_ids=["pvps-nsr-china-2022", "ref-t13-31"])
            with closing(store.connect()) as db:
                (sid, _), = selected_observations(db, plan)
                self.assertEqual(list(selected_observations(db, dict(plan, regions=["France"]))), [])
            row = next(r for r in library.select([sid], plan) if "series" in r)
            self.assertEqual((row["raw_series"], row["unit"]), ([(2022, "87410")], "MWac"))
            self.assertIn("PDF 第7页", row["locator"])
