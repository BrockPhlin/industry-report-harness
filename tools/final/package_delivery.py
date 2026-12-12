"""Package a committed snapshot, leaving the working files and previous exports alone."""
import argparse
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

ROOT = Path(__file__).resolve().parents[2]
INCLUDE = ["README.md", "code", "docs", "assets", "presentations", "team", "tools",
           "materials/references/*.md", "materials/references/output-report-targets.json",
           "materials/*.csv"]
NAME = "第11组_终期交付候选_v1.0"


class CheckLinks(HTMLParser):
    def __init__(self, folder):
        super().__init__()
        self.folder = folder

    def handle_starttag(self, tag, attrs):
        for name, relative in attrs:
            if name in {"href", "src", "poster"} and not relative.startswith(("http://127.0.0.1:", "data:text/vtt;")):
                if not (self.folder / relative).is_file():
                    raise FileNotFoundError(relative)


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
        subprocess.run([sys.executable, "-B", "-S", "tools/check_package.py"], cwd=snapshot, check=True)
        stamp = subprocess.check_output([sys.executable, "-B", "-S", "-c",
            "from tools.final.verify_delivery import source_stamp; print(source_stamp())"],
            cwd=snapshot, text=True).strip()
        run = json.loads((snapshot / "presentations/03-final/evidence/tests/observations.json").read_text(encoding="utf-8"))
        if stamp != run["code_sha256"]:
            raise ValueError("程序与验收记录不匹配，请核对代码版本和样稿。")
        index = snapshot / "index.html"
        # Local file pages cannot reliably load sibling WebVTT tracks in Chromium.
        page = (snapshot / "tools/final/navigation.html").read_text(encoding="utf-8")
        captions = (snapshot / "presentations/03-final/video/旁白.vtt").read_text(encoding="utf-8")
        index.write_text(page.replace("__SUBTITLES__", quote(captions)), encoding="utf-8")
        (snapshot / "VERSION.txt").write_text(
            f"材料提交 {revision}\n应用提交 {run['candidate_commit']}\n应用与样稿指纹 {stamp}\n", encoding="utf-8")
        CheckLinks(snapshot).feed(index.read_text(encoding="utf-8"))
        files = sorted(p for p in snapshot.rglob("*") if p.is_file())
        paths = [p.relative_to(snapshot).as_posix() for p in files]
        manifest = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {path}\n" for p,path in zip(files, paths))
        destination.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(destination, "x", compression=ZIP_DEFLATED, compresslevel=6) as output:
            for item, path in zip(files, paths):
                output.write(item, NAME + "/" + path)
            output.writestr(NAME + "/SHA256SUMS.txt", manifest)
        with ZipFile(destination) as z:
            error = z.testzip()
            if error:
                raise ValueError(error)
        print(destination.resolve(), revision, len(files) + 1, "files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", default=ROOT / ".build" / (NAME + ".zip"))
    package(parser.parse_args().destination)
