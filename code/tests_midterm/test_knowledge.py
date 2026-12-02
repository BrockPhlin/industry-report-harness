"""Exercise report-scoped aliases, vintage pinning, and the actual writer checkpoint."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from report_app import knowledge, long_report
from report_app.errors import AppError
from report_app.research import Research
from report_app.service import Service
from report_app.store import Store


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Research(Service(Store(Path(tmp.name)/"library.db"),
                                    dict(MODEL_NAME="fixture", MODEL_API_KEY="dummy", MODEL_ENDPOINT="https://example.org/chat")))
        self.addCleanup(self.app.pool.shutdown)
        self.price = knowledge.list_units(self.app,"2024 年组件典型价","sample-price")["items"][0]
        self.plan = dict(regions=["China"],start=2024,end=2024,sections=["年度典型价"])

    def publish_local(self, folder, body):
        reviewed = folder / "reviewed"
        reviewed.mkdir(exist_ok=True)
        (reviewed / "brief.md").write_text(body)
        (reviewed / "brief.pdf").write_bytes(b"%PDF-1.7")
        (reviewed / "confirmation.json").write_text(json.dumps({
            "markdown_sha256": sha256(body.encode()).hexdigest()
        }))

    def test_source_vintages_stay_separate_and_old_report_keeps_its_reference(self):
        self.assertEqual(self.price["value"], "0.70")
        self.assertTrue(self.price["is_current"])
        self.assertEqual(self.price["reports"][0]["ref"],"E5")
        archive_id = self.price["version_id"]
        # Inject a corrected transcription in the exact same edition, leaving the sample intact.
        with closing(self.app.store.connect()) as db, db:
            db.execute("UPDATE solar_observations SET value='0.71' WHERE year=2024 AND metric=?",(self.price["metric"],))
        default = knowledge.list_units(self.app,"2024 年组件典型价")["items"][0]
        archive = knowledge.list_units(self.app,"2024 年组件典型价","sample-price")["items"][0]
        self.assertEqual(default["unit_id"],archive["unit_id"])
        self.assertEqual(default["value"],"0.71")
        self.assertEqual(archive["version_id"],archive_id)
        self.assertEqual({r["value"] for r in archive["versions"]},{"0.70","0.71"})
        self.assertFalse(archive["is_current"])
        self.assertRaises(AppError,knowledge.resolve,self.app,[archive_id,default["version_id"]])

    def test_database_does_not_substitute_an_unrelated_source_with_same_old_numeric_id(self):
        row = json.loads((knowledge.SAMPLE/"evidence.json").read_text())["evidence"][4]
        identifier = "a"*32
        with closing(self.app.store.connect()) as db, db:
            db.execute("INSERT INTO research(id,question,created) VALUES(?,?,?)",(identifier,"不同发布方的历史稿","2026-01-01"))
        out=self.app.root/identifier
        out.mkdir(parents=True)
        foreign = dict(row, ref="E22",publisher="另一发布方",data_url="https://example.org/new.csv",
                       url="https://example.org/new.csv",raw_series=[[2023,"1.11"],[2024,"1.12"]])
        (out/"trace.json").write_text(json.dumps({"evidence":[foreign,dict(foreign,ref="E23",metric="未引用指标")]}))
        (out/"draft.md").write_text("采用的同一序列 [E22]\n## 资料来源\n[E23] 仅列入来源目录")
        self.assertRaises(AppError,knowledge.list_units,self.app,"",identifier)
        self.assertFalse(any(r["id"]==identifier for item in knowledge.list_units(self.app)["items"] for r in item["reports"]))
        self.publish_local(out,(out/"draft.md").read_text())
        items=knowledge.list_units(self.app,report_id=identifier)["items"]
        self.assertEqual({i["year"] for i in items},{2023,2024})
        self.assertEqual(len(items),2)
        self.assertTrue(all(not i["is_current"] for i in items))
        self.assertNotIn(self.price["unit_id"],[i["unit_id"] for i in items])

    def test_confirmed_origin_only_and_tampered_archive_never_starts_a_followup(self):
        with patch.object(long_report,"discuss",return_value=dict(scope="中国年度典型价",reply="请确认。",open_questions=[],outline=[])) as model:
            task=self.app.start(dict(workflow="discuss",question="中国年度价格？"))
            key=task["id"]
            folder=self.app.root/key
            folder.mkdir()
            (folder/"trace.json").write_text('{"evidence":[]}')
            (folder/"draft.md").write_text("未确认的初稿")
            def followup():
                return self.app.start(dict(workflow="discuss",parent_report_id=key,question="沿用原稿"))
            model.reset_mock()
            with self.assertRaises(AppError) as draft:
                followup()
            self.assertEqual(draft.exception.code,"report_not_approved")
            model.assert_not_called()
            self.publish_local(folder,"已确认的报告")
            self.assertEqual(followup()["spec"]["parent_report_id"],key)
            (folder/"reviewed/brief.md").write_text("被改过的稿")
            self.assertRaises(AppError,followup)

    def test_corrupt_approved_archive_isolated_from_other_reports_and_cannot_start_followup(self):
        with patch.object(long_report, "discuss", return_value=dict(scope="年度价格", reply="确认范围。",
                                                                   open_questions=[], outline=[])) as model:
            task = self.app.start(dict(workflow="discuss", question="研究年度价格"))
            key = task["id"]
            folder = self.app.root / key
            folder.mkdir()
            self.publish_local(folder, "待复核的年度研究")
            receipt = folder/"reviewed/confirmation.json"
            trace = folder/"trace.json"
            good_receipt = receipt.read_bytes()
            for broken_trace, broken_receipt in (
                (b'{"evidence":', good_receipt), (b'{"evidence":{}}', good_receipt),
                (b'{"evidence":[{"ref":"E1","raw_series":[1]}]}', good_receipt),
                (b'{"evidence":[]}', b'[]'),
            ):
                with self.subTest(trace=broken_trace, receipt=broken_receipt):
                    trace.write_bytes(broken_trace)
                    receipt.write_bytes(broken_receipt)
                    items = knowledge.list_units(self.app,"2024年度典型价")["items"]
                    self.assertEqual(items[0]["value"], "0.70")
                    with self.assertRaises(AppError) as error:
                        knowledge.list_units(self.app, report_id=key)
                    self.assertEqual((error.exception.status, error.exception.code), (409, "report_not_approved"))
                    with self.assertRaisesRegex(AppError, "归档文件不完整"):
                        self.app.start(dict(workflow="discuss", question="续研", parent_report_id=key))
            self.assertEqual(model.call_count, 1)

    def test_rounded_archive_recovers_unique_historical_precision_or_skips(self):
        ref=json.loads((knowledge.SAMPLE/"evidence.json").read_text())["evidence"][4]
        ref=dict(ref,series=[[2024,"0.10"]])
        ref.pop("raw_series",None)
        with closing(self.app.store.connect()) as db, db:
            db.execute("UPDATE solar_observations SET value='0.104' WHERE year=2024 AND metric=?",(ref["metric"],))
            actual=list(knowledge.observations(ref,db))
            self.assertEqual([(r["year"],r["value"]) for r in actual],[(2024,"0.104")])
            self.assertEqual(list(knowledge.observations(dict(ref,digest="unknown"),db)),[])
            self.assertEqual(list(knowledge.observations(dict(ref,series=[[2024,"0.50"]]),db)),[])
            # Two reparses of the same raw PDF can round to the same display.
            source=db.execute("SELECT * FROM solar_sources WHERE url=?",(ref["data_url"],)).fetchone()
            new=db.execute("INSERT INTO solar_sources(url,digest,raw_digest,publisher) VALUES(?,?,?,?)",
                           (source["url"],"different-parser",source["raw_digest"],source["publisher"])).lastrowid
            db.execute("INSERT INTO solar_observations VALUES(?,?,?,?,?,?)",(new,"China",2024,ref["metric"],ref["unit"],"0.103"))
            self.assertEqual(list(knowledge.observations(ref,db)),[])

    def test_quantity_and_price_sources_are_checked_in_both_directions(self):
        for region, metric, unit in (("Canada","年末累计光伏装机","GWac"),("Australia","年度新增光伏装机","MWdc")):
            observation=dict(self.price,region=region,metric=metric,unit=unit)
            spec=dict(scope_current=True,scope=f"{region} 2024年只查组件年度典型价，单位元/W",source_groups=["module_prices"])
            with self.subTest(region):
                self.assertTrue(knowledge.conflict(observation,spec,""))
                spec["source_groups"]=[]
                self.assertTrue(knowledge.conflict(observation,spec,""))
                spec["scope"]=f"{region} 2024年比较组件年度典型价和装机，分别列出元/W和{unit}"
                spec["source_groups"]=["module_prices","international"]
                self.assertFalse(knowledge.conflict(observation,spec,""))

    def test_capacity_basis_and_excluded_price_columns(self):
        def reason(item, scope):
            return knowledge.conflict(item, {"scope":scope, "scope_current":True}, "")
        # Controlled observations share year, region, metric and nominal scale;
        # only the AC/DC basis differs.
        ac = dict(self.price, metric="年末累计光伏装机", unit="GWac")
        dc = dict(ac, unit="GWdc")
        unknown = dict(ac, unit="GW")
        for scope in ("只看2024年装机，单位GWac", "光伏交流侧装机", "累计装机不看直流侧"):
            with self.subTest(scope=scope):
                self.assertFalse(reason(ac, scope))
                self.assertTrue(reason(dc, scope))
                self.assertTrue(reason(unknown, scope))
        self.assertTrue(reason(ac, "只统计 GWdc 装机"))
        self.assertFalse(reason(dc, "只统计 GWdc 装机"))
        for record in (ac, dc):
            self.assertFalse(reason(record, "对照 GWac 和 GWdc 的累计装机"))
            self.assertFalse(reason(record, "并列比较交直流侧装机"))
        self.assertFalse(reason(unknown, "全国光伏累计装机"))
        self.assertFalse(reason(unknown, "全国光伏累计装机，不区分交直流口径"))
        self.assertFalse(reason(dict(unknown, metric="交流侧并网容量"), "只看GWac装机"))
        self.assertTrue(reason(unknown, "并列比较交直流侧装机"))
        maximum = dict(self.price, metric="标准晶硅组件年度最高价")
        for scope in ("只看年度最高价不看典型价", "不用典型价只看最高价", "年度价格，不用典型价"):
            with self.subTest(scope=scope):
                self.assertTrue(reason(self.price, scope))
                self.assertFalse(reason(maximum, scope))

    def test_precise_scope_changes_do_not_silently_keep_the_wrong_observation(self):
        def reason(scope):
            spec = dict(scope_current=True, scope=scope, source_groups=[], turns=[{"question":"沿用旧稿"}])
            return knowledge.conflict(self.price, spec, "之前查典型价")
        for scope in ("2024年组件改问最高价", "只查德国2024年组件典型价",
                      "2024年组件典型价，仅采用国家能源局数据", "只看2024年新增装机",
                      "只看2023年、2025年数据"):
            with self.subTest(scope=scope):
                self.assertTrue(reason(scope))
        for scope in ("中国组件典型价，参考2025年发布的年报，统计2024年",
                      "研究中国组件典型价，例如2023年写稿的格式",
                      "中国2023—2025年度典型价，不讨论月度和最高价"):
            with self.subTest(scope=scope):
                self.assertEqual(reason(scope),"")
        self.assertIn("典型",self.price["recommendation_reason"])

    def test_selection_persists_and_incompatible_scope_blocks_confirmation(self):
        with patch.object(long_report,"discuss",return_value=dict(scope="年度典型价",reply="请确认典型价。",open_questions=[],outline=["年度价格"])), patch.object(self.app,"launch") as launch:
            task=self.app.start(dict(workflow="discuss",question="中国组件价格怎样？",scope="2024年中国年度典型价",
                                     parent_report_id="sample-price"))
            key=task["id"]
            result=self.app.select_knowledge(key,{"version_ids":[self.price["version_id"]]})
            self.assertEqual(result["spec"]["parent_report_id"],"sample-price")
            self.assertEqual(self.app.spec(key)["knowledge_version_ids"],[self.price["version_id"]])
            with self.assertRaises(AppError):
                self.app.select_knowledge(key,{"scope_revision":task["spec"]["scope_revision"],"version_ids":[]})
            self.app.revise_scope(key,dict(scope="2024年中国组件月度现货价",target=800,style="research"))
            self.assertTrue(knowledge.list_units(self.app,task_id=key)["selection_conflicts"])
            with self.assertRaises(AppError) as blocked:
                self.app.begin(key)
            self.assertEqual(blocked.exception.code,"knowledge_scope_conflict")
            launch.assert_not_called()
            self.app.revise_scope(key,dict(scope="2024年中国组件年度典型价",target=800,style="research"))
            self.app.begin(key)
            self.assertRaises(AppError,self.app.select_knowledge,key,{"version_ids":[]})

    def test_real_retrieval_checkpoint_uses_explicit_version_once_with_new_local_ref(self):
        original=json.loads((knowledge.SAMPLE/"evidence.json").read_text())["evidence"]
        fresh=[dict(r,series=[[2024,"0.71"]],raw_series=[[2024,"0.71"]]) if r["ref"]=="E5" else r for r in original]
        selected=knowledge.resolve(self.app,[self.price["version_id"]])
        spec=dict(scope="年度典型价",turns=[],target=800,knowledge_records=selected,
                  checkpoint=dict(plan=dict(self.plan,keywords=["典型价"])))
        with patch.object(self.app.library,"collect",return_value=(fresh,[])), patch.object(long_report,"coverage",side_effect=AppError("测试止于覆盖检查")):
            with self.assertRaisesRegex(AppError,"测试止于覆盖检查"):
                long_report.generate({},self.app.library,self.app.root,dict(id="1",question="年度典型价"),spec,
                                     lambda m:None,lambda c:None)
        picked=[r for r in spec["checkpoint"]["evidence"] if r.get("knowledge_selected")]
        self.assertEqual(len(picked),1)
        self.assertEqual(picked[0]["series"],[[2024,"0.70"]])
        self.assertNotEqual(picked[0]["ref"],"E5")
        self.assertEqual(picked[0]["locator"],self.price["locator"])
        self.assertNotIn("0.71",json.dumps(spec["checkpoint"]["evidence"]))
