"""Offline release checks. Run with the project virtualenv, Node/Playwright and Typst."""
import argparse
from csv import DictReader
import hashlib
import importlib.metadata
from itertools import combinations
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import statistics
import subprocess
import sys
from datetime import datetime
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / "code"
BASELINE = "3da6114b2d023bfa17d0590356ffa144e4a7322c"


def command(*args, cwd=ROOT):
    return subprocess.run(args, cwd=cwd, check=True, text=True, capture_output=True, timeout=180).stdout.strip()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, result):
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def scope_probe():
    """Feed identical user turns to both implementations, adapting only the model's reply schema."""
    from report_app import long_report
    from report_app.errors import AppError
    from report_app.research import Research
    from report_app.service import Service
    from report_app.store import Store

    annual = "2024年中国标准晶硅组件年度典型价"
    monthly = "2024年中国标准晶硅组件月度现货价"
    def reply(config, prompt, data, *, structured=True, **kwargs):
        scope = monthly if "月度" in data["本轮"] else annual
        if structured:
            return dict(reply=scope, scope=scope, scope_changed=True, outline=[scope], open_questions=[])
        return scope

    with TemporaryDirectory() as folder:
        config = dict(MODEL_ENDPOINT="http://127.0.0.1:1", MODEL_NAME="fixture", MODEL_API_KEY="dummy")
        app = Research(Service(Store(Path(folder) / "app.db"), config))
        try:
            with patch.object(long_report, "answer", reply), patch.object(app, "launch") as launch:
                task = app.start(dict(workflow="discuss", question=annual, scope=annual,
                                      target=800, source_groups=["module_prices"]))
                key = task["id"]
                revised = app.plan_turn(key, dict(question="改成" + monthly))["spec"]
                status = "admitted"
                try:
                    app.begin(key)
                except AppError as exc:
                    status = exc.code
                if launch.call_args and "lease" in launch.call_args.kwargs:
                    launch.call_args.kwargs["lease"].close()
                return dict(first=annual, change_to=monthly, saved_scope=revised["scope"], confirmation=status,
                            launch_count=launch.call_count)
        finally:
            app.pool.shutdown()


def regression(out):
    """Run a separate process per discovery root, as in the repository workflow."""
    results = {}
    for suite in ("tests", "tests_midterm"):
        proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", suite, "-v"],
                              cwd=CODE, text=True, capture_output=True, timeout=240)
        # HTTP request logs from test servers can split a verbose unittest line.
        clean = re.sub(r'127\.0\.0\.1 - - \[.*?\] ".*?" \d+ -\n', '', proc.stderr)
        names = re.findall(r"^test_\S+ \(([^)]+)\) \.\.\. ok$", clean, re.M)
        total = re.search(r"Ran (\d+) tests in ([\d.]+)s", clean)
        if proc.returncode or not total or len(names) != int(total[1]):
            print(proc.stderr, file=sys.stderr)
            raise RuntimeError("Incomplete suite " + suite)
        results[suite] = dict(tests=int(total[1]), elapsed_seconds=float(total[2]), passed=names)
    write(out / "suites.json", results)
    return {key: row["tests"] for key, row in results.items()}


def run_browser():
    proc = subprocess.run(["node", "code/web/tests/knowledge-versions.cjs"], cwd=ROOT,
                          capture_output=True, text=True, timeout=120)
    if proc.returncode:
        print(proc.stderr, file=sys.stderr)
        raise RuntimeError("Browser version test failed")
    receipt = json.loads(proc.stdout.splitlines()[-1])
    assert receipt["distinctVersions"] and receipt["explicitSwitchPersisted"]
    assert receipt["archiveHashesUnchanged"] == ["markdown", "evidence.json", "pdf"]
    return receipt


