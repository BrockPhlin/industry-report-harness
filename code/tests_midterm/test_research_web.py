"""Browser service contracts that the CLI and baseline tests do not cover."""
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import tempfile
import unittest
from unittest.mock import patch

from report_app.errors import AppError
from report_app import long_report, studies
from report_app.policy import POLICIES
from report_app.research import Research
from report_app.service import Service
from report_app.store import Store


class WebResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.research = Research(Service(Store(Path(self.tmp.name) / "test.db"), {}))
        self.addCleanup(self.research.pool.shutdown)
        self.data = {"question": "新增装机多少？", "focus": ["发电新增装机"], "mode": "fixture"}

    def completed_task(self):
        response = self.research.start(self.data)
        self.research.pool.shutdown(wait=True)
        return self.research.task(response["id"])

    def test_section_selection_and_history_survive_reload(self):
        row = self.completed_task()
        self.assertEqual(row["status"], "ready")
        self.assertFalse(row["approved"])
        self.assertIn("2.78", row["markdown"])
        self.assertNotIn("588", row["markdown"])
        self.assertEqual({e["section"] for e in row["events"]}, {"发电新增装机"})
        self.assertEqual(self.research.rows()[0]["id"], row["id"])
        with self.assertRaises(AppError):
            self.research.launch(row["id"])
        with self.assertRaises(AppError):
            self.research.ask(row["id"], {"question": "来源是哪里？"})

    def test_missing_key_never_runs_live_or_silently_switches_mode(self):
        self.assertIsNone(self.research.settings()["model"])
        with self.assertRaises(AppError) as ctx:
            self.research.start(dict(self.data, mode="live"))
        self.assertEqual(ctx.exception.code, "model_not_configured")
        self.assertEqual(self.research.rows(), [])

    def test_frequency_changes_only_affect_writing_after_current_scope_is_confirmed(self):
        app = self.research
        app.config.update(MODEL_NAME="test", MODEL_API_KEY="demo", MODEL_ENDPOINT="https://example.org/test")
        annual = "按2024年中国标准晶硅组件年度典型价比较，单位元/W。"
        monthly = "按2024年中国标准晶硅组件月度现货价比较，单位元/W。"
        annual_reply = dict(reply="按年取数。", scope=annual, open_questions=[], outline=["年度典型价"])
        monthly_reply = dict(reply="需要逐月报价。", scope=monthly, open_questions=[], outline=["各月现货价"])
        with patch.object(long_report, "answer", side_effect=[annual_reply, monthly_reply]), patch.object(app, "launch") as launch:
            row = app.start(dict(workflow="discuss", question="组件最近便宜了吗？", scope=annual,
                                 source_groups=["module_prices"], target=800))
            key = row["id"]
            edited = app.plan_turn(key, dict(question="现在改成问月度现货价", scope_revision=0))["spec"]
            self.assertEqual(edited["scope"], monthly)
            self.assertEqual(edited["outline"], ["各月现货价"])
            self.assertEqual(edited["scope_change"], {"before": annual, "after": monthly})
            self.assertIn("对应频率", "".join(edited["scope_gaps"]))
            with self.assertRaises(AppError) as stale:
                app.begin(key, dict(scope_revision=0))
            self.assertEqual(stale.exception.code, "scope_revision_conflict")
            with self.assertRaises(AppError) as missing_source:
                app.begin(key, dict(scope_revision=1))
            self.assertEqual(missing_source.exception.code, "scope_source_gap")
            launch.assert_not_called()
            with self.assertRaises(AppError) as stale_editor:
                app.revise_scope(key, dict(scope=annual, target=800, style="research", scope_revision=0))
            self.assertEqual(stale_editor.exception.status, 409)
            revised = app.revise_scope(key, dict(scope=annual, target=800, style="research",
                                                  outline=["年度典型价"], scope_revision=1))["spec"]
            self.assertFalse(revised["scope_gaps"])
            self.assertEqual(revised["scope_change"]["before"], monthly)
            self.assertEqual(app.begin(key, dict(scope_revision=2))["spec"]["scope_confirmed"], True)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args, (key,))
            launch.call_args.kwargs["lease"].close()
        # Check the writing entry: an old turn asking for monthly quotes remains
        # readable in history but no longer changes the accepted yearly task.
        with patch.object(long_report, "make_plan", side_effect=AppError("已收到任务书")) as plan:
            with self.assertRaisesRegex(AppError, "已收到任务书"):
                long_report.generate(app.config, app.library, app.root, app.rows(key), app.spec(key, checkpoint=True),
                                     lambda message: None, lambda checkpoint: None)
        self.assertEqual(plan.call_args.args[1:4], (annual, annual, []))
        self.assertIn("月度", app.spec(key)["turns"][-1]["question"])

    def test_continuation_uses_new_question_over_inherited_scope_and_preset_stays_exact(self):
        import json
        app = self.research
        app.config.update(MODEL_NAME="test", MODEL_API_KEY="demo", MODEL_ENDPOINT="https://example.org/test")
        preset = json.loads((Path(__file__).resolve().parents[1] / "examples/module-price-scope.json").read_text())
        changed = dict(scope="2023—2025年中国标准晶硅组件月度现货价，单位元/W；不看年度典型价。", scope_changed=True,
                       outline=["逐月现货价"], open_questions=[], reply="这次查月度价格。")
        new_question = "年份与地区沿用上次，这次改查月度现货价。"
        with patch.object(long_report, "answer", return_value=changed) as model:
            row = app.start(dict(preset, question=new_question, parent_report_id="sample-price"))
            self.assertEqual(model.call_args.args[2]["本轮"], new_question)
            self.assertEqual(model.call_args.args[2]["当前任务书"], preset["scope"])
            self.assertEqual(row["spec"]["scope_change"], dict(before=preset["scope"], after=changed["scope"]))
            self.assertEqual(row["spec"]["outline"], ["逐月现货价"])
            self.assertTrue(row["spec"]["scope_gaps"])
            with self.assertRaises(AppError) as denied:
                app.begin(row["id"], {"scope_revision":0})
            self.assertEqual(denied.exception.code, "scope_source_gap")
        # A differently worded model acknowledgement cannot rewrite the user's
        # preset, including its precise product, price columns and source limits.
        with patch.object(long_report, "answer", return_value=dict(changed, scope_changed=False)):
            first = app.start(preset)["spec"]
            self.assertEqual((first["scope"], first["outline"]), (preset["scope"], preset["outline"]))
            self.assertIsNone(first["scope_change"])

    def test_confirmed_job_is_visible_while_waiting_for_executor(self):
        app = self.research
        app.config.update(MODEL_NAME="test", MODEL_API_KEY="demo", MODEL_ENDPOINT="https://example.org/test")
        peer = Research(Service(app.store, app.config))
        self.addCleanup(peer.pool.shutdown)
        reply = dict(reply="年份已确定。", scope="2024年新增装机", open_questions=[], outline=[])
        with patch.object(long_report, "discuss", return_value=reply):
            key = app.start(dict(workflow="discuss", question="查2024年新增装机"))["id"]
        in_queue = Event()
        release = Event()

        def pause_before_submission(key, *, lease):
            try:
                in_queue.set()
                self.assertTrue(release.wait(5))
            finally:
                lease.close()

        with patch.object(app, "launch", side_effect=pause_before_submission), ThreadPoolExecutor(max_workers=1) as pool:
            starting = pool.submit(app.begin, key, {"scope_revision": 0})
            try:
                self.assertTrue(in_queue.wait(5))
                for reader in (app, peer):
                    self.assertEqual(reader.task(key)["status"], "running")
                with self.assertRaises(AppError) as duplicate:
                    peer.begin(key)
                self.assertEqual(duplicate.exception.status, 409)
            finally:
                release.set()
            starting.result(timeout=5)
        with self.assertRaises(AppError) as missing:
            app.begin("missing-job")
        self.assertEqual(missing.exception.status, 409)

    def test_invalid_scope_rejected(self):
        for focus in ([], None, ["不存在"], ["发电新增装机"] * 2):
            with self.subTest(focus=focus), self.assertRaises(AppError):
                self.research.start(dict(self.data, focus=focus))

    def test_reference_selection_survives_edits_and_is_locked_when_writing(self):
        self.research.config.update(MODEL_NAME="fixture", MODEL_API_KEY="test-only",
                                    MODEL_ENDPOINT="https://example.invalid/chat")
        choice = ["pvps-china-2025", "stanford-ai-index-2026"]
        edit = dict(scope="中国光伏市场", target=1250, style="market", outline=["并网口径"])
        with patch.object(long_report, "discuss", return_value=dict(reply="先确定统计口径", scope="中国光伏市场", open_questions=[], outline=[])) as discuss:
            row = self.research.start(dict(question="口径如何比较？", workflow="discuss", reference_ids=choice))
            key = row["id"]
            self.assertEqual([r["id"] for r in discuss.call_args.kwargs["references"]], choice)
            self.research.revise_scope(key, edit)
            self.assertEqual(self.research.spec(key)["reference_ids"], choice)
            with self.assertRaises(AppError):
                self.research.revise_scope(key, dict(edit, reference_ids=["unknown"]))
            self.assertEqual(self.research.spec(key)["reference_ids"], choice)
            revised = self.research.revise_scope(key, {"reference_ids": []})["spec"]
            self.assertEqual({k: revised[k] for k in edit}, edit)
            self.research.plan_turn(key, {"question": "确认范围"})
            self.assertEqual(discuss.call_args.kwargs["references"], [])
        with patch.object(self.research, "launch"):
            self.research.begin(key)
            with self.assertRaises(AppError):
                self.research.revise_scope(key, dict(edit, reference_ids=choice))

    def test_industry_choice_can_add_in_scope_retrieval_but_not_widen_it(self):
        plan = dict(title="市场概况", regions=["China"], start=2025, end=2025, keywords=[],
                    industry_reference_ids=["pvps-china-2025", "stanford-ai-index-2026"])
        self.assertEqual([job[3] for job in studies.jobs(plan)], [studies.STUDIES[1].landing])
        self.assertEqual(studies.jobs(dict(plan, regions=["Germany"])), [])
        self.assertEqual(studies.jobs(dict(plan, start=2026, end=2026)), [])
        self.assertEqual(studies.jobs(dict(plan, industry_reference_ids=[])), [])

    def test_library_identifies_documents_by_origin_and_reopens_passages(self):
        library = self.research.library
        ref = studies.STUDIES[0]
        proof = [("测试页码", "测试摘记。")]
        observations = [("China", 2025, "测试指标", "GW", "8")]
        expected = {s["id"]: s["kind"] for s in library.summary()["sources"]}
        for url, obs, kind in ((POLICIES[0].url, [], "policy"), (ref.landing, observations, "study"),
                               ("https://example.invalid/table", observations, "data"),
                               ("https://example.invalid/notice", [], "release")):
            key, _ = library.ingest(url, "任意标题", "同一发布者", url, lambda raw: (obs, proof),
                                    loader=lambda url: b"fixture")
            expected[key] = kind
            self.assertEqual(library.passages(key), [dict(locator=proof[0][0], text=proof[0][1])])
        sources = library.summary()["sources"]
        self.assertEqual({s["id"]: s["kind"] for s in sources}, expected)
        with self.assertRaises(AppError) as missing:
            library.passages(max(expected) + 1)
        self.assertEqual(missing.exception.status, 404)

    def test_error_is_persistent_and_safe_to_display(self):
        with patch("pv_brief.create_run", side_effect=RuntimeError("private diagnostic detail")):
            row = self.completed_task()
        self.assertEqual(row["status"], "failed")
        self.assertNotIn("private", json.dumps(row))
