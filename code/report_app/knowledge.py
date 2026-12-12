"""Reusable, version-pinned observations from local research reports and their sources."""
from collections import defaultdict
from contextlib import closing
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urldefrag

from . import module_prices
from .errors import AppError
from .evidence_changes import consistent_with_display
from .provinces import REGIONS as PROVINCES
from .trade import COUNTRIES

SAMPLE = Path(__file__).resolve().parents[2] / "presentations/02-midterm/evidence/module-prices"
MAX_PICKS = 24


def identity(*parts):
    return sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _legacy_measurements(db, row):
    """An older display can be reused only when its original snapshot is unambiguous."""
    if db is None:
        return []
    data_url = row.get("data_url")
    url = data_url or row.get("url")
    field = "s.url" if data_url else "s.origin"
    matches = db.execute(f"""SELECT s.url,o.year,o.value FROM solar_sources s JOIN solar_observations o
                            ON o.source=s.id WHERE {field}=? AND COALESCE(s.raw_digest,s.digest)=?
                            AND s.publisher=? AND o.region=? AND o.metric=? AND o.unit=?""",
                         (url,row["digest"],row["publisher"],row["region"],row["metric"],row["unit"]))
    by_year = defaultdict(set)
    urls = set()
    for asset, year, value in matches:
        urls.add(asset)
        by_year[year].add(value)
    if len(urls) != 1:
        return []
    asset = urls.pop()
    values = []
    for year, shown in row.get("series") or []:
        matches = {v for v in by_year[year] if consistent_with_display(v, shown, row["unit"])}
        if len(matches) == 1:
            values.append((year, matches.pop(), asset))
    return values


def observation_id(row, year, url):
    return identity(urldefrag(url).url, row["publisher"], row["region"], row["metric"], year, row["unit"])


def observations(row, db=None):
    """An archive can contain several years under one local E number."""
    url = row.get("data_url") or row.get("url")
    if not url or not all(row.get(k) for k in ("metric", "region", "unit", "locator", "digest", "publisher")):
        return
    series = row.get("raw_series")
    points = ((year, value, url) for year, value in series) if series else _legacy_measurements(db, row)
    for year, raw, url in points:
        try:
            finite = Decimal(str(raw)).is_finite()
        except InvalidOperation:
            finite = False
        if type(year) is not int or not finite:
            continue
        value = str(raw)
        unit_id = observation_id(row, year, url)
        version_id = identity(unit_id, row["digest"], value, row["locator"])
        yield dict(unit_id=unit_id, version_id=version_id, year=year, value=value,
                   **{k: row.get(k) for k in ("metric","unit","region","title","source","url","digest",
                                              "locator","publisher","fetched")}, data_url=url)


def valid_archived_row(row):
    if not isinstance(row, dict) or not isinstance(row.get("ref"), str):
        return False
    text_fields = ("metric","region","unit","locator","digest","publisher","title","url","data_url","fetched")
    if any(value is not None and not isinstance(value, str) for value in (row.get(k) for k in text_fields)):
        return False
    for key in ("raw_series", "series"):
        points = row.get(key)
        if points is not None and (
            not isinstance(points, list) or any(
                not isinstance(point, list) or len(point) != 2 or type(point[0]) is not int
                or type(point[1]) not in (str, int, float) for point in points
            )
        ):
            return False
    return True


def cited_refs(markdown):
    article = re.split(r"^## 资料来源\s*$", markdown, maxsplit=1, flags=re.M)[0]
    return set(re.findall(r"\[(E\d+)\]", article))


def approved_archive(research, key):
    """Read and validate the reviewed body, receipt and trace as one archive."""
    if key == "sample-price":
        folder = SAMPLE
        trace, body = folder / "evidence.json", folder / "report.md"
        pdf, confirmation = folder / "report.pdf", trace
    else:
        folder = research.root / key
        trace, body = folder / "trace.json", folder / "reviewed/brief.md"
        pdf, confirmation = folder / "reviewed/brief.pdf", folder / "reviewed/confirmation.json"
    try:
        receipt = json.loads(confirmation.read_bytes())
        if not isinstance(receipt, dict) or (key == "sample-price" and receipt.get("approved") is not True):
            return None
        raw = body.read_bytes()
        if receipt.get("markdown_sha256") != sha256(raw).hexdigest():
            return None
        with pdf.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                return None
        bundle = receipt if confirmation == trace else json.loads(trace.read_bytes())
        if not isinstance(bundle, dict) or not isinstance(bundle.get("evidence"), list):
            return None
        rows = bundle["evidence"]
        if not all(valid_archived_row(row) for row in rows):
            return None
        markdown = raw.decode("utf-8")
    except (OSError, ValueError):
        return None
    return dict(id=key, markdown=markdown, evidence=rows, approved=True)


