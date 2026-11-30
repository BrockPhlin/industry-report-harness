"""Publisher PDF excerpts bundled with the workbench, independent of network access."""
import json
from hashlib import sha256
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data/studies/report-excerpts.json"
REPORTS = json.loads(DATA.read_text(encoding="utf-8"))
BY_URL = {report["url"]: report for report in REPORTS}
CHECKED = "2026-11-30"


def cards():
    for r in REPORTS:
        yield dict(id=r["id"], role="industry", title=r["title"], year=r["year"],
                   publisher=r["publisher"], url=r["url"], summary=r["summary"], topics=r["topics"],
                   sections=[dict(locator=r["locator"], lesson=r["lesson"])])


def snapshot(r):
    # A corrected transcription becomes a separate edition even if the publisher PDF is identical.
    return sha256(json.dumps(r, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def install(db):
    for r in REPORTS:
        digest = snapshot(r)
        db.execute("""INSERT OR IGNORE INTO solar_sources
            (url,digest,title,publisher,origin,fetched,checked,raw_digest)
            VALUES(?,?,?,?,?,?,?,?)""", (r["url"], digest, r["title"], r["publisher"],
                       r["url"], CHECKED, CHECKED, r["sha256"]))
        sid = db.execute("SELECT id FROM solar_sources WHERE url=? AND digest=?",
                         (r["url"], digest)).fetchone()[0]
        db.execute("INSERT OR IGNORE INTO solar_passages VALUES(?,?,?)", (sid,r["locator"],r["summary"]))
        if r["observation"]:
            db.execute("INSERT OR IGNORE INTO solar_observations VALUES(?,?,?,?,?,?)", (sid,*r["observation"]))


def selected_observations(db, plan):
    """Only bring numeric report evidence into a matching region and period."""
    selected = set(plan.get("industry_reference_ids", []))
    for r in REPORTS:
        point = r["observation"]
        if r["id"] not in selected or not point:
            continue
        if point[0] in plan["regions"] and plan["start"] <= point[1] <= plan["end"]:
            row = db.execute("SELECT id FROM solar_sources WHERE url=? AND digest=?",
                             (r["url"], snapshot(r))).fetchone()
            yield row[0], dict(source=r["title"], result="读取已核对的报告原表", url=r["url"])
