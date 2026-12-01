"""Expose manually checked reading notes; factual observations remain in the source library."""

from copy import deepcopy
import json
from pathlib import Path

from .module_prices import TABLES
from .studies import STUDIES
from . import report_excerpts


TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


def _load():
    studies = {study.key: study for study in STUDIES}
    styles = json.loads((TEMPLATES / "report-styles.json").read_text(encoding="utf-8"))
    entries = json.loads((TEMPLATES / "reference-reports.json").read_text(encoding="utf-8"))
    for table in TABLES.values():
        key = f"pvps-china-{table.year}"
        section = {"locator": table.locator,
                   "lesson": "按年读标准晶硅组件的最低价、典型价和最高价。比较时沿用相同产品、币种和元/W单位。"}
        if key in studies:
            card = next(entry for entry in entries if entry["id"] == key)
            card["sections"].append(section)
            card["topics"].append("组件价格")
        else:
            entries.append(dict(id=key, role="industry", year=2025, title=table.title.removesuffix("组件价格表"),
                                publisher="IEA PVPS", url=table.url, topics=["中国市场", "组件价格"],
                                summary=f"这份调查列出 {table.year} 年中国标准晶硅组件的三种年度价格。可与其他年份的同名表逐列比较。",
                                sections=[section]))
    for entry in entries:
        if entry["id"] in studies:
            study = studies[entry["id"]]
            entry.update(title=study.title, publisher=study.publisher, url=study.landing)
        elif entry["role"] == "method":
            entry["title"] = styles[entry.pop("style")]["source"]
    entries.extend(report_excerpts.cards())
    return {entry["id"]: entry for entry in entries}


_REPORTS = _load()


def catalog():
    """Return independent public cards in catalog order. Year means publication year."""
    return deepcopy(list(_REPORTS.values()))


def selected_reports(ids):
    """Resolve an ordered UI selection without accepting paths, arbitrary URLs or repeated IDs."""
    if not isinstance(ids, list) or len(ids) > len(_REPORTS):
        raise ValueError("请从参考报告目录中选择报告。")
    if any(not isinstance(key, str) or key not in _REPORTS for key in ids):
        raise ValueError("所选参考报告不在目录中。")
    if len(set(ids)) != len(ids):
        raise ValueError("同一本参考报告只需选择一次。")
    return [deepcopy(_REPORTS[key]) for key in ids]
