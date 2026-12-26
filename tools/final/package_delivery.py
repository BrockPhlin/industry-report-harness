"""Package a committed snapshot, leaving the working files and previous exports alone."""
import argparse
from datetime import datetime
from hashlib import sha256
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile

if __package__:
    from .evidence_index import page as evidence_page
else:
    from evidence_index import page as evidence_page

ROOT = Path(__file__).resolve().parents[2]
INCLUDE = ["README.md", "启动光伏研究室.command", "code", "docs", "assets", "presentations", "team", "tools",
           "materials/references/*.md", "materials/references/output-report-targets.json",
           "materials/*.csv"]


class CheckLinks(HTMLParser):
    def __init__(self, folder):
        super().__init__()
        self.folder = folder

    def handle_starttag(self, tag, attrs):
        for name, relative in attrs:
            if name in {"href", "src", "poster"} and not relative.startswith(("http://127.0.0.1:", "https://", "data:text/vtt;")):
                if relative != "SHA256SUMS.txt" and not (self.folder / relative).is_file():
                    raise FileNotFoundError(relative)


def navigation(snapshot):
    stage = snapshot / "presentations/03-final"
    templates = snapshot / "tools/final"
    # Local file pages cannot reliably load sibling WebVTT tracks in Chromium.
    page = (templates / "navigation.html").read_text(encoding="utf-8")
    captions = (stage / "video/旁白.vtt").read_text(encoding="utf-8")
    chapters = json.loads((stage / "video/chapters.json").read_text(encoding="utf-8"))
    deck = json.loads((stage / "ppt/slides.json").read_text(encoding="utf-8"))
    if chapters["stamp"] != deck["software_commit"]:
        raise ValueError("演示视频与答辩所用应用版本不一致。")
    date = datetime.strptime(chapters["date"], "%Y-%m-%d %H:%M %z")
    minutes, seconds = divmod(round(chapters["seconds"]), 60)
    summary = f"实录 {minutes:02d}:{seconds:02d}　·　{date.month} 月 {date.day} 日 {date:%H:%M}　·　{chapters['stamp']}"
    page = page.replace("__RECORDING__", summary).replace("__VERSION__", deck["version"])
    page = page.replace("__DELIVERY_DATE__", deck["date"].replace("-", "."))
    stamps = []
    for i, label in [(2, "查原表"), (3, "改问月价"), (7, "试算一分"), (8, "确认导出")]:
        start = chapters["markers"][i]["start"]
        m, s = divmod(int(start), 60)
        stamps.append(f'<button data-start="{start:.2f}"><span>{m:02d}:{s:02d}</span>{label}</button>')
    html = page.replace("__SUBTITLES__", quote(captions)).replace("__CHAPTERS__", "".join(stamps))
    (snapshot / "index.html").write_text(html, encoding="utf-8")
    # Keep this small enough to move to a phone or second screen by itself.
    slides = deck["slides"]
    questions = []
    for part in (stage / "ppt/答辩问答.md").read_text(encoding="utf-8").split("<!-- pagebreak -->"):
        for entry in part.strip().split("\n## ")[1:]:
            q, a, hint = entry.strip().split("\n\n")
            questions.append([q, a, hint.removeprefix("> ")])
    contents = {"slides": [{k: s[k] for k in ["title", "cue", "speech", "seconds"]} for s in slides],
                "questions": questions}
    model = json.dumps(contents, ensure_ascii=False).replace("<", r"\u003c")
    timer = (templates / "presenter.html").read_text(encoding="utf-8").replace("__REHEARSAL__", model)
    (snapshot / "演讲提词.html").write_text(timer, encoding="utf-8")
    evidence = evidence_page(snapshot)
    (snapshot / "验收证据.html").write_text(evidence, encoding="utf-8")
    CheckLinks(snapshot).feed(evidence)
    CheckLinks(snapshot).feed(html)


def package(destination):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    data = subprocess.check_output(["git", "archive", "--format=zip", revision, "--", *INCLUDE], cwd=ROOT)
    with TemporaryDirectory() as tmp:
        snapshot = Path(tmp)
        with ZipFile(io.BytesIO(data)) as source:
            for entry in source.namelist():
                p = Path(entry)
                if set(p.parts) & {".env", "runtime", ".venv", "private", "course-slides", "__pycache__"} or p.suffix in {
                    ".sqlite", ".sqlite3", ".pem", ".key", ".log", ".pyc"}:
                    raise ValueError(f"请检查打包范围 {entry}")
            source.extractall(snapshot)
        metadata = json.loads((snapshot / "presentations/03-final/ppt/slides.json").read_text(encoding="utf-8"))
        release_name = "第11组_终期成果_" + metadata["version"]
        if destination is None:
            destination = ROOT / ".build" / (release_name + ".zip")
        (snapshot / "启动光伏研究室.command").chmod(0o755)
        subprocess.run([sys.executable, "-B", "-S", "tools/check_package.py"], cwd=snapshot, check=True)
        stamp = subprocess.check_output([sys.executable, "-B", "-S", "-c",
            "from tools.final.verify_delivery import source_stamp; print(source_stamp())"],
            cwd=snapshot, text=True).strip()
        run = json.loads((snapshot / "presentations/03-final/evidence/tests/observations.json").read_text(encoding="utf-8"))
        if stamp != run["code_sha256"]:
            raise ValueError("程序与验收记录不匹配，请核对代码版本和样稿。")
        (snapshot / "VERSION.txt").write_text(
            f"材料提交 {revision}\n应用提交 {run['candidate_commit']}\n应用与样稿指纹 {stamp}\n", encoding="utf-8")
        navigation(snapshot)
        files = sorted(p for p in snapshot.rglob("*") if p.is_file())
        if any(p.suffix in {".key", ".pem", ".log", ".pyc"} or p.name == ".env" for p in files):
            raise ValueError("打包目录含运行时配置或临时文件。")
        paths = [p.relative_to(snapshot).as_posix() for p in files]
        manifest = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {path}\n" for p,path in zip(files, paths))
        destination.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(destination, "x", compression=ZIP_DEFLATED, compresslevel=6) as output:
            for item, path in zip(files, paths):
                output.write(item, release_name + "/" + path)
            output.writestr(release_name + "/SHA256SUMS.txt", manifest)
        with ZipFile(destination) as z:
            assert z.getinfo(release_name + "/启动光伏研究室.command").external_attr >> 16 & 0o111
            error = z.testzip()
            if error:
                raise ValueError(error)
        print(destination.resolve(), revision, len(files) + 1, "files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?")
    package(parser.parse_args().destination)