def catalog(research, required_report=""):
    """Reconstruct aliases from verified archives without one bad report blocking the rest."""
    versions, report_refs, lookup = {}, defaultdict(list), defaultdict(set)
    jobs = [dict(id="sample-price", question="中国标准晶硅组件年度价格"), *research.rows()]
    with closing(research.store.connect()) as db:
        for job in jobs:
            key = job["id"]
            archive = approved_archive(research, key)
            if archive is None:
                if key == required_report:
                    raise AppError("原报告尚未确认或归档文件不完整，请检查核对稿和证据记录", 409, "report_not_approved")
                continue
            used = cited_refs(archive["markdown"])
            for row in archive["evidence"]:
                if row["ref"] not in used:
                    continue
                for item in observations(row, db):
                    vid = item["version_id"]
                    versions.setdefault(vid, dict(item, is_current=False))
                    link = dict(id=key, title=job["question"], ref=row["ref"])
                    if link not in report_refs[vid]:
                        report_refs[vid].append(link)
                    lookup[item["data_url"]].add((item["region"], item["year"]))
    # Ask the same parser used by the writer for current locators and precision.
    # Restrict lookups to the referenced assets and exact years (series can be sampled).
    current_requests = defaultdict(list)
    with closing(research.store.connect()) as db:
        for url, keys in lookup.items():
            source = db.execute("SELECT id FROM solar_current_sources WHERE url=?", (url,)).fetchone()
            if source:
                for region, year in sorted(keys):
                    current_requests[(region,year)].append(source["id"])
    archived_ids = {item["unit_id"] for item in versions.values()}
    for (region,year), sources in current_requests.items():
        plan = dict(regions=[region],start=year,end=year,keywords=[],monthly_requested=True,
                    cell_requested=True,nbs_generation_requested=True)
        for row in research.library.select(sources,plan):
            for item in observations(row):
                if item["unit_id"] in archived_ids:
                    versions[item["version_id"]] = dict(item,is_current=True)
    for key,item in versions.items():
        item.update(reports=report_refs[key], is_archived=bool(report_refs[key]))
    return versions


# Keep later positive instructions, e.g. “不用典型价只看最高价”.
_SCOPE_EXCLUSION = re.compile(
    r"(?:不含|不采用|不再(?:看|用|查|讨论|比较)|不看|不用|不查|不研究|不分析|不讨论|无需|不涉及|不比较|排除)"
    r"[^，,；;。\n]*?(?=(?:只|仅)(?:看|用|查|比较|分析|采用)|改为|改成|改看|[，,；;。\n]|$)"
)


def capacity_bases(text):
    """Explicit engineering bases only. A value in plain MW or GW has no implied side."""
    text = re.sub(r"(?:不区分|不限定|不限|无需区分)(?:交流[与和或、/]直流|交直流|直交流)(?:侧|口径)?", "", text)
    if re.search(r"(?:交直流|直交流|交[/／]直流)(?:侧|口径)?", text):
        return {"AC", "DC"}
    result = set()
    for key, label in (("AC", "交流"), ("DC", "直流")):
        if (re.search(label + r"(?:侧|端|口径|装机)", text)
                or re.search(r"(?<![A-Za-z])(?:[kMGT]?W[ (（_-]*)?" + key + r"(?![A-Za-z])", text, re.I)):
            result.add(key)
    return result


def requested_subject(text):
    """Keep study targets separate from exclusions, examples and publication dates."""
    text = re.sub(r"(?:发布于|发表于|出版于|发布日期[为是：:]?)\s*(?:19|20)\d{2}年?(?:\d{1,2}月)?(?:\d{1,2}日)?", "", text)
    text = re.sub(r"(?:19|20)\d{2}年(?:\d{1,2}月)?(?:\d{1,2}日)?(?:刊发|公布|发布|出版)", "", text)
    parts = []
    for clause in re.split("[，,；;。\n]", text):
        clause = re.split(r"例如|比如|示例|举例", clause)[0]
        clause = _SCOPE_EXCLUSION.sub("", clause)
        if re.search(r"不在.{0,5}范围|超出.{0,4}范围|不纳入", clause):
            continue
        clause = re.split(r"改为|改成|改问|改查|改看|换成", clause)[-1]
        parts.append(clause)
    return "，".join(parts)


