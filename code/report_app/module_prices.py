"""Page-checked annual prices for standard crystalline silicon modules in China."""
import csv
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

PUBLISHER = "IEA PVPS"
UNIT = "元/W"
PREFIX = "标准晶硅组件年度"
METRICS = {"min": PREFIX + "最低价", "typical": PREFIX + "典型价", "max": PREFIX + "最高价"}
SCOPE = ("本组口径说明：原表按年列出标准晶硅组件的最低、典型和最高价格，单位为人民币元/W。"
         "表中未给出成交权重、月度报价或逐笔交易记录，无法据此计算加权均价或还原月度价格。")
# The date of verification against the three publisher PDFs, not the database startup date.
CHECKED = "2026-11-29"


@dataclass(frozen=True)
class PriceTable:
    year: int
    title: str
    url: str
    locator: str
    digest: str
    observations: tuple

    @property
    def schema(self):
        # Correcting a transcription must not rewrite a prior report's source snapshot.
        extracted = (self.locator, self.observations, SCOPE)
        return sha256(json.dumps(extracted, ensure_ascii=False).encode()).hexdigest()

    @property
    def snapshot_digest(self):
        return sha256(f"{self.digest}:{self.schema}".encode()).hexdigest()

    def rows(self, raw):
        if sha256(raw).hexdigest() != self.digest:
            raise ValueError("出版方 PDF 版本有变，待重新核对价格原表")
        return self.observations, [(self.locator, SCOPE)]


def _load():
    path = Path(__file__).resolve().parents[1] / "data/studies/china-module-prices.csv"
    tables = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            year = int(row["year"])
            # The page fragment is both a stable address for this table and a direct reader link.
            url = row["pdf_url"] + "#page=" + row["pdf_page"]
            tables[url] = PriceTable(
                year, f"IEA PVPS《{year} 年中国光伏应用调查》组件价格表", url,
                f"PDF 第{row['pdf_page']}页（印刷第{row['printed_page']}页），表{row['table']}",
                row["pdf_sha256"],
                tuple(("China", year, label, UNIT, row[key]) for key, label in METRICS.items()),
            )
    return tables


TABLES = _load()


def install(db):
    """Seed checked excerpts transactionally without claiming a new online fetch."""
    db.execute("CREATE TABLE IF NOT EXISTS solar_price_editions(url TEXT PRIMARY KEY, source INTEGER NOT NULL)")
    db.execute("DELETE FROM solar_price_editions")
    for table in TABLES.values():
        db.execute("""INSERT OR IGNORE INTO solar_sources
            (url,digest,title,publisher,origin,fetched,checked,raw_digest)
            VALUES(?,?,?,?,?,?,?,?)""",
            (table.url, table.snapshot_digest, table.title, PUBLISHER, table.url, CHECKED, CHECKED, table.digest))
        sid = db.execute("SELECT id FROM solar_sources WHERE url=? AND digest=?",
                         (table.url, table.snapshot_digest)).fetchone()[0]
        db.execute("INSERT INTO solar_price_editions VALUES(?,?)", (table.url, sid))
        db.executemany("INSERT OR IGNORE INTO solar_observations VALUES(?,?,?,?,?,?)",
                       ((sid, *observation) for observation in table.observations))
        db.execute("INSERT OR IGNORE INTO solar_passages VALUES(?,?,?)", (sid, table.locator, SCOPE))


def jobs(plan, *, force=False):
    if "China" not in plan["regions"]:
        return []
    intent = " ".join([plan["title"], *plan["keywords"], *plan.get("sections", [])])
    wants_prices = "组件" in intent and any(word in intent for word in ("价格", "报价", "典型价", "最低价", "最高价"))
    selected = plan.get("industry_reference_ids", [])
    return [(t.url, t.title, PUBLISHER, t.url, t.rows, t.schema) for t in TABLES.values()
            if plan["start"] <= t.year <= plan["end"] and (
                force or wants_prices or f"pvps-china-{t.year}" in selected)]


def price_frequency(text):
    """Classify the explicitly requested frequency, ignoring excluded observations."""
    text = re.sub(r"(?:不推算|无需|不需要|不比较|不讨论|不要|不涉及|不采用|不看|不考虑|不计入|不用|不查|不取|不研究|不分析|不写|不含|不必|不再(?:查|看|研究|比较)?)[^，,。；;]*", "", text)
    text = re.sub(r"[^，,。；;]*(?:超出(?:本次|研究|统计)?范围|不在[^，,。；;]*范围(?:内)?|不纳入[^，,。；;]*)", "", text)
    # “从年度典型价改问月度现货价” refers to one new scope.
    revisions = re.split(r"改为|改成|改问|改查|改看|换成", text)
    if revisions[-1] and re.search(r"年度|年价|按年|逐年|逐月|月度|现货|加权|季度", revisions[-1]):
        text = revisions[-1]
    detailed = re.search(r"逐月|按月|每月|月度|月均|现货|加权均价|季度|[0-9]{1,2}月", text)
    annual = re.search(r"年度|逐年|按年|全年|每年", text)
    if detailed:
        return "mixed" if annual else "detailed"
    return "annual" if annual else None


def annual_only_gap(task):
    # New confirmed tasks contain only the accepted specification. Older tasks
    # may still carry the original conversation and manually edited scope.
    turns = [turn.get("question", "") for turn in task.get("商定事项", [])]
    for text in [task.get("范围", ""), *reversed(turns), task.get("需求", "")]:
        frequency = price_frequency(text)
        if frequency:
            return {"annual": None, "mixed": "partial", "detailed": "unsupported"}[frequency]
    return None


def discussion_price_gap(scope, groups):
    if not (("组件" in scope and re.search(r"价|便宜|贵", scope)) or "module_prices" in groups):
        return ""
    if price_frequency(scope) in ("mixed", "detailed"):
        return "组件年度调查只列最低、典型和最高价。逐月、现货或加权价格需要对应频率和口径的原始资料。"
    return ""


def coverage_gaps(plan, evidence):
    """Check requested country/year/column cells directly against parsed rows."""
    years = range(plan["start"], plan["end"] + 1)
    present = {(year, row.get("metric")) for row in evidence if row.get("region") == "China"
               for year, _ in row.get("series", [])}
    limits = []
    for year in years:
        missing = [label.removeprefix(PREFIX) for label in METRICS.values() if (year, label) not in present]
        if missing:
            limits.append(f"{year}年中国标准晶硅组件价格缺少{'、'.join(missing)}。")
    other = [region for region in plan["regions"] if region != "China"]
    if other:
        limits.append("本次原表只覆盖中国，缺少以下市场的同口径价格：" + "、".join(other) + "。")
    return limits


def price_question(plan, task):
    text = " ".join((plan["title"], *plan.get("sections", []), task.get("需求", ""), task.get("范围", "")))
    if not re.search(r"价|贵|便宜", text):
        return False
    # A price table alone cannot establish business performance, causes or forecasts.
    return not re.search(r"利润|财务|现金流|收益率|预测|为何|为什么|因果|成因|产量|装机量|成交量分析", text)
