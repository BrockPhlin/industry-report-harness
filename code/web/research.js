"use strict";

const $ = id => document.getElementById(id);
const state = {settings: null, row: null, version: 0, timer: null, busy: false, scope: "", target: null, style: "research", outline: [], source_groups: [], reference_ids: [], comparisonId: null, sampleScope: null, parentReport: null, knowledgeVersions: [], beforePreset: null};
function element(tag, text, style) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (style) el.className = style;
  return el;
}
function button(text, fn, style) {
  const el = element("button", text, style);
  el.type = "button";
  el.onclick = fn;
  return el;
}
function link(text, url) {
  const el = element("a", text);
  el.href = url;
  el.target = "_blank";
  el.rel = "noopener noreferrer";
  return el;
}
async function requestJSON(path, data) {
  let response;
  try {
    response = await fetch(path, data === undefined ? {} :
      {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
  } catch {
    throw new Error("暂时连不上工作台，请检查本机服务是否仍在运行。");
  }
  const result = await response.json();
  if (!response.ok) {
    const err = new Error(result.error?.message || "请求失败，请重试。");
    err.code = result.error?.code;
    throw err;
  }
  return result;
}
function api(path, data) { return requestJSON("/api/research" + path, data); }
function notice(text) { $("notice").textContent = text; }
function dialog(title, ...children) {
  $("composer-options").open = false;
  $("dialog-title").textContent = title;
  $("dialog-body").replaceChildren(...children);
  $("dialog").showModal();
}
$("dismiss").onclick = () => $("dialog").close();
$("offline-brief").onclick = priceBriefDialog;
$("dialog").onclick = e => { if (e.target === $("dialog")) $("dialog").close(); };
function nav(show) {
  document.body.classList.toggle("nav-open", show);
  $("menu").setAttribute("aria-expanded", String(show));
  $("shade").hidden = !show;
  document.querySelector("main").inert = show;

}
const smallNav = matchMedia("(max-width:760px)");
$("menu").onclick = () => {nav(true); $("close-nav").focus();};
function closeNavigation() {
  const wasOpen = document.body.classList.contains("nav-open");
  nav(false);
  if (wasOpen) $("menu").focus();
}
$("shade").onclick = $("close-nav").onclick = closeNavigation;
smallNav.addEventListener("change", closeNavigation);
document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("dialog").open) closeNavigation(); });
function focusLabel() {
  $("focus-btn").textContent = state.target ? "约 " + state.target + " 字" : "范围与篇幅";
}
$("focus-btn").onclick = () => {
  const scope = element("textarea");
  scope.rows = 3;
  scope.maxLength = 1800;
  scope.placeholder = "例如：写给省级能源部门，关注分布式和集中式的差异";
  scope.value = state.scope;
  const outline = element("textarea");
  outline.rows = 3;
  outline.placeholder = "每行一章；留空则由模型拟定";
  outline.value = state.outline.join("\n");
  const count = element("input");
  Object.assign(count, {type:"number", min:800, max:10000, step:1, placeholder:"默认 3600，亦可在指令中指定", value:state.target || ""});
  const style = element("select");
  for (const [v,profile] of Object.entries(state.settings.styles)) {
    const option = element("option",profile.name);
    option.value = v;
    style.append(option);
  }
  style.value = state.style;
  const sources = element("details",undefined,"source-options");
  sources.append(element("summary","限定资料来源"));
  const sourceChoices = new Map();
  for (const [code,label] of Object.entries(state.settings.source_groups || {})) {
    const option = element("label",undefined,"source-option");
    const checkbox = element("input");
    checkbox.type = "checkbox";
    checkbox.checked = state.source_groups.includes(code);
    sourceChoices.set(code,checkbox);
    option.append(checkbox,label);
    sources.append(option);
  }
  sources.open = state.source_groups.length > 0;
  sources.append(element("p","留空时按问题自动选取。勾选后仅从所选来源取数。","caption"));
  function field(label, input) {
    const l = element("label",label,"scope-field");
    l.append(input);
    return l;
  }
  const message = element("p","正文支持 800 至 10000 字。参考报告提供篇章结构，统计数字来自本次检索。");
  const reference = element("p");
  const showReference = () => {
    const profile = state.settings.styles[style.value];
    reference.replaceChildren("版式参考 · ", profile.url ? link(profile.source,profile.url) : profile.source, " · "+profile.locator);
  };
  style.onchange = showReference;
  showReference();
  const apply = button("保存", async () => {
    if (!count.checkValidity()) { count.reportValidity(); return; }
    const titles = outline.value.split("\n").map(t => t.trim()).filter(Boolean);
    if (titles.length > 12 || new Set(titles).size !== titles.length || titles.some(t=>t.length>100)) {
      message.textContent = "请填写不超过12个不同的简短章名。"; return;
    }
    const changes = {scope:scope.value.trim(), target:count.value ? Number(count.value) : null,
      style:style.value, outline:titles,
      source_groups:[...sourceChoices].filter(([,checkbox]) => checkbox.checked).map(([code]) => code)};
    if (state.row?.status === "planning") {
      apply.disabled = true;
      try {
        const row = await api("/"+state.row.id+"/scope",{...changes,target:changes.target || state.row.spec.target,scope_revision:state.row.spec.scope_revision});
        render(row);
      } catch(err) { message.textContent = err.message; return; }
      finally { apply.disabled = false; }
    } else Object.assign(state, changes);
    focusLabel();
    $("dialog").close();
  },"action");
  dialog("范围与篇幅",field("读者、地区、年份及研究重点",scope),field("目标正文字数",count),field("自定提纲（可选）",outline),
    field("写作结构",style),reference,sources,message,apply);
};
$("sources").onclick = () => openLibrary();
$("knowledge-library").onclick = () => {nav(false); openKnowledge({browse:true});};
$("knowledge-btn").onclick = () => openKnowledge();
$("composer-options").addEventListener("click", e => {
  if (e.target.tagName === "BUTTON") $("composer-options").open = false;
});
$("setup-model").onclick = () => $("model-info").click();
$("run-example").onclick = () => {
  if (!state.settings || state.busy) return;
  fresh();
  action("", {question:"2024 年中国光伏产业简报",mode:"fixture",focus:state.settings.sections});
};
$("references-btn").onclick = () => openLibrary();
$("use-price").onclick = async () => {
  const version = state.version;
  $("use-price").disabled = true;
  try {
    const preset = await priceScope();
    if (version !== state.version || state.busy) return;
    if (state.row) fresh();
    else nav(false);
    state.beforePreset ||= {
      question:$("prompt").value,scope:state.scope,target:state.target,style:state.style,outline:state.outline,
      source_groups:state.source_groups,reference_ids:state.reference_ids,comparisonId:state.comparisonId,
      parentReport:state.parentReport,knowledgeVersions:state.knowledgeVersions
    };
    state.parentReport=null; state.knowledgeVersions=[];
    state.scope = preset.scope;
    state.target = preset.target;
    state.style = preset.style;
    state.outline = [...preset.outline];
    state.source_groups = [...preset.source_groups];
    state.reference_ids = [...preset.reference_ids];
    state.comparisonId = null;
    $("prompt").value = preset.question;
    focusLabel();
    controls();
    $("prompt").focus();
  } catch (err) { notice(err.message); }
  finally { controls(); }
};
$("undo-price").onclick = () => {
  const prior=state.beforePreset, preset=state.sampleScope;
  if (!prior || !preset) return;
  for (const field of ["scope","target","style","outline","source_groups","reference_ids"]) {
    if (JSON.stringify(state[field])===JSON.stringify(preset[field])) state[field]=prior[field];
  }
  if (!state.comparisonId) state.comparisonId=prior.comparisonId;
  if (!state.knowledgeVersions.length) state.knowledgeVersions=prior.knowledgeVersions;
  if (!state.parentReport) state.parentReport=prior.parentReport;
  if ($("prompt").value===preset.question) $("prompt").value=prior.question;
  state.beforePreset=null;
  controls(); focusLabel(); $("prompt").focus();
};
async function priceScope() {
  state.sampleScope ||= await requestJSON("/api/samples/module-prices/scope");
  return state.sampleScope;
}
async function matchesSample(row) {
  const preset = await priceScope();
  const spec = row.spec;
  if (!spec || spec.comparison_id || spec.parent_report_id || spec.knowledge_version_ids?.length || row.question !== preset.question ||
      ["scope","style","target","workflow"].some(key=>spec[key] !== preset[key]) ||
      ["outline","source_groups","reference_ids"].some(key=>
        JSON.stringify(spec[key] || []) !== JSON.stringify(preset[key]))) return false;
  // Additional messages also go to the writer. An unfamiliar instruction may change the conditions.
  const turns = spec.turns || [];
  if (turns.length <= 1) return true;
  const archive = await requestJSON("/api/samples/module-prices");
  const archivedTurns = archive.spec.turns || [];
  return turns.length === archivedTurns.length && turns.every((turn,i)=>turn.question === archivedTurns[i].question);
}
$("model-info").onclick = () => {
  const model = state.settings.model;
  dialog("模型连接", element("p", model ? "服务端已配置 " + model + "。讨论并确认研究范围后即可开始写作。" :
    "服务端尚未配置模型。请在 code/.env 设置 MODEL_ENDPOINT、MODEL_NAME 和 MODEL_API_KEY 后重启服务。"),
    element("p", "离线样例使用两份固定资料。"));
};
function controls() {
  const row = state.row;
  const model = Boolean(state.settings?.model);
  $("model-info").disabled = !state.settings;
  const planning = row?.status === "planning";
  const readyToAsk = row && !row.archived && row.kind !== "comparison" && row.status === "ready" && row.mode === "live" && model;
  const attached = !row && Boolean(state.comparisonId);
  $("attached-comparison").hidden = !attached;
  if (attached) $("attached-link").href = "#" + state.comparisonId;
  $("run-example").disabled = !state.settings || state.busy;
  if (!state.busy) $("run-example").textContent="生成固定资料简报";
  $("use-price").disabled = !model || state.busy;
  $("composer").hidden = Boolean(row && !readyToAsk && !planning);
  $("offline-info").hidden = model || !state.settings || Boolean(row && !planning);
  $("input-area").hidden = $("composer").hidden && $("offline-info").hidden;
  $("composer-options").hidden = Boolean(row && !planning);
  $("focus-btn").disabled = !state.settings || state.busy;
  $("references-btn").disabled = !state.settings || state.busy;
  $("knowledge-btn").disabled = !state.settings || state.busy;
  $("references-btn").textContent = state.reference_ids.length ? "参考报告 · " + state.reference_ids.length : "参考报告";
  $("knowledge-btn").textContent = state.knowledgeVersions.length ? "已选证据 · " + state.knowledgeVersions.length : "选择证据";
  $("undo-price").hidden = !state.beforePreset || Boolean(row);
  $("continuation-info").hidden = !state.parentReport || Boolean(row);
  $("continuation-info").textContent = state.parentReport ? "沿用上次研究 · " + state.parentReport.title : "";
  $("send").textContent = planning ? "补充要求" : row ? "追问" : "开始讨论";
  $("send").setAttribute("aria-label",$("send").textContent+"，发送问题");
  $("send").title = planning ? "补充要求" : row ? "发送追问" : "发送研究问题";
  $("prompt").placeholder = planning ? "补充你想看的地区、时间或问题…" : row ? "就这份报告继续提问…" : "输入研究问题，也可以指定年份、读者和篇幅…";
  $("send").disabled = state.busy || !model;
  $("prompt").disabled = state.busy;
  const confirm = $("confirm-writing");
  if (confirm) confirm.disabled = state.busy || !model;
}
async function historyList() {
  const rows = await api("");
  const items = rows.map(r => {
    const item = button(r.question, () => select(r.id), r.id === state.row?.id ? "current" : "");
    item.title = r.question;
    item.dataset.key = r.id;
    return item;
  });
  $("history").replaceChildren(...(items.length ? items : [element("p", "还没有研究记录")]));

}
function fresh() {
  ++state.version;
  clearTimeout(state.timer);
  state.row = null;
  state.busy = false;
  state.scope = ""; state.target = null; state.style = "research"; state.outline = [];
  state.source_groups = [];
  state.reference_ids = [];
  state.comparisonId = null;
  state.parentReport = null;
  state.knowledgeVersions = [];
  state.beforePreset = null;
  $("composer-options").open = false;
  window.history.replaceState(null, "", location.pathname);
  focusLabel();
  nav(false);
  notice("");
  $("breadcrumb").textContent = "研究工作台";
  $("canvas").classList.remove("thread", "reading");
  $("conversation").hidden = true;
  $("prompt").value = "";
  controls();
  window.scrollTo(0,0);
  historyList().catch(e => notice(e.message));
}
$("new").onclick = () => {fresh(); $("prompt").focus();};
$("detach").onclick = () => { state.comparisonId = null; controls(); $("prompt").focus(); };
$("compare").onclick = () => openComparison();
function showFixtureSource(source, metricLine) {
  const section = element("div", undefined, "source-sheet");
  section.append(element("p", source.title, "source-title"), element("p", source.publisher, "caption"));
  const rows = (state.row?.markdown || "").split("\n").filter(line =>
    line.startsWith("- ") && line.includes("[" + source.id + "]"));
  if (rows.length) {
    section.append(element("h3","本次简报引用的指标"));
    for (const line of rows) section.append(element("p",line.slice(2).replace("[" + source.id + "]","").trim(),"cited-value"));
  }
  section.append(element("h3","原文位置"), element("p", source.locator), link("打开发布方原文 ↗", source.url));
  if (metricLine) {
    metricLine.classList.add("checking");
    $("dialog").addEventListener("close", () => metricLine.classList.remove("checking"), {once:true});
  }
  dialog(source.id + " · 核对来源", section);
}
async function showPriceTable(area, source) {
  // Never attach a newer extract to an older observation merely because its year matches.
  if (source.publisher !== "IEA PVPS" || source.region !== "China" || source.unit !== "元/W" ||
      source.raw_series?.length !== 1) return;
  const [year, price] = source.raw_series[0];
  let tables;
  try {
    tables = await requestJSON("/api/samples/module-prices/tables");
  } catch { return; } // The archived citation is useful even when the optional extract is missing.
  if (!area.isConnected) return;
  const table = tables.find(t=>t.year === year && t.digest === source.digest &&
    t.url === (source.data_url || source.url) && source.locator?.startsWith(t.locator+" · "));
  if (!table?.columns.some(col=>col.metric === source.metric && col.value === price)) return;
  const cells = element("div", undefined, "source-prices");
  for (const {label,metric,value} of table.columns) {
    const part = element("div");
    if (source.metric === metric) part.className = "source-selected";
    part.append(element("small",label), element("b",value+" 元/W"));
    cells.append(part);
  }
  area.append(element("small", year+" 年同表摘录 · 蓝色标明本次引用的价格"), cells);
  if (year === 2024 && source.digest === "7eb8ca73b827ab6bc6ed368cb28554c29b44083d266f1aeb50b5f90dbe43942a") {
    const img = element("img");
    img.alt = "IEA PVPS 2024 年中国调查表 6 原图，从左到右为年份、最低价、最高价和典型价。";
    img.src = "/api/samples/module-prices/table-2024.png";
    img.onerror = () => img.remove();
    area.append(img);
  }
}

