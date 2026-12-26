"""Compare the cited observations of two reports without consulting today's prices."""
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import re

from . import knowledge
from .errors import AppError
from .report_review import export_markdown


STATUSES = ("changed", "updated", "unverified", "retained", "added", "removed")


def _report_info(row):
    title = re.search(r"^# (.+)$", row["markdown"], flags=re.M)
    return dict(id=row["id"], title=title[1] if title else row.get("question", "研究报告"),
                approved=bool(row.get("approved")),
                revision=sha256(row["markdown"].encode()).hexdigest(),
                markdown_sha256=sha256(export_markdown(row["markdown"])).hexdigest())


def _cited_values(db, row):
    """Key by the observation, retaining all local aliases and conflicting versions."""
    cited = knowledge.cited_refs(row["markdown"])
    values = defaultdict(dict)
    text_refs = []
    for source in row["evidence"]:
        ref = source["ref"]
        if ref not in cited:
            continue
        cited.remove(ref)
        series = source.get("raw_series") or source.get("series")
        if not series:
            text_refs.append(ref)
            continue
        actual = list(knowledge.observations(source, db))
        for point in actual:
            versions = values[point["unit_id"]]
            entry = versions.setdefault(point["version_id"], dict(point, refs=[]))
            if ref not in entry["refs"]:
                entry["refs"].append(ref)
            if source.get("knowledge_selected"):
                entry["selected"] = True
        # A legacy displayed value may be rounded. Keep it visible without calling
        # a comparison against it a revision, addition or removal.
        recovered = {point["year"] for point in actual}
        for year, shown in series:
            if year in recovered:
                continue
            url = source.get("data_url") or source.get("url")
            unit_id = None
            if url and all(source.get(field) for field in ("publisher", "region", "metric", "unit")):
                unit_id = knowledge.observation_id(source, year, url)
            key = unit_id or (row["id"], ref, year)
            point = {field: source.get(field) for field in (
                "metric", "region", "unit", "publisher", "title", "locator", "url", "data_url", "digest"
            )}
            values[key][ref] = dict(point, year=year, value=str(shown), refs=[ref],
                                    unit_id=unit_id, version_id=None)
    if cited:
        raise AppError("正文引用的部分证据记录缺失，请核对归档文件。", 409, "missing_cited_evidence")
    return values, text_refs


def _status(before, after):
    if len(before) > 1 or len(after) > 1 or any(not point["version_id"] for point in before + after):
        return "unverified"
    if not before:
        return "added"
    if not after:
        return "removed"
    if before[0]["version_id"] == after[0]["version_id"]:
        return "retained"
    if Decimal(before[0]["value"]) == Decimal(after[0]["value"]):
        return "updated"
    return "changed"


def compare_reports(store, parent, current):
    """Match source, publisher, metric, region, year and unit before comparing raw values."""
    with closing(store.connect()) as db:
        db.execute("BEGIN")
        original, parent_text = _cited_values(db, parent)
        revised, current_text = _cited_values(db, current)
    items = []
    counts = Counter(dict.fromkeys(STATUSES, 0))
    for key in dict.fromkeys([*revised, *original]):
        before = list(original[key].values())
        after = list(revised[key].values())
        status = _status(before, after)
        point = (after or before)[0]
        item = {name: point[name] for name in ("unit_id", "metric", "region", "unit", "year", "publisher")}
        items.append(dict(item, status=status, before=before, after=after))
        counts[status] += 1
    items.sort(key=lambda item: (STATUSES.index(item["status"]), not any(v.get("selected") for v in item["after"])))
    return dict(version=1, parent=_report_info(parent), current=_report_info(current),
                counts=dict(counts), items=items, text_refs=dict(parent=parent_text, current=current_text))


def compare_with_parent(research, key):
    """Use the saved parent relationship; the request cannot substitute another report."""
    spec = research.spec(key)
    if not spec:
        research.rows(key)  # Distinguish an unknown ID from a standalone brief.
    parent_id = (spec or {}).get("parent_report_id")
    if not parent_id:
        raise AppError("这份报告没有接续的原稿。", 409, "no_parent_report")
    if parent_id != "sample-price" and not re.fullmatch(r"[a-f0-9]{32}", parent_id):
        raise AppError("找不到对应原稿，请核对研究记录。", 409, "invalid_parent_report")
    original = knowledge.approved_archive(research, parent_id)
    if not original:
        raise AppError("原稿的确认件或证据记录不完整，暂时无法对照。", 409, "invalid_parent_report")
    try:
        current = research.task(key)
        if current["status"] != "ready":
            raise AppError("本稿写完后才能与原稿对照。", 409, "report_not_ready")
        if current.get("approved"):
            current = knowledge.approved_archive(research, key)
        if not current or not isinstance(current.get("evidence"), list) or not all(
            knowledge.valid_archived_row(entry) for entry in current["evidence"]
        ):
            raise ValueError("invalid report evidence")
    except (OSError, ValueError, KeyError, TypeError):
        raise AppError("本稿的正文或证据记录不完整，暂时无法对照。", 409, "invalid_current_report") from None
    comparison = compare_reports(research.store, original, current)
    if spec.get("workflow") == "price_brief":
        from .price_brief import brief_uses
        uses = brief_uses(current)
        for item in comparison["items"]:
            if len(item["after"]) == 1 and len(item["after"][0]["refs"]) == 1:
                ref = item["after"][0]["refs"][0]
                if ref in uses:
                    item["uses"] = uses[ref]
    return comparison
