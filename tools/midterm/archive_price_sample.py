"""Export the reviewed classroom sample through the same endpoints as the browser."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_id")
    parser.add_argument("output", type=Path, help="new directory for the snapshot")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{32}", args.task_id):
        parser.error("expected a workspace task ID")
    if args.output.exists():
        parser.error("the output directory already exists")

    base = f"http://127.0.0.1:{args.port}/api"

    def get(path):
        with urlopen(base + path, timeout=20) as response:
            return response.read()

    preset = json.loads(get("/samples/module-prices/scope"))
    path = "/research/" + args.task_id
    task = json.loads(get(path))
    if not (task["status"] == "ready" and task["mode"] == "live" and task.get("approved")):
        parser.error("open the finished live report and confirm the reviewed export first")
    conditions = dict(task["spec"], question=task["question"])
    if any(conditions.get(key) != value for key, value in preset.items()):
        parser.error("the confirmed scope differs from the classroom price question")

    md = get(path + "/markdown")
    evidence = get(path + "/evidence.json")
    pdf = get(path + "/pdf")
    bundle = json.loads(evidence)
    if bundle["markdown_sha256"] != sha256(md).hexdigest() or not pdf.startswith(b"%PDF-"):
        parser.error("the exported files do not form a complete matching snapshot")
    # Keep the original conversation, charts and stage history. The citations and
    # operations already live in evidence.json, and the exported Markdown is canonical.
    fields = ("created", "model", "mode", "status", "focus", "answers", "spec", "charts", "events")
    session = {key: task[key] for key in fields}
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        stage = Path(tmp) / "archive"
        stage.mkdir()
        (stage / "session.json").write_text(json.dumps(session, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (stage / "report.md").write_bytes(md)
        (stage / "evidence.json").write_bytes(evidence)
        (stage / "report.pdf").write_bytes(pdf)
        stage.rename(args.output)


if __name__ == "__main__":
    main()
