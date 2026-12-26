"""Check the archived classroom example without model, rendering or network dependencies."""
from hashlib import sha256
import json
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .build_defense import PPT, SOURCE, STAGE, STEM, check_inputs, inspect_pptx, manuscript


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_fresh_catalog():
    """Recount the three status labels displayed for references in a new local workspace."""
    sys.path.insert(0, str(STAGE.parents[1] / "code"))
    try:
        from report_app.reference_catalog import catalog
        from report_app.solar_data import SolarLibrary
        from report_app.store import Store
    finally:
        sys.path.pop(0)

    with TemporaryDirectory() as tmp:
        sources = SolarLibrary(Store(Path(tmp) / "catalog.sqlite")).summary()["sources"]
    reports = catalog()
    by_id = {s["reference_id"]: s for s in sources
             if s.get("reference_id") and (s["observations"] or s["passages"])}
    verified = [by_id[r["id"]] for r in reports if r["id"] in by_id]
    data = sum(bool(s["observations"]) for s in verified)
    methods = sum(r["role"] == "method" for r in reports)
    assert (len(reports), methods, data, len(verified) - data, len(reports) - len(verified)) == (
        43, 2, 16, 22, 5), "资料库更新后，请同步答辩问答第 4 题及使用说明。"


def check_final():
    check_fresh_catalog()
    deck = load(SOURCE)
    check_inputs(deck)
    slides = deck["slides"]
    assert len(slides) == deck["formal_slides"] and sum(s["seconds"] for s in slides) <= 420
    inspect_pptx(PPT / (STEM + ".pptx"), slides)
    script = (PPT / "逐页讲稿.md").read_text(encoding="utf-8")
    assert script == manuscript(deck), "逐页讲稿与演示源码不同步"
    assert (PPT / "答辩问答.md").read_text(encoding="utf-8").count("\n## ") == 10

    tests = STAGE / "evidence/tests"
    run = load(tests / "observations.json")
    suites = load(tests / "suites.json")
    assert run["candidate_commit"].startswith(deck["software_commit"])
    assert run["regression"] == {key: len(val["passed"]) for key, val in suites.items()}
    assert set(run["checks"]) == {f"TC{i:02}" for i in range(1, 12)}

    # The scene downloads a draft comparison first. Approval changes the text of the
    # status line and therefore the digest, but must keep the same evidence pairings.
    demo = STAGE / "evidence/demo"
    evidence = load(demo / "evidence.json")
    draft = load(demo / "revision.json")
    final = load(demo / "approved-revision.json")
    assert draft["current"]["id"] == final["current"]["id"] == evidence["id"]
    assert not draft["current"]["approved"] and final["current"]["approved"] and evidence["approved"]
    assert draft["items"] == final["items"] and draft["parent"] == final["parent"]
    assert final["counts"]["retained"] == 3 and final["counts"]["removed"] == 6
    markdown = (demo / "brief.md").read_bytes()
    assert sha256(markdown).hexdigest() == evidence["markdown_sha256"] == final["current"]["markdown_sha256"]
    assert [(r["ref"], r["raw_series"][0][1]) for r in evidence["evidence"]] == [
        ("E1", "1.00"), ("E2", "0.70"), ("E3", "0.69")]
    assert any(r["status"] == "retained" and r["before"][0]["refs"] == ["E5"]
               and r["after"][0]["refs"] == ["E2"] for r in final["items"])

    assert run["prior_defect"]["result"]["launch_count"] == 1
    assert run["checks"]["TC01"]["launch_count"] == 0
    handoff = run["checks"]["TC07"]
    assert {case["width"] for case in handoff["browser"]} == {390, 1440}
    for case in handoff["browser"]:
        assert case["rejectedTablePreviews"] == 3
        assert set(case["scopeBlocked"]) == {"monthly", "weighted"}
        assert case["source"] == "E5" and case["current"] == "E2"
        assert case["actualDeltas"] == ["-0.30", "-0.01"]
        assert case["trialDeltas"] == ["-0.29", "-0.02"]
        assert case["pdfBytes"] > 0
    assert run["checks"]["TC11"]["archiveHashesUnchanged"]

    reports = STAGE / "report"
    # Guard against carrying a machine version or a percentile over from the previous run.
    report = (reports / "系统测试报告.md").read_text(encoding="utf-8")
    for label, field in [("macOS", "macos"), ("SQLite", "sqlite"), ("Python", "python"),
                         ("LangGraph", "langgraph"), ("Chrome", "chromium"), ("Playwright", "playwright")]:
        assert f"{label} {run[field]}" in report, f"{label} 版本与实测记录不同"
    assert run["code_sha256"][:12] in report
    for stat in ["median_ms", "p95_ms"]:
        assert str(run["checks"]["TC10"][stat]) + "毫秒" in report
    version = deck["version"]
    expected = {f"第11组_{name}_{version}.pdf" for name in
                ["系统测试报告", "软件需求规格书", "过程总结报告", "会议纪要汇编", "终期设计变更说明"]}
    assert {p.name for p in reports.glob("*.pdf")} == expected
    meetings = (reports / "会议纪要汇编.md").read_text(encoding="utf-8")
    assert re.findall(r"^# (M\d\d)", meetings, flags=re.MULTILINE) == [f"M{i:02d}" for i in range(1, 7)]
    assert meetings.count("记录人　程文博") == 6 and meetings.count("会议日期　") == 6
    for report_source in reports.glob("*.md"):
        front = report_source.read_text(encoding="utf-8").split("<!-- pagebreak -->", 1)[0]
        assert f"**版本**：{version}" in front, f"请核对 {report_source.name} 封面的材料版本。"
    for pdf in [PPT / (STEM + ".pdf"), PPT / "第11组-终期讲稿与答疑.pdf",
                demo / "brief.pdf", *reports.glob("*.pdf")]:
        with pdf.open("rb") as stream:
            assert stream.read(5) == b"%PDF-", pdf
    clip = STAGE / "video"
    assert [p.name for p in clip.glob("*.mp4")] == [f"第11组_项目展示_{version}.mp4"]
    with next(clip.glob("*.mp4")).open("rb") as stream:
        assert stream.read(8)[4:] == b"ftyp"
    timed = load(clip / "chapters.json")
    assert timed["stamp"] == deck["software_commit"]
    assert 0 < timed["seconds"] <= slides[4]["seconds"], "录屏超出第 5 页现场演示时段"
    assert f'{timed["seconds"]:.2f} 秒' in (STAGE / "README.md").read_text(encoding="utf-8")
    elapsed = 0
    for marker in timed["markers"]:
        assert abs(marker["start"] - elapsed) < 0.01
        elapsed += marker["duration"]
    assert len(timed["markers"]) == 10 and abs(elapsed - timed["seconds"]) < 0.01
    vtt = (clip / "旁白.vtt").read_text(encoding="utf-8")
    hh, mm, ss = vtt.split("--> ")[-1].splitlines()[0].split(":")
    assert abs(3600 * int(hh) + 60 * int(mm) + float(ss) - elapsed) < 0.01
