"""Checked price rows, historical snapshots and the report that consumes them."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from report_app import long_report, module_prices
from report_app.claim_audit import audit_claims
from report_app.errors import AppError
from report_app.evidence_changes import compare_evidence
from report_app.reference_catalog import selected_reports
from report_app.solar_data import SolarLibrary
from report_app.store import Store


class ModulePriceTests(unittest.TestCase):
    def setUp(self):
        files = TemporaryDirectory()
        self.addCleanup(files.cleanup)
        self.store = Store(Path(files.name) / "research.db")
        self.offline = lambda _: self.fail("unexpected network request")
        self.lib = SolarLibrary(self.store, self.offline)
        self.plan = dict(title="中国组件价格", sections=["三年典型价的变化"], keywords=["市场"], start=2023,
                         end=2025, regions=["China"], source_groups=["module_prices"])

    def stored(self):
        with patch.object(self.lib, "download", side_effect=OSError("offline")):
            return self.lib.collect(self.plan)

    def test_empty_and_preexisting_database_get_same_checked_rows(self):
        expected = {"2023": ["0.90", "1.00", "1.80"], "2024": ["0.62", "0.70", "0.98"],
                    "2025": ["0.60", "0.69", "0.90"]}
        with closing(self.store.connect()) as db, db:
            # Simulate a DB opened by the previous app with unrelated user content.
            db.execute("DELETE FROM solar_passages")
            db.execute("DELETE FROM solar_observations")
            db.execute("DELETE FROM solar_sources")
            db.execute("INSERT INTO solar_sources(url,digest,title) VALUES('archived','prior','earlier work')")
        for _ in range(2):
            lib = SolarLibrary(self.store, self.offline)
            data = lib.browse("China", 2023, 2025, publisher="IEA PVPS")
            self.assertEqual(len(data), 9)
            by_year = {year: [next(r["value"] for r in data if str(r["year"]) == year and r["metric"] == metric)
                              for metric in module_prices.METRICS.values()] for year in expected}
            self.assertEqual(by_year, expected)
            self.assertEqual({r["unit"] for r in data}, {"元/W"})
            sources = lib.summary()["sources"]
            self.assertEqual(sum(s.get("url") in module_prices.TABLES for s in sources), 3)
            self.assertTrue(any(s["title"] == "earlier work" for s in sources))

    def test_readable_catalog_cannot_supply_unchecked_observations(self):
        self.assertFalse(selected_reports(["cpia-roadmap-2024-2025"])[0]["sections"])
        plan = dict(self.plan, title="技术路线", sections=[], industry_reference_ids=["cpia-roadmap-2024-2025"])
        self.assertEqual(module_prices.jobs(plan), [])
        self.assertEqual(module_prices.jobs(dict(self.plan, regions=["Germany"]), force=True), [])
        self.assertEqual(module_prices.jobs(dict(self.plan, start=2026, end=2026), force=True), [])
        self.assertEqual(len(module_prices.jobs(dict(plan, industry_reference_ids=["pvps-china-2024"]))), 1)

    def test_changed_pdf_retains_original_hash_and_marks_historical_data(self):
        checked, _ = self.stored()
        with patch.object(self.lib, "download", return_value=b"%PDF-revision, different tables"):
            kept, notices = self.lib.collect(self.plan)
        self.assertEqual(checked, kept)
        self.assertTrue(all("版本有变" in n["result"] for n in notices))
        for row in kept:
            table = module_prices.TABLES[row["data_url"]]
            self.assertEqual(row["digest"], table.digest)
            self.assertIn(table.locator, row["locator"])

    def test_three_prices_share_one_cited_annual_table(self):
        evidence, notes = self.stored()
        self.assertEqual(len(evidence), 12)
        self.assertTrue(all("已存快照" in n["result"] for n in notes))
        tab, = long_report.report_tables(self.plan, evidence, set(), 800)
        self.assertEqual(tab[-3:], ["| 2023 | 0.90 | 1.00 | 1.80 |", "| 2024 | 0.62 | 0.70 | 0.98 |",
                                    "| 2025 | 0.60 | 0.69 | 0.90 |"])
        self.assertEqual([point["value"] for point in long_report.chart_data(tab)["points"]], ["1.00", "0.70", "0.69"])
        self.assertNotIn("E13", tab[1])
        # With 2024 missing, leave a gap instead of interpolating or inserting zero.
        keep = [r for r in evidence if "2024" not in r["title"]]
        tab, = long_report.report_tables(self.plan, keep, set(), 800)
        self.assertIn("| 2024 | — | — | — |", tab)

    def test_price_qualifier_or_year_mismatch_cannot_use_unrelated_matching_number(self):
        rows, _ = self.stored()
        rows = [r for r in rows if r.get("metric")]
        refs = " ".join(f"[{r['ref']}]" for r in rows)
        for claim in ("2024年中国标准晶硅组件月度现货价格为0.70元/W。",
                      "2024年3月中国标准晶硅组件价格为0.70元/瓦。",
                      "2024年中国标准晶硅组件加权均价为0.70元/W。",
                      "2024年中国标准晶硅组件年度最高价为0.70元/W。",
                      "2023年中国标准晶硅组件年度典型价为0.70元/W。"):
            with self.subTest(claim=claim):
                self.assertEqual(audit_claims(claim + refs, rows)["claims"][0]["status"], "mismatch")
                with self.assertRaises(ValueError):
                    long_report.validate_paragraphs({"paragraphs": [{"text": claim, "refs": [r["ref"] for r in rows]}]},
                                                    {r["ref"]: r for r in rows}, 1, 500)
        valid = "2024年中国标准晶硅组件年度典型价为0.70元/W。"
        self.assertEqual(audit_claims(valid + refs, rows)["claims"][0]["status"], "matched")


    def test_annual_rows_do_not_answer_a_monthly_question(self):
        evidence, _ = self.stored()
        with patch.object(long_report, "answer", return_value={"usable": True, "limits": []}) as model:
            with self.assertRaisesRegex(AppError, "只公布年度"):
                long_report.coverage({}, {"需求": "查询2024年中国组件逐月价格"}, evidence, self.plan)
            model.assert_not_called()
            both = {"需求": "对比中国组件年度典型价与逐月现货价"}
            self.assertIn(module_prices.SCOPE, long_report.coverage({}, both, evidence, self.plan))
            both["范围"] = "只查年度典型价，不推算月度现货价或加权均价"
            self.assertEqual(long_report.coverage({}, both, evidence, self.plan), [])
            both["范围"] = "查年度典型价。月度现货价和加权均价超出本次范围。"
            self.assertEqual(long_report.coverage({}, both, evidence, self.plan), [])

    def test_amended_transcription_preserves_preceding_snapshot(self):
        original = next(iter(module_prices.TABLES.values()))
        old_rows, _ = self.stored()
        old_id = next(r["source"] for r in old_rows if r["data_url"] == original.url)
        amended = replace(original, locator=original.locator + "，标准晶硅行")
        with patch.dict(module_prices.TABLES, {original.url: amended}):
            SolarLibrary(self.store, self.offline)
            fresh, _ = self.stored()
            new = next(r for r in fresh if r["data_url"] == original.url)
            self.assertNotEqual(old_id, new["source"])
            self.assertEqual(new["digest"], original.digest)
            self.assertIn("标准晶硅行", self.lib.passages(new["source"])[0]["locator"])
            self.assertEqual(self.lib.passages(old_id)[0]["locator"], original.locator)
            self.assertNotIn("标准晶硅行", self.lib.select([old_id], self.plan)[0]["locator"])

    def test_coverage_uses_each_checked_cell_instead_of_a_chapter_sample(self):
        rows, _ = self.stored()
        with patch.object(long_report, "answer", side_effect=AssertionError("model saw incomplete samples")):
            self.assertEqual(long_report.coverage({}, {}, rows, self.plan), [])
            missing = [r for r in rows if "2024" not in r["title"] or r.get("metric") != module_prices.METRICS["max"]]
            self.assertEqual(long_report.coverage({}, {}, missing, self.plan), ["2024年中国标准晶硅组件价格缺少最高价。"])

    def test_unrelated_scope_still_needs_qualitative_coverage_review(self):
        rows, _ = self.stored()
        with patch.object(long_report, "answer", return_value={"usable": False, "limits": ["缺少利润数据"]}):
            with self.assertRaisesRegex(AppError, "缺少利润数据"):
                long_report.coverage({}, {"需求": "分析企业利润"}, rows, self.plan)

    def test_same_url_new_publisher_edition_is_current_even_offline(self):
        old = next(t for t in module_prices.TABLES.values() if t.year == 2024)
        # A recheck of the former edition was timestamped later on the same date.
        with closing(self.store.connect()) as db, db:
            db.execute("UPDATE solar_sources SET checked=? WHERE url=?",
                       ("2026-11-29T08:00:00+00:00", old.url))
        saved = next(r for r in self.stored()[0] if r["data_url"] == old.url
                     and r.get("metric") == module_prices.METRICS["typical"])
        changed_rows = tuple((*r[:-1], "0.71" if r[2] == saved["metric"] else r[-1]) for r in old.observations)
        newer = replace(old, digest="1" * 64, observations=changed_rows)
        with patch.dict(module_prices.TABLES, {old.url: newer}):
            upgraded = SolarLibrary(self.store)
            page, = upgraded.browse("China", 2024, 2024, metric="典型价")
            self.assertEqual((page["value"], page["digest"]), ("0.71", newer.digest))
            now, = compare_evidence(self.store, [saved])["items"]
            self.assertEqual((now["status"], now["before"], now["after"]), ("changed", "0.70", "0.71"))
            self.assertEqual(upgraded.select([saved["source"]], self.plan)[0]["digest"], old.digest)

    def test_identical_scope_anchors_selected_from_three_editions_appear_once(self):
        evidence, _ = self.stored()
        notes = [r for r in evidence if not r.get("metric")]
        picks = {"paragraphs": [{"keys": ["K1", "K2", "K3"], "analysis": ""}]}
        with patch.object(long_report, "answer", return_value=picks):
            paragraph, = long_report.anchored_part({}, {}, self.plan, notes, "统计范围", 50, [], "research")
        claim = long_report.anchors_for(notes)["K1"][1]
        self.assertEqual(paragraph.count(claim), 1)
        for r in notes:
            self.assertIn("[" + r["ref"] + "]", paragraph)
