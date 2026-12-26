"""Offline edits must refer to the exact observations cited by the source study."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from report_app import knowledge, price_brief
from report_app.errors import AppError
from report_app.report_revision import compare_with_parent
from report_app.research import Research
from report_app.service import Service
from report_app.store import Store


class PriceBriefTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Research(Service(Store(Path(tmp.name) / "new.sqlite"), {}))
        self.addCleanup(self.app.pool.shutdown)
        self.request = dict(years=[2025, 2023, 2024], column="typical", confirm=True)

    def test_source_column_and_nonconsecutive_years_match_chart_and_text(self):
        for column, expected in (("min", ["0.90", "0.60"]), ("max", ["1.80", "0.90"]),
                                 ("typical", ["1.00", "0.69"])):
            with self.subTest(column=column):
                row = price_brief.create_price_brief(self.app, dict(self.request, years=[2025, 2023], column=column))
                self.assertEqual(row["status"], "ready")
                self.assertFalse(row["approved"])
                self.assertEqual(row["spec"]["parent_report_id"], "sample-price")
                self.assertNotIn("2024", row["markdown"].split("## 资料来源")[0])
                self.assertEqual([p["value"] for p in row["chart"]["points"]], expected)
                for year, value in zip((2023, 2025), expected):
                    self.assertIn(f"| {year} | {value} |", row["markdown"])
                self.assertIn({"typical":"-0.31", "min":"-0.30", "max":"-0.90"}[column], row["markdown"])
                self.assertEqual(compare_with_parent(self.app, row["id"])["counts"]["retained"], 2)

    def test_respects_original_edition_and_does_not_promote_drafts(self):
        with closing(self.app.store.connect()) as db, db:
            db.execute("UPDATE solar_observations SET value='0.71' WHERE year=2024 AND metric=?",
                       ("标准晶硅组件年度典型价",))
        row = price_brief.create_price_brief(self.app, self.request)
        self.assertIsNone(knowledge.approved_archive(self.app, row["id"]))
        result = compare_with_parent(self.app, row["id"])
        self.assertEqual(result["counts"]["retained"], 3)
        self.assertEqual(result["counts"]["removed"], 6)
        item = next(i for i in result["items"] if i["year"] == 2024 and i["status"] == "retained")
        self.assertEqual(item["before"][0]["refs"], ["E5"])
        self.assertEqual(item["after"][0]["refs"], ["E2"])
        self.assertEqual(item["after"][0]["value"], "0.70")
        self.assertIn("| 2024 | 0.70 | -0.30 |", row["markdown"])
        self.assertIn("| 2025 | 0.69 | -0.01 |", row["markdown"])

    def test_bad_scope_never_creates_a_report(self):
        for change in (dict(years=[2023]), dict(years=[2023, 2023]), dict(years=[2023, 2026]),
                       dict(years=["2023", 2024]), dict(column="average"), dict(confirm=1)):
            with self.subTest(change=change), self.assertRaises(AppError):
                price_brief.create_price_brief(self.app, dict(self.request, **change))
        self.assertEqual(self.app.rows(), [])

    def test_unsupported_requests_are_rejected_at_write_time(self):
        self.assertTrue(price_brief.check_price_scope({})["allowed"])
        for kind, gap in [("monthly", "逐月报价"), ("weighted", "成交量")]:
            with self.subTest(frequency=kind):
                data = dict(self.request, frequency=kind)
                answer = price_brief.check_price_scope(data)
                self.assertFalse(answer["allowed"])
                self.assertIn(gap, answer["message"])
                with self.assertRaises(AppError) as caught:
                    price_brief.create_price_brief(self.app, data)
                self.assertEqual(caught.exception.code, "unsupported_price_scope")
        for invalid in (None, True, [], "arbitrary"):
            with self.assertRaises(AppError):
                price_brief.create_price_brief(self.app, dict(self.request, frequency=invalid))
        self.assertEqual(self.app.rows(), [])

    def test_two_adjacent_differences_have_one_price_in_common(self):
        row = price_brief.create_price_brief(self.app, self.request)
        comparison = compare_with_parent(self.app, row["id"])
        self.assertTrue(all("uses" not in item for item in comparison["items"] if not item["after"]))
        retained = {item["year"]:item["uses"] for item in comparison["items"] if item["after"]}
        self.assertEqual([len(retained[y]["changes"]) for y in (2023, 2024, 2025)], [1, 2, 1])
        self.assertEqual([r["delta"] for r in retained[2024]["changes"]], ["-0.30", "-0.01"])
        self.assertIn("0.70 元/W。 [E2]", retained[2024]["sentences"][1])
        self.assertTrue(all(s in row["markdown"] for s in retained[2024]["sentences"]))

    def test_uses_follow_selected_rows_and_skip_inconsistent_tables(self):
        row = price_brief.create_price_brief(self.app, dict(self.request, years=[2023, 2025]))
        used = price_brief.brief_uses(row)
        self.assertEqual(used["E1"]["changes"], used["E2"]["changes"])
        self.assertEqual(used["E2"]["changes"][0]["start"], 2023)
        self.assertEqual(used["E2"]["changes"][0]["delta"], "-0.31")
        row["markdown"] = row["markdown"].replace("-0.31", "-0.32")
        self.assertEqual(price_brief.brief_uses(row), {})
