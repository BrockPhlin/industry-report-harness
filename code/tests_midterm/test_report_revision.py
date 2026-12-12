"""Check that the comparison follows cited versions, independent of local E numbers."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
import tempfile
import unittest

from report_app import knowledge
from report_app.errors import AppError
from report_app.price_brief import create_price_brief
from report_app.report_revision import compare_reports, compare_with_parent
from report_app.research import Research
from report_app.service import Service
from report_app.store import Store


class RevisionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.research = Research(Service(Store(Path(tmp.name) / "test.db"), {}))
        self.addCleanup(self.research.pool.shutdown)
        self.original = knowledge.approved_archive(self.research, "sample-price")
        self.typical = next(row for row in self.original["evidence"] if row["ref"] == "E5")

    def compare(self, *evidence):
        markdown = " ".join("[" + row["ref"] + "]" for row in evidence)
        original = dict(self.original, markdown="采用 [E5]\n## 资料来源\n[E1] 只列入目录")
        result = compare_reports(self.research.store, original, dict(id="test", markdown=markdown, evidence=evidence))
        return result["items"]

    def test_draft_and_approved_comparison_use_same_frozen_prices(self):
        draft = create_price_brief(self.research, dict(years=[2023, 2024, 2025], column="typical", confirm=True))
        key = draft["id"]
        with closing(self.research.store.connect()) as db, db:
            db.execute("UPDATE solar_observations SET value='0.71' WHERE year=2024 AND metric=?",
                       (self.typical["metric"],))
        result = compare_with_parent(self.research, key)
        self.assertEqual(result["counts"]["retained"], 3)
        self.assertEqual(result["counts"]["removed"], 6)
        self.assertFalse(result["current"]["approved"])
        price = next(item for item in result["items"] if item["year"] == 2024 and item["status"] == "retained")
        self.assertEqual(price["before"][0]["refs"], ["E5"])
        self.assertEqual(price["after"][0]["refs"], ["E2"])
        self.assertEqual(price["after"][0]["value"], "0.70")
        self.assertIn("表6", price["after"][0]["locator"])
        self.research.approve(key)
        approved = compare_with_parent(self.research, key)
        self.assertTrue(approved["current"]["approved"])
        self.assertEqual(approved["items"], result["items"])
        reviewed = self.research.root / key / "reviewed/brief.md"
        self.assertEqual(approved["current"]["markdown_sha256"], sha256(reviewed.read_bytes()).hexdigest())
        reviewed.write_text("invalid")
        with self.assertRaises(AppError) as broken:
            compare_with_parent(self.research, key)
        self.assertEqual(broken.exception.code, "invalid_current_report")

    def test_group_renumbered_aliases_and_split_multi_year_series(self):
        series = [[2023, "1.00"], [2024, "0.70"]]
        items = self.compare(dict(self.typical, ref="E9", raw_series=series), dict(self.typical, ref="E8"))
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["status"], "retained")
        self.assertEqual(items[0]["after"][0]["refs"], ["E9", "E8"])
        self.assertEqual((items[1]["year"], items[1]["status"]), (2023, "added"))

    def test_equal_number_can_have_a_different_source_version(self):
        updated = dict(self.typical, raw_series=[[2024, "0.700"]], digest="new-edition")
        self.assertEqual(self.compare(updated)[0]["status"], "updated")
        changed = dict(updated, raw_series=[[2024, "0.71"]])
        self.assertEqual(self.compare(changed)[0]["status"], "changed")
        multiple = self.compare(changed, dict(self.typical, ref="E6"))
        self.assertEqual(multiple[0]["status"], "unverified")
        self.assertEqual(len(multiple[0]["after"]), 2)

    def test_different_asset_unit_region_or_metric_never_counts_as_a_revision(self):
        for change in (dict(data_url="https://example.org/distinct"), dict(unit="美元/W"),
                       dict(region="Germany"), dict(metric="最低价"), dict(publisher="另一家机构")):
            with self.subTest(change=change):
                items = self.compare(dict(self.typical, **change))
                self.assertEqual([item["status"] for item in items], ["added", "removed"])

    def test_unrecoverable_display_is_not_proof_of_unchanged_raw_value(self):
        legacy = dict(self.typical, digest="no-snapshot")
        del legacy["raw_series"]
        items = self.compare(legacy)
        self.assertEqual([item["status"] for item in items], ["unverified"])
        self.assertIsNone(items[0]["after"][0]["version_id"])

    def test_missing_parent_and_incomplete_drafts_report_clear_errors(self):
        draft = create_price_brief(self.research, dict(years=[2024, 2025], column="typical", confirm=True))
        key = draft["id"]
        trace = self.research.root / key / "trace.json"
        bundle = json.loads(trace.read_bytes())
        bundle["evidence"].pop()
        trace.write_text(json.dumps(bundle))
        with self.assertRaises(AppError) as missing:
            compare_with_parent(self.research, key)
        self.assertEqual(missing.exception.code, "missing_cited_evidence")
        with closing(self.research.store.connect()) as db, db:
            db.execute("UPDATE long_jobs SET parent_report_id=? WHERE id=?", ("f" * 32, key))
        with self.assertRaises(AppError) as broken:
            compare_with_parent(self.research, key)
        self.assertEqual(broken.exception.code, "invalid_parent_report")