def study_years(text):
    years = {int(y) for y in re.findall(r"(?<!\d)((?:19|20)\d{2})(?!\d)", text)}
    for start, end in re.findall(r"((?:19|20)\d{2})年?\s*[-—–至到~]\s*((?:19|20)\d{2})", text):
        years.update(range(int(start), int(end) + 1))
    return years


def _relevance(item, query):
    hay = " ".join(str(item[x]) for x in ("title","publisher","metric","region","year","unit"))
    chinese = set(re.findall(r"(?=([\u3400-\u9fff]{2}))",query))
    latin = set(re.findall(r"[a-zA-Z][a-zA-Z0-9]+",query.lower()))
    matched = sum(1 for token in chinese | latin if token in hay.lower())
    years = study_years(requested_subject(query))
    if years and item["year"] not in years:
        return 0
    score = matched + int(bool(years))
    if "便宜" in query and "价" in item["metric"]:
        score += 3
    for label in ("典型","最低","最高","产量","装机"):
        if label in query and label in item["metric"]:
            score += 4
    return score


def conflict(item, spec, question):
    turns = list(reversed([x.get("question","") for x in spec.get("turns",[])]))
    latest = ([spec["scope"]] if spec.get("scope_current") and spec.get("scope") else
              [*turns, spec.get("scope", ""), question])
    groups = set(spec.get("source_groups") or [])
    price_metric = item["metric"] in module_prices.METRICS.values()
    if groups == {"module_prices"} and not (
        price_metric and (item.get("data_url") or item.get("url")) in module_prices.TABLES
    ):
        return f'{item["metric"]}并非所选中国组件年度价格表的观测'
    if price_metric:
        for text in latest:
            frequency = module_prices.price_frequency(text)
            if frequency == "detailed":
                return f'{item["metric"]}只有年度记录，不能回答月度或现货问题'
            if frequency:
                break
        if groups and not groups & {"module_prices", "studies"}:
            return f'{item["metric"]}的发布方不在所选来源范围内'
    current = next((t for t in latest if t.strip()), "")
    subject = requested_subject(current)
    excluded = "，".join(m[0] for m in _SCOPE_EXCLUSION.finditer(re.split("例如|比如|示例|举例", current)[0]))
    if price_metric and any(q in excluded and q not in subject and q in item["metric"] for q in ("典型", "最高", "最低")):
        return f'研究范围已排除{item["metric"]}'
    if re.search(r"装机|并网容量", item["metric"]):
        required_bases = capacity_bases(subject)
        forbidden_bases = capacity_bases(excluded) - required_bases
        if required_bases or forbidden_bases:
            observed_bases = capacity_bases(item["unit"] + " " + item["metric"])
            if len(observed_bases) != 1:
                return "该装机记录没有明确且一致的交直流口径，需回原表核实"
            if observed_bases & forbidden_bases or (required_bases and not observed_bases <= required_bases):
                return f'该装机记录采用{next(iter(observed_bases))}口径，与研究范围不符'
    years = study_years(subject)
    if years and item["year"] not in years:
        return f'{item["year"]}年的{item["metric"]}不在研究时期内'
    regions = {r for r in PROVINCES if r in subject}
    if not regions:
        regions = {en for en, (_, zh) in COUNTRIES.items() if en.lower() in subject.lower() or zh in subject}
    if regions and item["region"] not in regions:
        return f'{item["region"]}的{item["metric"]}不在所选地区内'
    price_question = "价" in subject or "便宜" in subject
    quantity_question = any(word in subject for word in ("装机", "产量", "发电量", "出口量", "进口量"))
    if price_question and not quantity_question and any(
        word in item["metric"] for word in ("装机", "产量", "发电量", "出口量", "进口量")
    ):
        return f'{item["metric"]}属于数量指标，不能回答本题的价格问题'
    if price_metric:
        qualifiers = {q for q in ("典型","最高","最低") if q in subject}
        if qualifiers and not any(q in item["metric"] for q in qualifiers):
            return f'所选的{item["metric"]}与要求的价格列不同'
        if not any(x in subject for x in ("价","便宜","贵")) and any(x in subject for x in ("装机","发电量","产量","出口量")):
            return "组件价格记录不能回答本次的装机或产量等数量指标"
    agencies = {"国家能源局":"国家能源局","工信部":"工信部","工业和信息化部":"工信部","国家统计局":"国家统计局",
                "IEA PVPS":"IEA PVPS","IRENA":"IRENA","Eurostat":"Eurostat"}
    required = set()
    for phrase in re.findall(r"(?:只|仅)(?:允许)?(?:使用|采用|用|参考|依据|查|引用)([^，。；]+)", subject):
        required.update(agency for key, agency in agencies.items() if key in phrase)
    if required and not any(agency in item["publisher"] for agency in required):
        return f'发布方{item["publisher"]}不在本次指定机构内'
    return ""