def verify_briefs(fetch, table, report, trace, pdf):
    """Verify all 12 possible selections against the frozen, independently checked table."""
    cases = []
    years = [2023, 2024, 2025]
    invalid = [
        dict(years=[2024]), dict(years=[2024, 2024]), dict(years=[2024, 2026]),
        dict(column="average"), dict(confirm=False)
    ]
    for change in invalid:
        data = dict(years=[2024, 2025], column="typical", confirm=True)
        fetch("price-briefs", {**data, **change}, expected=400)
    assert not fetch("research")
    unavailable = {}
    for frequency in ("monthly", "weighted"):
        data = dict(years=years, column="typical", frequency=frequency, confirm=True)
        reply = fetch("price-briefs/scope", data)
        assert not reply["allowed"]
        rejected = fetch("price-briefs", data, expected=409)
        assert rejected["error"]["code"] == "unsupported_price_scope" and not fetch("research")
        unavailable[frequency] = dict(reply=reply, write_status=409)
    for length in (2, 3):
        for subset in combinations(years, length):
            for column_index, column in enumerate(("min", "typical", "max")):
                request = dict(years=list(subset), column=column, confirm=True)
                task = fetch("price-briefs", request, 201)
                assert task["status"] == "ready" and not task["approved"]
                route = "research/" + task["id"] + "/"
                diff = fetch(route + "revision.json")
                retained = [item for item in diff["items"] if item["status"] == "retained"]
                assert len(retained) == length and diff["counts"]["removed"] == 9 - length
                assert len(diff["items"]) == 9
                actual = {item["year"]:item["after"][0]["value"] for item in retained}
                assert actual == {year:table[year - 2023][column_index] for year in subset}
                dependencies = {item["year"]: item["uses"]["changes"] for item in retained}
                for year, changes in dependencies.items():
                    assert [(c["start"], c["end"]) for c in changes] == [
                        (a,b) for a,b in zip(subset, subset[1:]) if year in (a,b)]
                    assert all(int(round(float(c["delta"]) * 100)) ==
                               int(actual[c["end"]].replace(".", "")) - int(actual[c["start"]].replace(".", ""))
                               for c in changes)
                cases.append(dict(years=subset, column=column, values=actual, counts=diff["counts"],
                                  dependencies=dependencies))
                if column == "typical" and length == 3:
                    fetch(route + "pdf", expected=409)
                    approved = fetch(route + "approve", dict(confirm=True))
                    assert approved["approved"]
                    current = fetch(route + "revision.json")
                    item = next(row for row in current["items"] if row["year"] == 2024 and row["status"]=="retained")
                    old, new = item["before"][0], item["after"][0]
                    assert old["refs"] == ["E5"] and new["refs"] == ["E2"]
                    assert old["version_id"] == new["version_id"] and old["value"] == new["value"] == "0.70"
                    assert fetch(route + "pdf", binary=True).startswith(b"%PDF-")
                    assert current["current"]["markdown_sha256"] == digest(fetch(route + "markdown", binary=True))
                    aliases = dict(before=old["refs"], after=new["refs"], version=old["version_id"],
                                   locator=old["locator"], precondition_status=409, approved_pdf=True)
    sample = "samples/module-prices/"
    assert report == fetch(sample + "markdown", binary=True)
    assert pdf == fetch(sample + "pdf", binary=True)
    assert trace == fetch(sample + "evidence.json")
    return dict(matrix=cases, price_2024=aliases, scope_blocks=unavailable, archive_unchanged=True, invalid_400=invalid)


def source_stamp():
    """Hash the distributed code and sample files, excluding user state and local options."""
    paths = ["code/run.py", "code/demo.py", "启动光伏研究室.command", "presentations/02-midterm/ppt/media/pvps-2024-table6.png", "code/pv_brief.py", "code/requirements-midterm.txt",
             "tools/evaluate_research_review.py", "tools/final/verify_delivery.py"]
    for name in ("code/report_app", "code/templates", "code/web", "code/examples", "code/data",
                 "code/tests", "code/tests_midterm", "presentations/02-midterm/evidence/module-prices"):
        paths.extend(path.relative_to(ROOT).as_posix() for path in (ROOT / name).rglob("*")
                     if path.is_file() and "__pycache__" not in path.parts and not path.name.startswith("."))
    return digest("".join(f"{digest((ROOT / path).read_bytes())}  {path}\n" for path in sorted(paths)).encode())


