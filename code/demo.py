"""Run the standard workbench on a fresh temporary database without reading a model key."""
import argparse
from pathlib import Path
from shutil import which
from subprocess import check_output, SubprocessError
import tempfile
import webbrowser

from report_app.server import make_server, SAMPLE_DIR
from report_app.service import Service
from report_app.store import Store


def main():
    parser = argparse.ArgumentParser(description="第 11 组光伏研究室 • 独立离线演示")
    parser.add_argument("--port", default=0, type=int)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口应在 0 至 65535 之间。")
    for filename in ("report.md", "evidence.json", "session.json", "report.pdf"):
        if not (SAMPLE_DIR / "module-prices" / filename).is_file():
            raise SystemExit("未找到完整样稿。请先完整解压终期成果包，再从根目录启动演示。")
    try:
        if not which("typst"):
            raise FileNotFoundError
        print("PDF 导出可用 ·", check_output(["typst", "--version"], timeout=5, text=True).strip())
    except (SubprocessError, OSError):
        print("未检测到能运行的 Typst。可以看样稿、对照和试算。导出新 PDF 前请先安装 Typst。")
    with tempfile.TemporaryDirectory(prefix="pv-rehearsal-") as temp:
        service = Service(Store(Path(temp) / "classroom.sqlite3"), {})
        with make_server(service, port=args.port) as server:
            origin = f"http://127.0.0.1:{server.server_port}/"
            print("离线工作台", origin, flush=True)
            print("按 Ctrl+C 结束本次演示。临时研究记录会清除，请先下载需要的文件。")
            print("打开价格研究样稿 → 查 E5 → 制作离线价格简报 → 与原稿对照 → 核对并导出 PDF。")
            try:
                if not args.no_browser:
                    webbrowser.open(origin)
                server.serve_forever()
            except KeyboardInterrupt:
                print("\n演示已结束。")


if __name__ == "__main__":
    main()
