"""Build one or all final reports from Markdown with the midterm XeLaTeX style.

Run python3 tools/final/build_reports.py [材料名称] from the project root.
The course page and word limits apply only to the numbered body pages.
"""
import argparse
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from midterm import build_design_report as layout

REPORTS = ROOT / "presentations/03-final/report"
BUILD = ROOT / ".build/final/reports"
LIMITS = {
    "软件需求规格书": (12, 8000),
    "系统测试报告": (12, 8000),
    "终期设计变更说明": (15, 10000),
    "过程总结报告": (10, 7000),
    "会议纪要汇编": (9, 6000),
}


def render_page(page, index, *, compact=False):
    parts = [r"\clearpage"]
    if index == 1:
        parts.append(r"\pagenumbering{arabic}")
    parts.append(r"\hypertarget{reportpart" + str(index) + r"}{}")
    for kind, content in layout.blocks(page):
        if kind == "text" and content.startswith("会议日期　__________"):
            field = (r"\TextField[name=meetingDate" + str(index)
                     + r",width=29mm,height=5mm,borderwidth=0.5,bordercolor={0.65 0.74 0.84},"
                     + r"backgroundcolor={0.965 0.981 1},charsize=11pt,maxlen=10]{}")
            parts.append("会议日期　" + field + r"\hfill 记录人　程文博\par")
        elif kind == "head":
            parts.append(r"\pdfbookmark[1]{" + layout.escape(content) + r"}{outline" + str(index) + "}")
            parts.append(r"\chaptertitle{" + layout.escape(content) + "}")
        elif kind == "subhead":
            parts.append(r"\subhead{" + layout.escape(content) + "}")
        elif kind == "table":
            table = layout.table_latex(content)
            if not compact:
                table = table.replace(r"\fontsize{10.5}{13.5}", r"\fontsize{11.3}{15.5}")
            parts.append(table)
        elif kind == "image":
            caption, relative_path, width = content
            if not (REPORTS / relative_path).is_file():
                raise FileNotFoundError(relative_path)
            parts.append(r"{\centering\includegraphics[width=" + str(int(width) / 100)
                         + r"\linewidth]{\detokenize{" + relative_path + r"}}\par}\capline{"
                         + layout.escape(caption) + "}")
        else:
            parts.append(layout.inline(content) + r"\par")
    return "\n".join(parts)


def build(name):
    stem = "设计变更与验收对照" if name == "终期设计变更说明" else name
    source = (REPORTS / (stem + ".md")).read_text(encoding="utf-8")
    pages = [page.strip() for page in source.split("<!-- pagebreak -->")]
    cover, *body, appendix = pages
    version = re.search(r"\*\*版本\*\*：([vV]\d+(?:\.\d+)+)", cover)
    if not version or not body or not appendix.startswith("# "):
        raise ValueError(f"{name} 缺版本、正文或附录标题")
    headings = [page.splitlines()[0].removeprefix("# ") for page in pages[1:]]
    title = name.replace("_", " · ")
    filename = f"第11组_{name}_{version[1]}"
    preamble = layout.PREAMBLE.split("\n", 2)[2].replace("系统设计报告", title).replace("@VERSION@", version[1])
    with tempfile.TemporaryDirectory(dir=BUILD) as directory:
        tmp = Path(directory)
        count, editor = layout.editor_count(layout.plain_text(body), tmp)
        max_pages, max_words = LIMITS[name]
        if len(body) > max_pages or count > max_words:
            raise ValueError(f"{name} 篇幅超出课程要求：{len(body)} 页，{count} 字")
        manuscript = [preamble, layout.cover(cover, headings)]
        if name == "会议纪要汇编":
            manuscript.append(r"\begin{Form}")
        manuscript.extend(render_page(page, i, compact=name == "系统测试报告")
                          for i, page in enumerate(pages[1:], 1))
        if name == "会议纪要汇编":
            manuscript.append(r"\end{Form}")
        manuscript.extend([
            r"\fancyfoot[R]{\small\color{muted}参考资料}",
            r"\subhead{篇幅统计}",
            f"正文第 1 至 {len(body)} 页。LibreOffice Writer {layout.escape(editor)} 统计为 {count} 字。"
            "含正文标题、表格、图注与 AI 使用说明。封面目录、参考资料和图内文字另计。",
            r"\end{document}",
        ])
        tex = tmp / (filename + ".tex")
        tex.write_text("\n".join(manuscript) + "\n", encoding="utf-8")
        for _ in range(2):
            log = layout.compile_tex(tex, REPORTS, tmp)
        measured = re.search(r"Output written on [\s\S]+? \((\d+) pages?", log)
        pdf = tex.with_suffix(".pdf")
        if not measured or int(measured[1]) != len(pages):
            shutil.copyfile(pdf, BUILD / (name + "-preview.pdf"))
            raise ValueError(f"{name} 排版分页与源稿不符，请检查 {BUILD} 中的预览")
        shutil.copyfile(pdf, REPORTS / pdf.name)
        print(f"{pdf.name}，正文 {len(body)} 页，{count} 字，含首尾页共 {len(pages)} 页。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", choices=LIMITS)
    arguments = parser.parse_args()
    BUILD.mkdir(exist_ok=True, parents=True)
    for report in ([arguments.report] if arguments.report else LIMITS):
        build(report)
