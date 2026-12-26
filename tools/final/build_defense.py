"""Build the defense from slides.json using the team's blue-and-white PDF template.

Run with Python 3.12, tools/requirements.txt, Node 22+ and @oai/artifact-tool available.
Slide images and full speaker notes share the same source as the rehearsal script.
"""
import json
import os
import subprocess
from pathlib import Path
from posixpath import normpath, join
import struct
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

STAGE = ROOT / "presentations/03-final"
PPT = STAGE / "ppt"
SOURCE = PPT / "slides.json"
STEM = "第11组-终期答辩"


def material_links(slide, directory):
    links = []
    for source in slide["sources"]:
        if source.startswith("https://"):
            name = ("PR #" + source.split("/")[-1] if "/pull/" in source else
                    "Gemini Deep Research" if "blog.google" in source else
                    "NotebookLM" if "support.google" in source else
                    "IEA PVPS 表 6" if "iea-pvps.org" in source else source.split("/")[-1])
            links.append(f"[{name}]({source})")
        else:
            filename = ROOT / source
            if not filename.is_file():
                raise FileNotFoundError(filename)
            links.append(f"[{filename.name}]({Path(os.path.relpath(filename,directory)).as_posix()})")
    return " · ".join(links)


def time_plan(deck):
    total = sum(slide["seconds"] for slide in deck["slides"])
    return (f"{len(deck['slides'])} 页共 {total//60} 分 {total%60} 秒，含第 5 页现场演示 90 秒。"
            f"另留 {420-total} 秒用于切屏和停顿。")


def check_inputs(deck):

    slides = deck["slides"]
    if len(slides) != deck["formal_slides"] or not 0 < sum(s["seconds"] for s in slides) <= 420:
        raise ValueError("请核对页数与展示用时（含演示共 7 分钟）。")
    if slides[4]["id"] != "demo" or slides[4]["seconds"] != 90:
        raise ValueError("须同步更新第 5 页演示操作和计时说明。")
    results = json.loads((STAGE / "evidence/tests/observations.json").read_text(encoding="utf-8"))
    if not results["candidate_commit"].startswith(deck["software_commit"]):
        raise ValueError("请先核对答辩与验收使用的软件版本。")
    cases = results["checks"]
    if (len(cases) != 11 or sum(results["regression"].values()) != 178
            or len(cases["TC07"]["matrix"]) != 12):
        raise ValueError("验收统计有变化，请核对第 9 页及讲稿。")
    for slide in slides:
        if not slide["speech"].strip() or slide["seconds"] <= 0:
            raise ValueError("请补全讲稿和时间：" + slide["title"])
        material_links(slide, PPT)


def manuscript(deck):

    lines = ["# 第 11 组《产业智能报告生成系统》终期答辩讲稿", "",
             "展示人　程文博　｜　" + deck["date"] + "　｜　" + deck["version"],
             "", time_plan(deck) + "问答另计 3 分钟。", "",
             "讲稿正文与 PPTX 演讲者备注一致。操作提示和核对材料仅供彩排。", "",
             "按[运行说明](../../../README.md)准备环境。Mac 上双击“启动光伏研究室.command”打开演示首页。"
             "检查 Typst 和下载目录。现场走离线简报，无需模型密钥。"]
    elapsed = 0
    for idx, slide in enumerate(deck["slides"], 1):
        start = elapsed
        elapsed += slide["seconds"]
        interval = f"{start//60}:{start%60:02d}–{elapsed//60}:{elapsed%60:02d}"
        lines.extend(["", f"## {idx}　{slide['title']}", "", f"{interval}　｜　{slide['seconds']} 秒",
                      "", slide["speech"], "", "> **操作提示**　" + slide["cue"], "",
                      "**核对材料**　" + material_links(slide, PPT)])
    return "\n".join(lines) + "\n"


