"""Check the archived classroom example without model, rendering or network dependencies."""
from hashlib import sha256
import json
from xml.etree import ElementTree
from zipfile import ZipFile

from .build_defense import PPT, SOURCE, STAGE, STEM, inspect_pptx


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_final():
    deck = load(SOURCE)
    slides = deck["slides"]
    assert len(slides) == deck["formal_slides"] and sum(s["seconds"] for s in slides) <= 420
    inspect_pptx(PPT / (STEM + ".pptx"), slides)
    script = (PPT / "逐页讲稿.md").read_text(encoding="utf-8")
    assert all(s["speech"].strip() and s["speech"] in script for s in slides)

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

    for pdf in [PPT / (STEM + ".pdf"), demo / "brief.pdf", *(STAGE / "report").glob("*.pdf")]:
        with pdf.open("rb") as stream:
            assert stream.read(5) == b"%PDF-", pdf
    with ZipFile(next((STAGE / "report").glob("*会议纪要*工作底稿*.docx"))) as archive:
        form = ElementTree.fromstring(archive.read("word/document.xml"))
        tags = [next(iter(node.attrib.values())) for node in form.findall(".//{*}sdtPr/{*}tag")]
        assert len(set(tags)) == len(tags) and len(tags) >= 3
    with next((STAGE / "video").glob("*.mp4")).open("rb") as stream:
        assert stream.read(8)[4:] == b"ftyp"
