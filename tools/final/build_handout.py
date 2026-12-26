"""Compile the presenter's script from slides.json, plus a separate two-page Q&A."""
from datetime import datetime
from pathlib import Path
import json
import re
import sys
import tempfile
import shutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from midterm import build_design_report as layout
from final.build_defense import PPT, SOURCE, time_plan

DEST = PPT / "第11组-终期讲稿与答疑.pdf"
BUILD = ROOT / ".build/final/handout"
SECTIONS = [
    ("一列价格为什么会改变结论", 1, 3),
    ("现场接手一份研究", 4, 5),
    ("把数字放回原句和原表", 6, 8),
    ("验收、协作与原计划", 9, 11),
    ("收尾和现场提示", 12, 12),
]


def mark(t):
    return f"{t//60}:{t%60:02d}"


def chapter(title, index):
    return (r"\clearpage" * (index > 1) + r"\pdfbookmark[1]{" + layout.escape(title)
            + r"}{section" + str(index) + r"}\chaptertitle{" + layout.escape(title) + "}")


def section(heading, text, hint):
    out = [r"\subhead{" + layout.escape(heading) + "}"]
    out.extend(layout.escape(p) + r"\par" for p in text.split("\n\n"))
    if hint:
        out.append(r"{\color{muted}\fontsize{10.6}{14}\selectfont " + layout.escape(hint) + r"\par}")
    return "\n".join(out)


def build():
    deck = json.loads(SOURCE.read_text(encoding="utf-8"))
    slides = deck["slides"]
    clip = json.loads((PPT.parent / "video/chapters.json").read_text(encoding="utf-8"))
    recorded = datetime.strptime(clip["date"], "%Y-%m-%d %H:%M %z")
    if len(slides) != 12 or slides[4]["seconds"] != 90:
        raise ValueError("请核对总页数、演示步骤与上台提示。")
    prefix = layout.PREAMBLE.split("\n", 2)[2].replace("系统设计报告", "终期讲稿与答疑")
    preamble = prefix.replace("@VERSION@", deck["version"]).split(r"\pagenumbering{Roman}")[0]
    sections = [preamble, r"""\pagenumbering{arabic}
\fancyfoot[L]{\small\color{muted}程文博 \quad 课堂展示 7 分钟 \quad 问答 3 分钟}
\fancyfoot[R]{\small\color{muted}\thepage\ / 7}
\fontsize{13.4}{18.8}\selectfont"""]
    t = 0
    for page, (name, first, last) in enumerate(SECTIONS, 1):
        sections.append(chapter(name, page))
        if page == 1:
            sections.append(r"\capline{深色正文与 PPTX 演讲者备注一致。浅色小字供彩排。" + time_plan(deck) + "}")
        for n in range(first, last + 1):
            item = slides[n-1]
            start, t = t, t + item["seconds"]
            sections.append(r"\par\addvspace{6pt}{\color{zblue}\fontsize{11.4}{14}\selectfont "
                + f"第 {n:02d} 页" + r"\quad " + mark(start) + " – " + mark(t) + r"\quad "
                + str(item["seconds"]) + r" 秒\par}")
            sections.append(section(item["title"], item["speech"], item["cue"]))
        if page == 5:
            sections.extend([r"\vspace{8pt}{\color{hair}\hrule height .7pt}\vspace{5pt}",
                section("上台前，准备好三个浏览器标签页",
                        "将幻灯片停在第 1 页。Mac 上双击“启动光伏研究室.command”，等终端显示 PDF 导出可用。把浏览器停在工作台首页，另开成果包首页和已导出的简报。主讲人负责投屏，互评员到前两排就座。",
                        "先试一次导出，按 Ctrl+C 结束后重启。正式演示时从最新下载项打开新文件。"),
                section("现场操作的四个时间点",
                        "1:54 切到工作台。2:16 前看完旧稿讨论和 E5。2:34 前展示缺少月价时的提示，改回年价生成。3:02 前看完两稿对照，关闭试算。3:24 前打开刚下载的 PDF，回到第 6 页。",
                        "如果切屏慢，先让大家看到原表、沿用的三项和新 PDF。一分钱的变化可以留到第 7 页讲。"),
                section("如果遇到故障",
                        "说明卡在哪一步，保留现场页面。需要补演时，先说明这是同版本的预录操作，再从成果包首页跳到相应片段。没有音响就静音，自己讲。",
                        f"实录拍摄于 {recorded:%Y 年 %m 月 %d 日 %H:%M}，程序 {clip['stamp']}，全长 {clip['seconds']:.2f} 秒，中文合成旁白。"),
                section("老师追问时，先给答案，再指出能查到的地方",
                        "产品和智能体见本讲稿第 6 页。版本、缺陷、测试和协作见本讲稿第 7 页。", "")])
    questions = (PPT / "答辩问答.md").read_text(encoding="utf-8").strip().split("<!-- pagebreak -->")
    if len(questions) != 2:
        raise ValueError("答疑应为两页。")
    for page, text in enumerate(questions, 6):
        bits = text.strip().split("\n## ")
        sections.append(chapter(bits[0].strip().removeprefix("# "), page))
        sections.append(r"\fontsize{12}{16.1}\selectfont")
        for n, entry in enumerate(bits[1:], 1):
            q, a, source = entry.strip().split("\n\n")
            sections.append(section(f"{(page-6)*5+n:02d}　{q}", a, source.removeprefix("> ")))
        if len(bits) != 6:
            raise ValueError("每页应有五个问题。")
    sections.append(r"\end{document}")
    BUILD.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as tmpdir:
        tmp = Path(tmpdir)
        tex = tmp / "speech.tex"
        tex.write_text("\n".join(sections) + "\n", encoding="utf-8")
        for _ in range(2):
            log = layout.compile_tex(tex, PPT, tmp)
        pages = re.search(r"Output written on [\s\S]+? \((\d+) pages?", log)[1]
        pdf = tex.with_suffix(".pdf")
        if int(pages) != 7:
            shutil.copyfile(pdf, BUILD / "preview.pdf")
            raise SystemExit(f"讲稿预计 7 页，实际 {pages} 页，请检查分页。")
        shutil.copyfile(pdf, DEST)
        print(DEST.name, time_plan(deck), "逐页讲稿、上台提示、10 个问题。")


if __name__ == "__main__":
    build()