function showEvidence(source) {
  const meta = [source.publisher, source.fetched && "采集于 " + source.fetched.slice(0,10),
    source.digest && "快照 " + source.digest.slice(0,10)].filter(Boolean);
  const prices = element("div", undefined, "source-extract");
  dialog(source.ref+" · 数据出处", element("h3",source.title), element("p",source.locator),
    element("blockquote",source.text), prices, element("p",meta.join(" · "), "caption"), ...evidenceSourceLinks(source));
  showPriceTable(prices, source);
}
// Only body and appendix citations count. Retrieved candidates and reading references stay separate.
function citedEvidence(row) {
  const body = (row.markdown || "").split(/^## 资料来源\s*$/m)[0];
  const ids = new Set([...body.matchAll(/\[(E\d+)\]/g)].map(match => match[1]));
  return (row.evidence || []).filter(source => ids.has(source.ref));
}
function scopeSheet(row) {
  const sheet = element("section",undefined,"scope-sheet");
  const heading = element("div",undefined,"section-head");
  heading.append(element("h2","确认研究范围"), button("编辑范围",()=>$("focus-btn").click(),"link"));
  const facts = element("dl");
  for (const [name,value] of [
    ["研究要求", state.scope || "以研究问题和讨论记录为准"],
    ["取数来源",state.source_groups.map(code=>state.settings.source_groups[code] || code).join("、") || "按研究问题选取"],
    ["提纲",state.outline.join(" / ") || "根据已确认的范围拟定"],
    ["篇幅", "约 " + state.target + " 字"]
  ]) facts.append(element("dt",name),element("dd",value));
  const spec = row.spec;
  if (spec.scope_change?.before !== spec.scope_change?.after && spec.scope_change?.before) {
    facts.append(element("dt","上一次约定"),element("dd",spec.scope_change.before,"superseded-scope"));
    if (state.scope !== spec.scope_change.after) facts.append(element("dt","本次修订"),element("dd",spec.scope_change.after));
  }
  facts.append(element("dt","还缺什么"),element("dd",spec.scope_gaps?.join("；") || "目前没有记录的资料缺口。"));
  const write = button("确认范围，开始写作",()=>action("/write",{scope_revision:spec.scope_revision}),"action");
  write.id = "confirm-writing";
  write.disabled = !state.settings.model;
  const pinned=spec.knowledge_records || [];
  if (pinned.length) {
    const names=pinned.map(k=>k.year+" 年"+k.metric+" "+k.value+" "+k.unit);
    facts.append(element("dt","已选证据"),element("dd",names.join("；")));
  }
  const actions = element("div",undefined,"actions");
  actions.append(write, button("查看可复用证据" + (state.knowledgeVersions.length ? "（已选 " + state.knowledgeVersions.length + " 条）" : ""),()=>openKnowledge(),"link"));
  if (row.question===state.sampleScope?.question || row.question.includes("中国光伏组件变便宜了吗")) {
    const sample=element("a","查看组件价格样张");
    sample.href="#sample-price"; actions.append(sample);
    matchesSample(row).then(same=>{if(same) sample.textContent="打开同范围已生成报告";}).catch(()=>{});
  }
  sheet.append(heading,facts,actions);
  return sheet;
}
const wideReader = matchMedia("(min-width: 1200px)");
wideReader.addEventListener("change", () => {
  const index = document.querySelector(".reader-index");
  if (index) index.open = wideReader.matches;
});
function reportReader(row) {
  const reader = element("div",undefined,"reader");
  const index = element("details",undefined,"reader-index");
  index.open = wideReader.matches;
  index.append(element("summary","目录"));
  const paper = documentView(row.markdown);
  paper.querySelector("h2")?.remove();
  for (const h of paper.querySelectorAll("h3")) {
    h.tabIndex = -1;
    index.append(button(h.textContent, () => {h.focus({preventScroll:true});h.scrollIntoView({block:"start"});}, "index-entry"));
  }
  const refs = element("section",undefined,"reader-evidence");
  const used = citedEvidence(row);
  refs.append(element("h3","本次报告已引用"), element("p",used.length + " 条证据", "caption"));
  for (const source of used) {
    const open = button("", () => showEvidence(source),"evidence-entry");
    open.append(element("b",source.ref));
    if (source.series?.length === 1 && source.metric) {
      const [year,value] = source.series[0];
      open.append(element("span",year+" 年 · "+source.metric.replace("标准晶硅组件年度","组件")),
        element("strong",value+" "+source.unit),element("small",source.title),
        element("small",source.locator.split(" · ")[0]));
    } else {
      open.append(element("span",source.locator || source.title),element("small",source.title));
    }
    refs.append(open);
  }
  reader.append(index,paper,refs);
  return reader;
}
function citationGroup(sources, paragraph) {
  const group = element("span",undefined,"citation-group");
  const list = element("span",undefined,"citation-list");
  list.hidden = true;
  for (const source of sources) {
    list.append(button("["+source.ref+"]",()=>showEvidence(source),"cite"));
    if (source.metric?.includes("组件年度典型价") && source.series?.length === 1) {
      const [year,value] = source.series[0];
      if (paragraph.includes(String(value)) && paragraph.includes(String(year))) {
        const direct = button(year+" · "+value+" "+source.unit,()=>showEvidence(source),"price-citation");
        direct.setAttribute("aria-label",year+" 年典型价 "+value+" "+source.unit+" 的来源 ["+source.ref+"]");
        group.append(direct);
      }
    }
  }
  const toggle = button("查看本段 "+sources.length+" 条依据",()=>{
    list.hidden = !list.hidden;
    toggle.setAttribute("aria-expanded",String(!list.hidden));
    toggle.textContent = list.hidden ? "查看本段 "+sources.length+" 条依据" : "收起依据";
  },"cite-toggle");
  toggle.setAttribute("aria-expanded","false");
  group.append(toggle,list);
  return group;
}
function citedText(text, style) {
  const p = element("p", undefined, style);
  const sources = state.row?.evidence || (state.row?.mode === "fixture" ? state.settings.sources : []);
  const catalog = new Map(sources.map(s=>["["+(s.ref || s.id)+"]",s]));
  const pieces = text.split(/(\*\*[^*\n]+\*\*|(?:\[[\w-]+\][ 	]*)+)/g);
  for (const part of pieces) {
    if (part.startsWith("**") && part.endsWith("**")) {
      p.append(element("strong",part.slice(2,-2)));
      continue;
    }
    if (!part.startsWith("[")) {p.append(part); continue;}
    const tokens = part.split(/(\[[\w-]+\])/g);
    const refs = [...new Set(tokens.filter(token=>catalog.get(token)?.ref))];
    if (!style && refs.length > 2 && tokens.every(t=>!t.trim() || catalog.has(t))) {
      p.append(citationGroup(refs.map(ref=>catalog.get(ref)),text));
      continue;
    }
    for (const token of tokens) {
      const source = catalog.get(token);
      if (source?.ref) p.append(button(token,()=>showEvidence(source),"cite"));
      else if (source) p.append(button(token,()=>showFixtureSource(source),"cite"));
      else p.append(token);
    }
  }
  return p;
}
function dataFigure(chart) {
  const figure = element("figure", undefined, "data-figure");
  figure.append(element("figcaption",chart.title));
  for (const point of chart.points) {
    const bar = element("meter");
    bar.min = 0;
    bar.max = 1;
    bar.value = point.fraction;
    bar.setAttribute("aria-label",point.label+" "+point.value);
    const line = element("div");
    line.append(element("span",point.label),bar,element("span",point.value));
    figure.append(line);
  }
  figure.append(citedText("资料来源 "+chart.refs.map(r=>"["+r+"]").join(" "),"caption"));
  return figure;
}
function briefMetric(text) {
  const match = /^([^，]+)，([^：]+)：(.+?)\s+\[([\w-]+)\]$/.exec(text);
  if (!match) return citedText(text, "metric");
  const [,period,metric,value,ref] = match;
  const line = element("p", undefined, "metric fact-line");
  const label = element("span",metric,"fact-label");
  label.append(element("small",period));
  line.append(label,element("strong",value));
  const source = state.settings.sources.find(item => item.id === ref);
  if (source) {
    const cite = button("来源 [" + ref + "]", () => showFixtureSource(source, line), "fact-source");
    cite.setAttribute("aria-haspopup","dialog");
    line.append(cite);
  }
  return line;
}
function documentView(markdown) {
  const paper = element("div", undefined, "paper");
  const figures = new Map((state.row?.charts || (state.row?.chart ? [state.row.chart] : []))
    .map(chart => [chart.table_number || 1, chart]));
  let table = null;
  let tableNumber = 0;
  for (const line of markdown.split("\n").filter(Boolean)) {
    if (line.startsWith("|")) {
      if (/^\|[\s:|-]+$/.test(line)) continue;
      const first = !table;
      if (first) {
        table = element("table");
        const scroll = element("div", undefined, "paper-table");
        scroll.append(table);
        paper.append(scroll);
        tableNumber++;
      }
      const tr = element("tr");
      for (const cell of line.slice(1,-1).split("|")) {
        const field = element(first ? "th" : "td");
        field.append(...citedText(cell.trim()).childNodes);
        tr.append(field);
      }
      table.append(tr);
      continue;
    }
    if (table && figures.has(tableNumber)) paper.append(dataFigure(figures.get(tableNumber)));
    table = null;
    if (state.row?.approved && line.startsWith("运行方式")) continue;
    const citation = /^\[([^\]]+)\]\((https:\/\/[^\s)]+)\)(.*)$/.exec(line);
    if (citation) {
      const p = element("p", undefined, "meta");
      p.append(link(citation[1], citation[2]), citation[3]);
      paper.append(p);
    } else if (line.startsWith("## ")) paper.append(element("h3", line.slice(3)));
    else if (line.startsWith("# ")) paper.append(element("h2", line.slice(2)));
    else if (line.startsWith("- ")) paper.append(state.row?.mode === "fixture" ?
      briefMetric(line.slice(2)) : citedText(line.slice(2), "metric"));
    else paper.append(citedText(line, line.startsWith("运行方式") ? "meta" : ""));
  }
  if (table && figures.has(tableNumber)) paper.append(dataFigure(figures.get(tableNumber)));
  return paper;
}
function traceView(events) {
  const detail = element("details", undefined, "details");
  detail.append(element("summary", "查看逐章检索记录"));
  for (const e of events) {
    if (!["initial", "supplement"].includes(e.stage)) continue;
    const hits = e.returned.map(h => h.source + " · " + h.locator);
    detail.append(element("p", e.section + (e.stage === "initial" ? "检索" : "补查") + " · " +
      ([...new Set(hits)].join("、") || "没有命中资料")));
  }
  return detail;
}
function operationsView(operations) {
  const detail = element("details", undefined, "details");
  detail.append(element("summary","生成过程"));
  for (const step of operations) {
    const stage = step.stage === "draft" ? "写作" : step.stage === "review" ? "核查" : "";
    const parts = [stage ? stage+" · "+step.label : step.label, step.status==="interrupted" ? "中断" : "完成"];
    if (Number.isFinite(step.seconds)) {
      const seconds = Math.round(step.seconds);
      parts.push(seconds < 60 ? seconds+" 秒" : Math.floor(seconds/60)+" 分 "+seconds%60+" 秒");
    } else if (step.error_code === "worker_restart") parts.push("服务重启，未记录耗时");
    if (step.model_requests) parts.push(step.model_requests+" 次模型请求");
    if (step.reported_tokens?.total_tokens !== undefined) {
      parts.push(step.reported_tokens.total_tokens.toLocaleString()+" tokens（模型返回）");
    }
    detail.append(element("p",parts.join(" · ")));
  }
  return detail;
}
function render(row) {
  state.row = row;
  state.reference_ids = [...(row.spec?.reference_ids || [])];
  state.knowledgeVersions = [...(row.spec?.knowledge_version_ids || [])];
  state.comparisonId = null;
  $("canvas").classList.add("thread");
  $("canvas").classList.toggle("reading",row.status === "ready" && Boolean(row.spec));
  $("breadcrumb").textContent = row.question;
  const article = $("conversation");
  article.hidden = false;
  document.querySelectorAll("#history button").forEach(b => b.classList.toggle("current", b.dataset.key === row.id));
  if (row.kind === "comparison") {
    article.classList.remove("brief-sheet");
    article.replaceChildren(comparisonReport(row));
    controls();
    return;
  }
  const brief = row.mode === "fixture" && row.status === "ready";
  article.classList.toggle("brief-sheet", brief);
  article.replaceChildren();
  if (brief) {
    article.append(element("div", row.approved ? "固定资料简报　/　已确认" : "固定资料简报　/　待人工核对", "byline"));
  } else {
    const title = row.spec && row.status === "ready" ? row.markdown.match(/^# (.+)$/m)?.[1] : null;
    article.append(element("h1", title || row.question, "study-title"),element("div",
      row.mode === "live" ? (row.archived ? "已生成的归档报告 · " : "研究模型 · ") + row.model :
      "离线价格简报 · IEA PVPS 中国年度调查", "byline"));
  }
  if (row.spec?.parent_report_id && row.status !== "ready") {
    const prior=element("a","打开上次使用的报告");
    prior.href="#"+row.spec.parent_report_id;
    article.append(prior);
  }
  if (row.spec?.comparison_id) article.append(comparisonLink(row.spec.comparison_id, "查看本次研究所用的对比报告"));
  if (row.spec?.turns?.length) {
    const thread = element("details",undefined,"details");
    thread.open = row.status === "planning";
    thread.append(element("summary","研究范围讨论"));
    for (const [i,turn] of row.spec.turns.entries()) {
      if (i) thread.append(element("p",turn.question,"user"));
      thread.append(citedText(turn.answer,"answer"));
    }
    article.append(thread);
  }
  if (row.status === "planning") {
    state.scope = row.spec.scope;
    state.target = row.spec.target;
    state.style = row.spec.style;
    state.outline = row.spec.outline || [];
    state.source_groups = row.spec.source_groups || [];
    focusLabel();
    const layout = element("div",undefined,"planning-layout");
    const discussion = article.querySelector(".details");
    if (discussion) layout.append(discussion);
    layout.append(scopeSheet(row));
    article.append(layout);
  } else if (row.status === "running" && row.spec) {
    article.append(element("p",row.spec.progress || "已提交，正在准备研究任务…"));
  } else if (row.status === "running") {
    const done = row.completed || [];
    const next = row.focus.find(name => !done.includes(name));
    article.append(element("p", next ? "正在检索资料、编写「" + next + "」…" : "正在整理草稿…"),
      element("p", "已完成 " + done.length + " / " + row.focus.length + " 章", "caption"));
  } else if (row.status === "failed") {
    const retry = button("继续生成", () => action("/retry", {}), "action");
    retry.disabled = row.mode === "live" && !state.settings?.model;
    article.append(element("h3", /中断|终止/.test(row.error || "") ? "生成已中断" : "生成失败"),
      element("p", row.error || "可以从已保存的进度继续。"),retry);
    if (retry.disabled) article.append(element("p","重新连接模型后可继续此任务。","caption"));
    if (row.operations?.length) article.append(operationsView(row.operations));
    if (row.spec && state.settings?.model) article.append(button("调整范围后重写",() => {
      fresh();
      $("prompt").value = row.question;
      state.scope = row.spec.scope;
      state.target = row.spec.target;
      state.style = row.spec.style;
      state.outline = [...(row.spec.outline || [])];
      state.source_groups = [...(row.spec.source_groups || [])];
      state.reference_ids = [...(row.spec.reference_ids || [])];
      state.comparisonId = row.spec.comparison_id || null;
      focusLabel();
      controls();
    },"link"));
  } else {
    if (row.spec) {
      const info = element("details",undefined,"details");
      const target = row.spec.target ? " / 目标 "+row.spec.target+" 字" : "";
      info.append(element("summary","取数记录 · 正文 "+row.length+" 字"+target));
      for (const n of row.retrieval || []) info.append(element("p",n.source+" · "+n.result));
      article.append(info);
      if (row.operations?.length) article.append(operationsView(row.operations));
      if (row.writing_references?.length) article.append(usedReferences(row.writing_references));
      if (!row.archived) article.append(reportReview(row));
      article.append(reportReader(row));
      const download = element("a","下载 Markdown");
      download.href = exportBase(row) + "/markdown";
      const evidenceFile = element("a","下载证据记录");
      evidenceFile.href = exportBase(row) + "/evidence.json";
      const exports = element("div",undefined,"actions");
      exports.append(download,evidenceFile);
      article.append(exports);
    } else {
      const paper = documentView(row.markdown);
      article.append(paper,traceView(row.events));
      if (brief) {
        const reading = element("p", "点数字下方的「来源」，可核对发布机构和原文位置。", "brief-reading");
        const firstSection = paper.querySelector("h3");
        if (firstSection) paper.insertBefore(reading, firstSection);
      }
    }
    const actions = element("div", undefined, "actions");
    if (row.archived) actions.append(button("制作离线价格简报", priceBriefDialog, "secondary-action"));
    if (row.spec?.parent_report_id) {
      const compare = button("与原稿对照", () => openReportRevision(row), "secondary-action");
      compare.id = "compare-revision";
      compare.setAttribute("aria-haspopup", "dialog");
      actions.append(compare);
    }
    if (brief) {
      const md = element("a","下载 Markdown");
      md.href = exportBase(row) + "/markdown";
      actions.append(md);
    }
    if (row.spec && !row.approved && !row.archived) actions.append(button("润色草稿", () => {
      const editor = element("textarea");
      editor.className = "draft-editor";
      editor.rows = 16;
      editor.value = row.markdown;
      editor.setAttribute("aria-label","Markdown 草稿");
      const warning = element("p","可修改正文措辞。请保留段落、数字、单位和引用，原稿会保存在本机。");
      const save = button("保存润色稿", async () => {
        save.disabled = true;
        try {
          const latest = await api("/"+row.id+"/edit",{markdown:editor.value,revision:row.revision});
          $("dialog").close();
          render(latest);
        } catch(err) { warning.textContent = err.message; }
        finally { save.disabled = false; }
      },"action");
      dialog("润色 Markdown 草稿",warning,editor,save);
    },"link"));
    if (row.approved) {
      const download = element("a", "下载已核对的 PDF", "action");
      download.href = exportBase(row) + "/pdf";
      actions.append(download);
      if (row.archived || (row.kind !== "comparison" && row.spec)) {
        const again = button("接着研究",()=>continueResearch(row),"secondary-action");
        again.id = "continue-research";
        actions.append(again);
      }
    } else if (!row.archived) actions.append(button("核对并导出 PDF", () => dialog("已核对这份草稿？",
      element("p", "请检查报告中的指标、单位及出处。确认后将保存本次核对件。"),
      button("确认并生成 PDF", () => { $("dialog").close(); action("/approve", {confirm: true}); }, "action")), "action"));
    if (brief) article.querySelector(".paper h2").after(actions);
    else if (row.spec) {
      const exports = article.querySelector(".reader").nextElementSibling;
      exports.prepend(...actions.children);
      const reader = article.querySelector(".reader");
      const metadata = [...article.children].filter(el => el.tagName === "DETAILS");
      reader.before(exports);
      article.append(...metadata);
    } else article.append(actions);
    for (const turn of row.answers || []) article.append(element("div", turn.question, "user"),
      element("div", "模型答复 · 据本次草稿", "byline"), citedText(turn.answer, "answer"));
  }
  controls();
}
function exportBase(row) {
  return row.archived ? "/api/samples/module-prices" : "/api/research/" + row.id;
}
function watch(row, version) {
  clearTimeout(state.timer);
  if (row.status !== "running") return;
  state.timer = setTimeout(async () => {
    try {
      const next = await api("/" + row.id);
      if (version !== state.version) return;
      notice("");
      render(next);
      watch(next, version);
    } catch (err) {
      if (version === state.version) { notice(err.message); watch(row, version); }
    }
  }, 1000);
}
async function select(key) {
  const version = ++state.version;
  clearTimeout(state.timer);
  nav(false);
  state.busy = false;
  notice("");
  try {
    const row = key === "sample-price" ? await requestJSON("/api/samples/module-prices") : await api("/" + key);
    if (version !== state.version) return;
    window.history.replaceState(null, "", "#" + key);
    $("prompt").value = "";
    render(row);
    window.scrollTo(0, 0);
    watch(row, version);
  } catch (err) { if (version === state.version) notice(err.message); }
}
async function action(suffix, body) {
  if (state.busy) return;
  const version = state.version;
  const key = state.row?.id;
  state.busy = true;
  controls();
  if (body.mode === "fixture") $("run-example").textContent = "正在生成简报…";
  notice(body.mode === "fixture" ? "正在读取固定资料，按章编写简报…" : suffix === "/approve" ?
    "正在保存核对件并生成 PDF…" : suffix === "/ask" ? "模型正在阅读草稿并答复…" :
    suffix === "/plan" || body.workflow === "discuss" ? "正在梳理你的研究需求…" : "正在提交…");
  try {
    const row = await api((key ? "/" + key : "") + suffix, body);
    if (version !== state.version) { await historyList(); return; }
    $("prompt").value = "";
    notice("");
    window.history.replaceState(null, "", "#" + row.id);
    render(row);
    watch(row, version);
    await historyList();
    if (suffix === "/ask") $("input-area").scrollIntoView({block:"end"});
  } catch (err) {
    if (version === state.version) {
      notice(err.message);
      if (err.code === "scope_revision_conflict") {
        const refresh = button("重新读取任务书", async () => {
          try {
            const latest = await api("/"+key);
            if(version===state.version) {render(latest);notice("");}
          } catch(e) {notice(e.message);}
        },"link");
        $("notice").append(" ",refresh);
      }
    }
  }
  finally {
    if (body.mode === "fixture") {
      const arrow = element("span","→");
      arrow.setAttribute("aria-hidden","true");
      $("run-example").replaceChildren("生成示例简报 ",arrow);
    }
    if (version === state.version) { state.busy = false; controls(); }
  }
}
$("composer").onsubmit = e => {
  e.preventDefault();
  const question = $("prompt").value.trim();
  if (!question) { notice("请写下研究问题。"); return; }
  if (!state.settings?.model) {notice("请先连接写作模型，或打开下方的离线样稿。"); return;}
  if (state.row?.status === "planning") action("/plan",{question,target:null,scope_revision:state.row.spec.scope_revision});
  else if (state.row) action("/ask", {question});
  else action("",{question, workflow:"discuss", scope:state.scope, target:state.target,
    style:state.style,outline:state.outline,source_groups:state.source_groups,reference_ids:state.reference_ids,
    knowledge_version_ids:[...state.knowledgeVersions],
    ...(state.parentReport ? {parent_report_id:state.parentReport.id} : {}),
    ...(state.comparisonId ? {comparison_id:state.comparisonId} : {})});
};
$("prompt").onkeydown = e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
    e.preventDefault(); $("composer").requestSubmit();
  }
};
async function init() {
  state.settings = await api("/settings");
  const model = state.settings.model;
  const facts=state.settings.fixture_facts || [];
  for(const key of ["pv-module-output","pv-new-capacity"]) {
    const fact=facts.find(x=>x.id===key);
    if(fact) $("fixture-facts").append(element("span",fact.metric+" "+fact.value+" "+fact.unit));
  }
  $("model-label").textContent = model || "离线示例可用";
  $("model-info").classList.toggle("live", Boolean(model));
  $("compare").disabled = false;

  const originalKey = location.hash.slice(1);
  fresh();
  if (originalKey === "sample-price" || /^[a-f0-9]{32}$/.test(originalKey)) await select(originalKey);
  else if (originalKey === "library") {
    window.history.replaceState(null, "", "#library");
    openLibrary();
  }
  window.addEventListener("hashchange", () => {
    const key = location.hash.slice(1);
    if (key === "library") {
      openLibrary();
    } else if (key === "sample-price" || /^[a-f0-9]{32}$/.test(key)) {
      if ($("dialog").open) $("dialog").close();
      select(key);
    } else if (!key) {
      if ($("dialog").open) $("dialog").close();
      fresh();
    }
  });
}
controls();
function connect() {
  init().catch(err => {
    $("model-label").textContent = "服务未连接";
    $("notice").replaceChildren(err.message + " ", button("重新连接",connect,"link"));
  });
}
connect();