def compatible_selection(spec, question):
    return list(dict.fromkeys(reason for item in spec.get("knowledge_records", [])
                              if (reason := conflict(item,spec,question))))


def list_units(research, query="", report_id="", task_id=""):
    if len(query) > 2400:
        raise AppError("查询过长")
    if report_id:
        if report_id != "sample-price":
            research.rows(report_id)
    spec = research.spec(task_id) if task_id else None
    if task_id and not spec:
        raise AppError("找不到研究任务",404)
    question = research.rows(task_id)["question"] if spec else ""
    versions = catalog(research, report_id)
    for pinned in (spec or {}).get("knowledge_records", []):
        versions.setdefault(pinned["version_id"], dict(pinned, is_current=False))
    groups = defaultdict(list)
    for item in versions.values():
        groups[item["unit_id"]].append(item)
    matches = []
    for items in groups.values():
        items.sort(key=lambda x:(x["is_current"],x.get("fetched") or "",x["version_id"]),reverse=True)
        candidates = [v for v in items if not report_id or any(r["id"]==report_id for r in v["reports"])]
        if not candidates:
            continue
        item = candidates[0]
        score = _relevance(item,query) if query.strip() else 1
        if not score:
            continue
        reasons = {v["version_id"]: (conflict(v,spec,question) if spec else "") for v in items}
        items = [dict(v,compatible=not reasons[v["version_id"]],reason=reasons[v["version_id"]]) for v in items]
        reason = reasons[item["version_id"]]
        why = []
        if report_id:
            why.append("原报告正文或附表已引用")
        if item["year"] in study_years(requested_subject(query)):
            why.append(f'对应{item["year"]}年')
        why.extend(f"指标含“{label}”" for label in ("典型","最低","最高","装机","产量") if label in query and label in item["metric"])
        if not why:
            why.append("相关资料的标题或指标与提问匹配" if query else "来自已引用的研究资料")
        matches.append((score,dict(item,versions=items,compatible=not reason,reason=reason,
                                  recommendation_reason="，".join(why))))
    matches.sort(key=lambda pair:(-pair[0],-pair[1]["year"],pair[1]["metric"],pair[1]["unit_id"]))
    return dict(items=[item for _,item in matches],selected_version_ids=(spec or {}).get("knowledge_version_ids",[]),
                selection_conflicts=compatible_selection(spec,question) if spec else [])


def resolve(research, ids, pinned=()):
    if not isinstance(ids,list) or len(ids)>MAX_PICKS or any(not isinstance(i,str) for i in ids):
        raise AppError("请勾选有效的知识版本，每次最多24条")
    if not ids:
        return []
    versions = {**{k["version_id"]: k for k in pinned}, **catalog(research)}
    if any(i not in versions for i in ids):
        raise AppError("未找到所选证据版本，请刷新资料")
    records = [versions[i] for i in dict.fromkeys(ids)]
    if len({r["unit_id"] for r in records}) != len(records):
        raise AppError("同一知识单元只能采用一个版本")
    return records


def merge_evidence(evidence, records, plan):
    """Pin the requested vintage; exclude duplicate facts even inside multi-year series."""
    if not records:
        return evidence
    selected = {r["unit_id"]:r for r in records}
    for item in records:
        if item["region"] not in plan["regions"] or not plan["start"]<=item["year"]<=plan["end"]:
            raise AppError("所勾选知识与拟定的地区或年份不一致，请调整研究范围")
    def as_row(k):
        return dict(**{f:k[f] for f in ("source","title","publisher","url","data_url","digest","fetched",
                                         "locator","metric","unit","region","unit_id","version_id")},
                    text=f'{k["region"]}，{k["metric"]}：{k["year"]}年 {k["value"]} {k["unit"]}。',
                    series=[[k["year"],k["value"]]], raw_series=[[k["year"],k["value"]]])
    kept = []
    for row in evidence:
        points = list(observations(row))
        if any(p["unit_id"] in selected for p in points):
            kept.extend(as_row(p) for p in points if p["unit_id"] not in selected)
        else:
            kept.append(row)
    rows = [dict(as_row(k),knowledge_selected=True,knowledge_reports=k["reports"]) for k in records] + kept
    return [dict(r,ref=f"E{i}") for i,r in enumerate(rows,1)]