def inspect_pptx(path, slides):
    with ZipFile(path) as archive:
        if archive.testzip() or len([s for s in archive.namelist() if s.startswith("ppt/slides/slide")
                                    and s.endswith(".xml")]) != len(slides):
            raise ValueError("演示文件损坏或页数不符。")
        presentation = ElementTree.fromstring(archive.read("ppt/presentation.xml"))
        size = presentation.find("{*}sldSz")
        width, height = int(size.get("cx")), int(size.get("cy"))
        if (width, height) != (12192000, 6858000):
            raise ValueError("请用 16:9 的原始课程模板。")
        for number, spec in enumerate(slides, 1):
            page = ElementTree.fromstring(archive.read(f"ppt/slides/slide{number}.xml"))
            if len(page.findall(".//{*}pic")) != 1 or page.findall(".//{*}sp"):
                raise ValueError(f"第 {number} 页不是纯图片。")
            # Resolve the image via the slide relationship, including absolute OPC part names.
            frame = page.find(".//{*}pic/{*}spPr/{*}xfrm")
            assert frame.find("{*}off").attrib == {"x": "0", "y": "0"}
            assert frame.find("{*}ext").attrib == {"cx": str(width), "cy": str(height)}
            blip = page.find(".//{*}pic/{*}blipFill/{*}blip")
            ref = next(v for k, v in blip.attrib.items() if k.endswith("}embed"))
            rels = ElementTree.fromstring(archive.read(f"ppt/slides/_rels/slide{number}.xml.rels"))
            img = next(r.get("Target") for r in rels if r.get("Id") == ref and r.get("Type").endswith("/image"))
            raw = archive.read(normpath(join("ppt/slides", img)).lstrip("/"))
            if raw[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", raw[16:24]) != (2560, 1440):
                raise ValueError(f"第 {number} 页图片分辨率不符。")
            notes = ElementTree.fromstring(archive.read(f"ppt/notesSlides/notesSlide{number}.xml"))
            body = next(shape for shape in notes.findall(".//{*}sp")
                        if shape.find(".//{*}ph[@type='body']") is not None)
            paragraphs = ["".join(t.text or "" for t in p.findall(".//{*}t"))
                          for p in body.findall(".//{*}p")]
            if "\n".join(paragraphs) != spec["speech"]:
                raise ValueError(f"第 {number} 页备注与讲稿不符。")


def build():
    import pypdfium2 as pdfium
    from build_pdfs import build_slide_pdf, register_fonts

    deck = json.loads(SOURCE.read_text(encoding="utf-8"))
    check_inputs(deck)
    previews = ROOT / ".build/final/slides"
    previews.mkdir(parents=True, exist_ok=True)
    register_fonts()
    with TemporaryDirectory(dir=previews) as tmp:
        pdf = Path(tmp) / (STEM + ".pdf")
        build_slide_pdf(SOURCE, pdf, "终期答辩")
        with pdfium.PdfDocument(pdf) as doc:
            for i, page in enumerate(doc, 1):
                page.render(scale=2).to_pil().convert("RGB").save(Path(tmp) / f"{i:02d}.png")
        script = Path(__file__).with_name("image_deck.mjs")
        subprocess.run(["node", "--check", str(script)], check=True)
        template = Path(os.environ.get("SOURCE_DECK", PPT / (STEM+".pptx")))
        subprocess.run(["node", str(script), str(SOURCE), tmp, str(pdf.with_suffix(".pptx")),
                        *([str(template)] if template.is_file() else [])], check=True)
        (previews.parent / "candidate.pptx").write_bytes(pdf.with_suffix(".pptx").read_bytes())
        inspect_pptx(pdf.with_suffix(".pptx"), deck["slides"])
        with pdfium.PdfDocument(pdf) as document:
            for i, page in enumerate(document, 1):
                page.render(scale=0.85).to_pil().save(previews / f"{i:02d}.png")
        (Path(tmp) / "逐页讲稿.md").write_text(manuscript(deck), encoding="utf-8")
        for name in [pdf.name, pdf.with_suffix(".pptx").name, "逐页讲稿.md"]:
            (Path(tmp) / name).replace(PPT / name)
    print(time_plan(deck))


if __name__ == "__main__":
    build()
