"""Prepare an offline, single-column brief from the price study's frozen citations."""
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import re
from shutil import rmtree
from tempfile import TemporaryDirectory
from uuid import uuid4

from . import knowledge, long_report, module_prices
from .errors import AppError
from .store import now


def check_price_scope(data):
    """Preflight and write share a fixed offline vocabulary. Free-form discussion stays in Research."""
    frequency = data.get("frequency", "annual")
    questions = {
        "annual": ("比较年度价格", "每年选同一列。可以比较最低价、典型价或最高价。"),
        "monthly": ("逐月走势", "三张年表没有逐月报价。请补充按月记录的同类组件价格，或改为比较年度价格。"),
        "weighted": ("成交加权均价", "原表没有每笔成交量，无法算出成交加权均价。请补充成交量和成交价，或改为比较年度价格。"),
    }
    if not isinstance(frequency, str) or frequency not in questions:
        raise AppError("请从年度价格、逐月走势和成交加权均价中选择。")
    question, message = questions[frequency]
    gap = module_prices.discussion_price_gap(question, ["module_prices"])
    return dict(frequency=frequency, allowed=frequency == "annual" and not gap, message=message,
                scope=question)


def brief_uses(current):
    """Map actual citations and adjacent calculations in a frozen price brief.

    Only annotate the generator's known year/price/difference schema. Never infer
    a dependency from a repeated digit or match an unrelated line by value.
    """
    rows = sorted((source["raw_series"][0][0], source["raw_series"][0][1], source["ref"])
                  for source in current["evidence"] if len(source.get("raw_series") or []) == 1)
    if len(rows) != len(current["evidence"]) or not 2 <= len(rows) <= 3:
        return {}
    lines = current["markdown"].splitlines()
    uses = {}
    for i, (year, value, ref) in enumerate(rows):
        if not re.fullmatch(r"[0-9]+[.][0-9]{2}", str(value)) or ref in uses:
            return {}
        sentences = [line.strip() for line in lines if not line.lstrip().startswith(("#", "|", "表", "["))
                     and f"[{ref}]" in line]
        uses[ref] = dict(sentences=sentences, changes=[])
        delta = "—" if i == 0 else f"{Decimal(value) - Decimal(rows[i-1][1]):+.2f}"
        if f"| {year} | {value} | {delta} |" not in lines:
            return {}
        if i:
            old, previous, previous_ref = rows[i-1]
            change = dict(start=old, end=year, before=previous, after=value, delta=delta)
            for related in (previous_ref, ref):
                uses[related]["changes"].append(change)
    return uses


def _observations(research, years, metric):
    # Always use the edition actually cited by the archived study, even after a reparse.
    items = knowledge.list_units(research, report_id="sample-price")["items"]
    records = []
    for year in years:
        candidates = [item for item in items if item["year"] == year and item["metric"] == metric
                      and item["region"] == "China" and item["unit"] == module_prices.UNIT
                      and item["publisher"] == module_prices.PUBLISHER]
        if len(candidates) != 1:
            raise AppError(f"原稿中无法唯一确定 {year} 年的{metric}，请核对原表。", 409)
        records.append({k: v for k, v in candidates[0].items()
                        if k not in ("versions", "recommendation_reason", "compatible", "reason")})
    return records


