"""Turn the checked acceptance table and slide sources into a static local reading guide."""
from html import escape
from pathlib import Path
import json
import re
from urllib.parse import urlsplit

CASES = {
    "TC01": ("改问月价后，旧任务还会启动吗？", [3]),
    "TC02": ("三种价格和三个年份，九个数能否逐项核对？", [2, 8]),
    "TC03": ("第二章中断，恢复时会不会重写第一章？", [4, 9]),
    "TC04": ("删掉一个来源、写错一句话，程序分别怎样处理？", [8, 9, 10]),
    "TC05": ("怎样确认下载的正文和证据属于同一版？", [5]),
    "TC06": ("怎样找到旧稿中每瓦七毛的出处？", [6]),
    "TC07": ("抽出一列做简报，旧稿、对照和试算会不会相互影响？", [5, 6, 7]),
    "TC08": ("同一省份两期的差值和排名怎样复算？", [9]),
    "TC09": ("面对无效请求，能否保护已保存的研究？", [5, 9]),
    "TC10": ("本机查询同一条记录，要等多久？", [6, 9]),
    "TC11": ("同一原表有了修订，旧稿还能查到当时的数吗？", [6, 7, 12]),
}


def page(root):
    base = root / "presentations/03-final"
    tests = base / "evidence/tests"
    table = (tests / "README.md").read_text(encoding="utf-8")
    runs = json.loads((tests / "observations.json").read_text(encoding="utf-8"))
    deck = json.loads((base / "ppt/slides.json").read_text(encoding="utf-8"))

    def link(ref, title=None):
        if ref.startswith("https://"):
            title = title or urlsplit(ref).netloc
        else:
            file = (root / ref).resolve()
            ref = file.relative_to(root.resolve()).as_posix()
            if not file.is_file():
                raise FileNotFoundError(ref)
            title = title or file.name
        return '<a target="_blank" rel="noopener" href="' + escape(ref) + '">' + escape(title) + '</a>'

    def inline(text):
        out, last = [], 0
        for m in re.finditer(r"\[([^]]+)\]\(([^)]+)\)|`([^`]+)`", text):
            out.append(escape(text[last:m.start()]))
            if m.group(3):
                out.append("<code>" + escape(m.group(3)) + "</code>")
            else:
                relative = m[2] if m[2].startswith("https://") else str((tests / m[2]).resolve().relative_to(root.resolve()))
                out.append(link(relative, m[1]))
            last = m.end()
        return "".join(out) + escape(text[last:])

    entries = []
    ids = []
    for line in table.splitlines():
        if not line.startswith("| TC"):
            continue
        name, steps, expected, actual, evidence = [c.strip() for c in line.strip("|").split("|")]
        number = name.split()[0]
        title, pages = CASES[number]
        ids.append(number)
        refs = "、".join(str(i) for i in pages)
        parts = [f'<details class="case" id="{number}"><summary><span>{escape(name)}</span> {title}</summary>',
                 f'<section><small>答辩第 {refs} 页</small><dl>']
        for label, value in [("输入与操作", steps), ("预期与依据", expected), ("复测结果", actual), ("执行与出处", evidence)]:
            parts.append(f"<dt>{label}</dt><dd>{inline(value)}</dd>")
        parts += ['</dl><details class="raw"><summary>查看这一组的原始记录</summary><pre>',
                  escape(json.dumps(runs["checks"][number], ensure_ascii=False, indent=2)),
                  '</pre></details></section></details>']
        entries.append("".join(parts))
    assert ids == list(CASES) == list(runs["checks"])
    pointers = []
    for i, slide in enumerate(deck["slides"], 1):
        sources = []
        for ref in slide["sources"]:
            title = None
            if "/pull/" in ref:
                title = "PR #" + ref.split("/")[-1]
            elif ref.endswith("README.md"):
                title = "中期证据说明" if "02-midterm" in ref else "交付说明"
            elif ref.startswith("https://"):
                title = {"blog.google": "Gemini 研究计划", "support.google.com": "NotebookLM 来源",
                         "iea-pvps.org": "IEA PVPS 原报表", "github.com": "DeepSeek Chat Demo"}.get(urlsplit(ref).netloc)
            sources.append(link(ref, title))
        pointers.append(f'<div><strong>{i:02d}　{escape(slide["title"])}</strong><p>{"　".join(sources)}</p></div>')
    template = (root / "tools/final/evidence.html").read_text(encoding="utf-8")
    template = template.replace("__VERSION__", deck["version"])
    return template.replace("__CASE_ROWS__", "\n".join(entries)).replace("__PAGE_REFS__", "\n".join(pointers))
