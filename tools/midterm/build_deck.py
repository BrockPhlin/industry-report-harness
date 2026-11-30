"""Build the midterm display PDF, flatten it into a PPTX, and write speaker materials."""
from io import BytesIO
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pypdfium2 as pdfium
from pptx import Presentation
from pptx.util import Emu

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from build_pdfs import ROOT, build_slide_pdf, register_fonts
from slide_diagrams import svg_diagram

STAGE = ROOT / "presentations/02-midterm"
PPT = STAGE / "ppt"


def material_links(slide, directory):
    links = []
    for source in slide["sources"]:
        if source.startswith("https://"):
            label = ("PR #" + source.rsplit("/", 1)[1] if "/pull/" in source
                     else source.rsplit("/", 1)[1].split("#", 1)[0])
            links.append(f"[{label}]({source})")
        else:
            filename = ROOT / source
            if not filename.is_file():
                raise FileNotFoundError(filename)
            link = Path(os.path.relpath(filename, directory)).as_posix()
            links.append(f"[{filename.name}]({link})")
    return " · ".join(links)


def time_plan(deck):
    total = sum(slide["seconds"] for slide in deck["slides"])
    minutes, seconds = divmod(total, 60)
    return f"{len(deck['slides'])} 页共 {minutes} 分 {seconds} 秒，含第 5 页现场演示 90 秒。另留 {420-total} 秒用于切屏和停顿。"


def render_script(deck, target, introduction):
    text = [f"# {introduction}", "", "**展示人：程文博**。" + time_plan(deck)]
    text += ["", "每页先给台上讲法，标注的用时包含这一段和现场操作。“展开讲”接着说明设计取舍，可在排练或答问时使用。"]
    if target.parent.name == "briefing":
        text += ["", "彩排时打开本机工作台首页，准备一个可写入的下载目录。第 5 页在工作台提出价格问题，核对研究条件；再打开同条件的归档成稿，点价格引用、读原表并下载 PDF。回到第 6 页先讲两条写作路径，再用第 7、8 页讲工具回传和 Pi 扩展。"]
    elapsed = 0
    for idx, slide in enumerate(deck["slides"], 1):
        start, elapsed = elapsed, elapsed + slide["seconds"]
        interval = f"{start//60}:{start%60:02d}–{elapsed//60}:{elapsed%60:02d}"
        text += ["", f"## {idx}　{slide['title']}", "", f"{interval}　｜　{slide['seconds']} 秒", "", "**台上讲**", "", slide["speech"], "", "**展开讲**", "", slide["explanation"]]
        if slide["cue"]:
            text += ["", f"**操作提示**　{slide['cue']}"]
        if slide["sources"]:
            text += ["", "**核对材料**　" + material_links(slide, target.parent)]
    target.write_text("\n".join(text) + "\n", encoding="utf-8")


def render_outline(deck):
    lines = ["# 第 11 组中期展示框架", "", "程文博主讲，使用开题的浙大蓝白版式。" + time_plan(deck), "",
             "| 页 | 内容 | 用时 | 展示重点 |", "| ---: | --- | ---: | --- |"]
    for i, slide in enumerate(deck["slides"], 1):
        purpose = slide["summary"]
        lines.append(f"| {i} | {slide['title']} | {slide['seconds']} 秒 | {purpose} |")
    lines.extend(["", "第 2 页说明收窄到光伏后想做的系统，第 3、4 页讲行业调研与资料复用。第 5 页现场确认范围并核对出处，第 6 页讲两条写作路径，第 7、8 页用装机查询说明 DeepSeek Harness 与 Pi 的不同借鉴，第 9 页对照验证，第 10 页用 Codex、GPT Researcher 和 STORM 说明工作台的定位，第 11 页说明协作，第 12 页提出旧稿优先和正文插图两项需求。",
        "", "[DeepSeek Harness 工具往返图](media/deepseek-harness-mcp.svg) · [Pi CLI 事件图](media/pi-cli-events.svg) · [智能体架构原图](../../../docs/figures/pv-agent-harness.svg)", "", "[逐页讲稿](讲稿.md) · [组内彩排稿](../briefing/中期汇报完整讲稿.md) · [设计报告](../report/report.md) · [运行材料](../evidence/README.md)"])
    (PPT / "中期PPT框架.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_display_pptx(pdf, slides):
    deck = Presentation()
    deck.slide_width, deck.slide_height = Emu(12192000), Emu(6858000)
    with pdfium.PdfDocument(pdf) as document:
        if len(document) != len(slides):
            raise ValueError("PDF 页数与逐页讲稿不一致")
        for page, spec in zip(document, slides):
            picture = page.render(scale=2560 / page.get_width()).to_pil().convert("RGB")
            if picture.size != (2560, 1440):
                raise ValueError("中期展示 PDF 应为 16:9 横版")
            png = BytesIO()
            picture.save(png, format="PNG")
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            image = slide.shapes.add_picture(png, 0, 0, deck.slide_width, deck.slide_height)
            image.name = spec["title"]
            slide.notes_slide.notes_text_frame.text = spec["notes"]
    with TemporaryDirectory(dir=pdf.parent) as tmp:
        candidate = Path(tmp) / "display.pptx"
        deck.save(candidate)
        candidate.replace(pdf.with_suffix(".pptx"))


def build():
    source = PPT / "slides.json"
    deck = json.loads(source.read_text(encoding="utf-8"))
    slides = deck["slides"]
    if len(slides) != deck["formal_slides"] or not 0 < sum(s["seconds"] for s in slides) <= 420:
        raise ValueError("请核对正式页数及各页用时；演示与讲述总共不超过 7 分钟。")
    if slides[4]["id"] != "demo" or slides[4]["seconds"] != 90:
        raise ValueError("第 5 页的现场演示应为 90 秒。")
    if any(s[key] not in s["notes"] for s in slides for key in ("speech", "explanation")):
        raise ValueError("幻灯片备注与现场讲稿应一致。")
    for slide in slides:
        for item in slide["items"]:
            if item["type"] == "diagram":
                svg_diagram(item, PPT / "media" / (item["name"] + ".svg"))
    register_fonts()
    pdf = PPT / f"第11组_中期展示_{deck['version']}.pdf"
    build_slide_pdf(source, pdf, "中期展示")
    build_display_pptx(pdf, slides)
    render_script(deck, PPT / "讲稿.md", "第 11 组中期展示逐页讲稿")
    render_script(deck, STAGE / "briefing/中期汇报完整讲稿.md", "第 11 组中期汇报完整讲稿")
    render_outline(deck)


if __name__ == "__main__":
    build()