def _brief(plan, evidence, metric):
    from pv_brief import review_contract

    entries = [row["raw_series"][0] for row in evidence]
    prices = [Decimal(value) for _, value in entries]
    refs = " ".join(f'[{row["ref"]}]' for row in evidence)
    label = metric.removeprefix(module_prices.PREFIX)
    direction = "等于"
    if prices[-1] != prices[0]:
        direction = "低于" if prices[-1] < prices[0] else "高于"
    summary = f"{entries[-1][0]} 年{label}{direction} {entries[0][0]} 年。"
    if len(entries) == 3:
        first_gap, second_gap = abs(prices[1] - prices[0]), abs(prices[2] - prices[1])
        if first_gap == second_gap:
            summary += "两段的价格变动幅度相同。"
        else:
            start = 0 if first_gap > second_gap else 1
            summary += f"{entries[start][0]} 至 {entries[start+1][0]} 年的变化更大。"
    summary += " " + refs
    facts = [f'{year} 年，中国{metric}为 {value} 元/W。 [{row["ref"]}]'
             for (year, value), row in zip(entries, evidence)]
    table = [None, f"表 1　{metric}（元/W） {refs}", f"| 年份 | {label} |", "| --- | ---: |",
             *(f"| {year} | {value} |" for year, value in entries)]
    chart = long_report.chart_data(table)
    # The chart plots only published prices. The rightmost table column is a
    # derived difference between selected years, even if a year was skipped.
    rows = [f"| 年份 | {label}（元/W） | 较上个所选年份变化（元/W） |", "| --- | ---: | ---: |"]
    for i, (year, value) in enumerate(entries):
        delta = "—" if i == 0 else f"{prices[i]-prices[i-1]:+.2f}"
        rows.append(f"| {year} | {value} | {delta} |")
    body = ["# " + plan["title"], "运行方式：离线价格简报。状态：待人工核对。",
            "## 价格变化", summary, *facts, "## 数据附表", table[1], "\n".join(rows),
            "变化值由本组程序按表中两行相减得出，正号表示上涨，负号表示下降。",
            "## 数据口径与覆盖范围", "本次按所选年份比较同一列，沿用原报告引用的 IEA PVPS 中国年度调查版本。"
            "原表没有逐月报价和成交权重，无法据此还原月度走势或计算成交均价。", "## 资料来源"]
    for row in evidence:
        body.append(f'[{row["ref"]}｜{row["title"]}]({row["url"]}) ｜{row["locator"].split(" · ")[0]}')
    markdown = "\n\n".join(body) + "\n"
    protected = markdown.splitlines()
    retrieval = [dict(source=row["title"], result=row["locator"]) for row in evidence]
    trace = dict(kind="long", mode="price_brief", plan=plan, events=[], missing=[], conflicts=[],
                 evidence=evidence, retrieval=retrieval, protected_lines=protected,
                 body_length=long_report.length_of("\n".join([summary, *facts])),
                 chart=chart, charts=[chart] if chart else [], review_contract=review_contract(markdown, protected))
    return markdown, trace


def create_price_brief(research, data):
    scope = check_price_scope(data)
    if not scope["allowed"]:
        raise AppError(scope["message"], 409, "unsupported_price_scope")
    years = data.get("years")
    column = data.get("column")
    allowed = {table.year for table in module_prices.TABLES.values()}
    if (not isinstance(years, list) or not 2 <= len(years) <= len(allowed)
            or any(type(y) is not int or y not in allowed for y in years) or len(set(years)) != len(years)):
        raise AppError("请选择原报告中至少两个不同的年度。")
    if not isinstance(column, str) or column not in module_prices.METRICS:
        raise AppError("请选择最低价、典型价或最高价。")
    if data.get("confirm") is not True:
        raise AppError("请先确认简报的年份与价格列。")
    years = sorted(years)
    metric = module_prices.METRICS[column]
    records = _observations(research, years, metric)
    period = f"{years[0]}—{years[-1]}" if years[-1]-years[0] == len(years)-1 else "、".join(map(str,years))
    title = f"{period} 年中国{metric.replace('年度', '')}"
    plan = dict(title=title, regions=["China"], start=years[0], end=years[-1], sections=["价格变化"],
                source_groups=["module_prices"])
    evidence = knowledge.merge_evidence([], records, plan)
    markdown, trace = _brief(plan, evidence, metric)
    key = uuid4().hex
    research.root.mkdir(parents=True, exist_ok=True)
    output = research.root / key
    # Publish both files together before making this history entry visible.
    with TemporaryDirectory(dir=research.root) as tmp:
        staging = Path(tmp) / "report"
        staging.mkdir()
        (staging / "draft.md").write_text(markdown, encoding="utf-8")
        (staging / "trace.json").write_text(json.dumps(trace, ensure_ascii=False), encoding="utf-8")
        staging.rename(output)
        try:
            with closing(research.store.connect()) as db, db:
                db.execute("INSERT INTO research(id,question,focus,mode,model,created) VALUES(?,?,?,?,?,?)",
                           (key, title, "[]", "price_brief", "", now()))
                db.execute("""INSERT INTO long_jobs
                    (id,workflow,scope,target,style,phase,outline,source_groups,knowledge_records,parent_report_id,scope_note)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (key, "price_brief", title, None, "research", "writing", json.dumps(plan["sections"]),
                     json.dumps(plan["source_groups"]), json.dumps(records, ensure_ascii=False), "sample-price",
                     json.dumps({"contract": True})))
        except Exception:
            rmtree(output, ignore_errors=True)
            raise
    return research.task(key)