def verify_api(folder, results):
    from report_app.server import make_server
    from report_app.service import Service
    from report_app.store import Store

    marker = uuid4().hex
    config = dict(MODEL_ENDPOINT="http://127.0.0.1:1", MODEL_NAME="fixture", MODEL_API_KEY=marker)
    with make_server(Service(Store(Path(folder) / "test.db"), config), port=0) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        def fetch(route, data=None, expected=200, origin=None, binary=False):
            payload = None if data is None else json.dumps(data).encode()
            headers = {"Content-Type": "application/json"}
            if origin:
                headers["Origin"] = origin
            request = Request(f"http://127.0.0.1:{server.server_port}/api/" + route, payload, headers)
            try:
                response = urlopen(request, timeout=15)
            except HTTPError as error:
                response = error
            with response:
                assert response.status == expected, (route, response.status, expected)
                body = response.read()
                assert marker.encode() not in body
            return body if binary else json.loads(body)
        try:
            assert fetch("research/settings")["model"] == "fixture"
            prices = fetch("research/observations?" + urlencode(dict(region="China", start=2023, end=2025,
                                                                     publisher="IEA PVPS")))
            compact = {(row["year"], row["metric"]): row["value"] for row in prices}
            labels = ["标准晶硅组件年度" + name + "价" for name in ("最低", "典型", "最高")]
            table = [[compact[year, col] for col in labels] for year in (2023, 2024, 2025)]
            assert table == [["0.90", "1.00", "1.80"], ["0.62", "0.70", "0.98"], ["0.60", "0.69", "0.90"]]
            assert len(prices) == 9 and all(row["unit"] == "元/W" for row in prices)
            results["TC02"] = dict(years=[2023, 2024, 2025], columns=labels, unit="元/W", values=table)
            sample = "samples/module-prices/"
            trace = fetch(sample + "evidence.json")
            report = fetch(sample + "markdown", binary=True)
            pdf = fetch(sample + "pdf", binary=True)
            assert trace["markdown_sha256"] == digest(report) and pdf.startswith(b"%PDF-")
            assert trace["approved"] and b"[E5]" in report
            results["TC05"] = dict(markdown_sha256=digest(report), pdf_sha256=digest(pdf), bytes=len(pdf))
            route = "knowledge?" + urlencode(dict(q="2024 年组件典型价", report_id="sample-price"))
            item = fetch(route)["items"][0]
            assert item["year"] == 2024 and item["metric"] == labels[1] and item["value"] == "0.70"
            assert item["reports"][0]["ref"] == "E5" and "表6" in item["locator"]
            with (CODE / "data/studies/china-module-prices.csv").open(encoding="utf-8") as data:
                original = next(row for row in DictReader(data) if row["year"] == "2024")
            assert original["pdf_sha256"] == item["digest"] and original["typical"] == item["value"]
            assert "第13页" in item["locator"] and item["unit"] == "元/W"
            results["TC06"] = {k:item[k] for k in ("value","unit","metric","locator","version_id","reports")}
            timings = []
            for _ in range(20):
                start = perf_counter()
                current = fetch(route)["items"][0]
                timings.append(round((perf_counter() - start) * 1000, 3))
                assert current["version_id"] == item["version_id"]
            results["TC10"] = dict(query=route, ms=timings, median_ms=statistics.median(timings),
                                   p95_ms=sorted(timings)[18], threshold_ms=1000)
            assert results["TC10"]["p95_ms"] <= 1000
            invalid = {}
            for size in (799, 10001):
                bad = fetch("research", dict(workflow="discuss", question="核对组件年度价格", target=size), 400)
                invalid[size] = bad["error"]["message"]
                assert "800" in invalid[size]
            refused = fetch("research", {"question":"x"}, 403, origin="https://other.invalid")
            assert refused["error"]["code"] == "origin_mismatch" and not fetch("research")
            results["TC09"] = dict(rejected_400=invalid, cross_origin_403=refused["error"], research_count=0,
                                   placeholder_in_responses=False)
            results["TC07"] = verify_briefs(fetch, table, report, trace, pdf)
            query = dict(period="half_year", metric="central_new", regions=["江西", "湖北", "浙江"])
            comparison = fetch("comparisons", query)["comparison"]
            data = next(row for row in comparison["rows"] if row["region"] == "江西")
            assert [data[key] for key in ("before","after","delta","before_rank","rank")] == ["17.6","-41.9","-59.5",3,3]
            results["TC08"] = dict(query=query, result=data)
        finally:
            server.shutdown()
            worker.join()
    # The browser starts with its own empty database and no model configuration.
    with make_server(Service(Store(Path(folder) / "browser.db"), {}), port=0) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            proc = subprocess.run(["node", "code/web/tests/final-handoff.cjs",
                                   f"http://127.0.0.1:{server.server_port}"], cwd=ROOT,
                                  env={k:v for k,v in os.environ.items() if k != "HANDOFF_CAPTURE"},
                                  capture_output=True, text=True, timeout=120)
            if proc.returncode:
                print(proc.stderr, file=sys.stderr)
                raise RuntimeError("Browser handoff test failed")
            receipts = [json.loads(line) for line in proc.stdout.splitlines()]
            assert [row["width"] for row in receipts] == [1440, 390]
            results["TC07"]["browser"] = receipts
        finally:
            server.shutdown()
            worker.join()


