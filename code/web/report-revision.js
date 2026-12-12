"use strict";

const revisionLabels = {
  changed: "数值修订", updated: "仅版本变化", unverified: "待核对",
  retained: "沿用", added: "本稿新增", removed: "本稿未引用"
};

function revisionValues(points, side) {
  const cell = element("span", undefined, "revision-values");
  cell.append(element("small", side));
  if (!points.length) cell.append(element("span", "未引用"));
  for (const point of points) {
    const value = element("span", point.value + " " + (point.unit || ""));
    value.append(element("b", point.refs.join("、")));
    cell.append(value);
  }
  return cell;
}

function revisionItem(item) {
  const row = element("details", undefined, "revision-item");
  row.dataset.status = item.status;
  const toggle = element("summary");
  const description = element("span", undefined, "revision-name");
  const region = item.region === "China" ? "中国" : item.region;
  description.append(element("strong", item.year + " 年 · " + (item.metric || "指标待核对")),
    element("small", [region, item.publisher].filter(Boolean).join(" · ")));
  toggle.append(description, revisionValues(item.before, "原稿"), revisionValues(item.after, "本稿"),
    element("span", revisionLabels[item.status], "revision-status"));
  row.append(toggle);
  const detail = element("div", undefined, "revision-details");
  if (item.status === "updated") detail.append(element("p", "两稿原值相等，来源指纹、原表位置或记录精度有变化。"));
  if (item.status === "unverified") detail.append(element("p", "缺少可还原的原值，或同一稿引用了多个版本。请回原表核对。"));
  const sources = item.status === "retained"
    ? [["原稿 " + item.before[0].refs.join("、") + " → 本稿", item.after]]
    : [["原稿", item.before], ["本稿", item.after]];
  for (const [side, points] of sources) {
    for (const point of points) {
      const source = element("div", undefined, "revision-source");
      source.append(element("strong", side + " " + point.refs.join("、")), element("span", point.title || point.publisher));
      source.append(element("div", point.locator || "原文位置缺失"));
      for (const anchor of evidenceSourceLinks(point)) {
        if (anchor.tagName === "A" && /^https?:\/\//i.test(anchor.getAttribute("href"))) source.append(anchor);
      }
      if (point.digest) source.append(element("small", "来源指纹 " + point.digest.slice(0,12)));
      detail.append(source);
    }
  }
  row.append(detail);
  row.ontoggle = () => {
    if (!row.open || !row.isConnected) return;
    const area = row.parentElement;
    const bounds = area.getBoundingClientRect();
    const entry = row.getBoundingClientRect();
    if (entry.bottom > bounds.bottom) {
      area.scrollTop += Math.min(entry.top - bounds.top, entry.bottom - bounds.bottom);
    }
  };
  return row;
}

function displayRevision(panel, comparison) {
  const {parent, current, counts, items} = comparison;
  const origin = element("a", "打开原稿");
  origin.href = "#" + parent.id;
  origin.title = parent.title;
  const download = button("下载对照 JSON", () => {
    // A draft can be edited in another tab. Download exactly what is on screen.
    const url = URL.createObjectURL(new Blob([JSON.stringify(comparison, null, 2)], {type:"application/json"}));
    const file = element("a");
    file.href = url;
    file.download = "report-revision.json";
    file.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, "link");
  const toolbar = element("div", undefined, "revision-toolbar");
  const filter = element("select");
  filter.setAttribute("aria-label", "筛选对照结果");
  filter.add(new Option("全部数据（" + items.length + "）", ""));
  const summary = [];
  for (const [status, label] of Object.entries(revisionLabels)) {
    if (!counts[status]) continue;
    summary.push(label + " " + counts[status] + " 条");
    filter.add(new Option(label + "（" + counts[status] + "）", status));
  }
  if (items.length) toolbar.append(filter);
  toolbar.append(origin, download);
  const list = element("div", undefined, "revision-list");
  filter.onchange = () => {
    const visible = items.filter(item => !filter.value || item.status === filter.value);
    list.replaceChildren(...visible.map(revisionItem));
    list.scrollTop = 0;
  };
  const note = current.approved ? "已确认稿" : "当前草稿";
  panel.replaceChildren(element("p", summary.join("，") || "两份报告没有可对照的数值。", "revision-summary"),
    element("p", note + "与原稿按来源、地区、指标、年份和单位对应。展开一行可查看原表和两稿的引用编号。", "caption"),
    toolbar, list);
  filter.onchange();
}

async function openReportRevision(row) {
  const panel = element("section", undefined, "report-revision");
  const status = element("p", "正在核对两份报告引用的数值…");
  status.setAttribute("role", "status");
  panel.append(status);
  dialog("与原稿对照", panel);
  try {
    const comparison = await requestJSON(exportBase(row) + "/revision");
    if (!panel.isConnected || !$("dialog").open) return;
    if (row.revision && row.revision !== comparison.current.revision) {
      throw new Error("正文已更新，请重新打开本稿再对照。");
    }
    displayRevision(panel, comparison);
  } catch (error) {
    status.textContent = error.message;
  }
}