def verify_corpus(results):
    from report_app.pv_agent import FixtureWriter, generate_brief
    from report_app.pv_evidence import load_inputs

    full, full_trace = generate_brief(*load_inputs(), FixtureWriter(), "fixture")
    missing, trace = generate_brief(*load_inputs(["NEA"]), FixtureWriter(), "fixture")
    assert "2.78 亿千瓦 [NEA]" in full and not full_trace["missing"]
    assert "2.78" not in missing and trace["missing"] == ["pv-new-capacity"]
    assert "待核实" in missing and "588 GW" in missing
    results["TC04"] = dict(full=[line for line in full.splitlines() if "新增装机" in line],
                           missing=[line for line in missing.splitlines() if "待核实" in line or "588 GW" in line],
                           lookup_stages=[row["stage"] for row in trace["events"]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for this run")
    parser.add_argument("--baseline", action="store_true", help="also replay the archived 3da6114 code (Git history required)")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O so acceptance checks stay enabled")
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(CODE))
    stamp = source_stamp()
    record = dict(start=datetime.now().astimezone().isoformat(timespec="seconds"), code_sha256=stamp,
                  machine=platform.machine(), macos=platform.mac_ver()[0], python=platform.python_version(),
                  sqlite=sqlite3.sqlite_version, typst=command("typst", "--version"), node=command("node", "-v"),
                  playwright=command("node","-p","require('playwright/package.json').version"),
                  chromium=command("node","-e","require('playwright').chromium.launch({executablePath:"
                        "process.env.BROWSER_EXECUTABLE || undefined}).then(async b=>{console.log(b.version());await b.close()})"),
                  langgraph=importlib.metadata.version("langgraph"))
    results = {}
    if args.baseline:
        record["candidate_commit"] = command("git", "rev-parse", "HEAD")
        record["tracked_application_changes"] = command("git", "status", "--short", "--", "code")
        with TemporaryDirectory() as tmp:
            archive = subprocess.check_output(["git", "archive", BASELINE, "code"], cwd=ROOT)
            subprocess.run(["tar","-xf","-","-C",tmp],input=archive,check=True)
            probe = ("import sys;sys.path.insert(0, 'code');"
                     f"sys.path.insert(0,{str(Path(__file__).resolve().parent)!r});"
                     "from verify_delivery import scope_probe, json;print(json.dumps(scope_probe()))")
            previous = json.loads(command(sys.executable, "-c", probe, cwd=tmp))
            assert previous["saved_scope"] == previous["first"] and previous["launch_count"] == 1
            record["prior_defect"] = dict(commit=BASELINE, result=previous)
    results["TC01"] = scope_probe()
    assert results["TC01"]["saved_scope"] == results["TC01"]["change_to"]
    assert results["TC01"]["confirmation"] == "scope_source_gap" and not results["TC01"]["launch_count"]
    with TemporaryDirectory() as tmp:
        verify_api(tmp, results)
    verify_corpus(results)
    review = json.loads(command(sys.executable, "tools/evaluate_research_review.py"))
    write(args.output / "claim-review.json", review)
    results["TC04"]["review"] = {key: value for key,value in review.items() if isinstance(value, int)}
    record["regression"] = regression(args.output)
    methods = json.loads((args.output/"suites.json").read_text())["tests_midterm"]["passed"]
    results["TC03"] = next(name for name in methods if name.endswith(".test_socket_read_timeout_recovers_and_does_not_redo_first_chapter"))
    results["TC11"] = run_browser()
    assert stamp == source_stamp(), "Code changed during execution. Repeat against a frozen checkout."
    record["end"] = datetime.now().astimezone().isoformat(timespec="seconds")
    record["checks"] = dict(sorted(results.items()))
    write(args.output / "observations.json", record)
    print(record["regression"], results["TC10"]["p95_ms"], stamp)


if __name__ == "__main__":
    main()
