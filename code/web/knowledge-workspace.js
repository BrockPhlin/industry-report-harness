"use strict";

function continueResearch(row) {
  fresh();
  state.parentReport = {id:row.archived ? "sample-price" : row.id, title:row.question};
  state.scope = row.spec?.scope || "";
  state.target = row.spec?.target || null;
  state.style = row.spec?.style || "research";
  state.outline = [...(row.spec?.outline || [])];
  state.source_groups = [...(row.spec?.source_groups || [])];
  state.reference_ids = [...(row.spec?.reference_ids || [])];
  focusLabel();
  controls();
  $("prompt").placeholder = "在这份研究的基础上，你想继续了解什么？";
  $("prompt").focus();
  openKnowledge();
}

function openKnowledge({browse=false}={}) {
  const planning = state.row?.status === "planning" ? state.row : null;
  const canSelect = !browse && (planning || !state.row);
  const sourceReportId = planning ? planning.spec?.parent_report_id : state.parentReport?.id;
  const researchQuestion = planning ? planning.spec?.scope?.trim() || planning.question : $("prompt").value.trim();
  const selected = new Set(state.knowledgeVersions);
  const owner = state.version;
  const panel = element("div",undefined,"knowledge-panel");
  const form = element("form",undefined,"knowledge-search");
  const search = element("input");
  Object.assign(search,{type:"search", placeholder:"按指标、年份或发布方查找"});
  search.setAttribute("aria-label","查找证据");
  const submit = element("button","搜索","secondary-action");
  submit.type = "submit";
  form.append(search, submit);
  const filter = element("select");
  filter.setAttribute("aria-label","证据范围");
  const options = [["question","按本题推荐"],["all","全部证据"]];
  if (sourceReportId) options.unshift(["prior","原报告所用"]);
  for (const [val,label] of options) { const opt=element("option",label); opt.value=val; filter.append(opt); }
  filter.value = canSelect && sourceReportId ? "prior" : canSelect && researchQuestion ? "question" : "all";
  if(canSelect) form.append(filter);
  const list = element("div",undefined,"knowledge-results");
  list.setAttribute("aria-label","证据版本");
  const status = element("p","","caption");
  status.setAttribute("role","status");
  const selectionLabel = () => "使用所选证据（" + selected.size + "）";
  const apply = button(selectionLabel(),async () => {
    if (owner !== state.version) return;
    apply.disabled = true;
    try {
      if (planning) {
        const row = await api("/"+planning.id+"/knowledge",{version_ids:[...selected],scope_revision:planning.spec.scope_revision});
        if (owner !== state.version) return;
        render(row);
      } else state.knowledgeVersions = [...selected];
      controls();
      $("dialog").close();
      $("prompt").focus();
    } catch(err) { status.textContent=err.message; }
    finally {apply.disabled=false;}
  },"action");
  const footer = element("div",undefined,"knowledge-controls");
  if (canSelect) footer.append(apply);
  let requestNumber=0;
  async function load() {
    const seq=++requestNumber;
    const params=new URLSearchParams();
    const term = search.value.trim();
    if (term) params.set("q",term);
    else if (canSelect && filter.value==="question") params.set("q",researchQuestion);
    if (sourceReportId && canSelect && filter.value==="prior") params.set("report_id",sourceReportId);
    if (planning) params.set("task_id",planning.id);
    status.textContent="正在查找证据…";
    try {
      const result=await requestJSON("/api/knowledge?"+params);
      if (!panel.isConnected || seq!==requestNumber) return;
      const items=result.items || [];
      const cards=items.map(item=>{
        const entry=element("section",undefined,"knowledge-item");
        const heading=element("h3",item.metric || item.title);
        entry.append(heading);
        if (canSelect && item.recommendation_reason) entry.append(element("p",item.recommendation_reason,"caption"));
        const versions=item.versions?.length ? item.versions : [item];
        for (const raw of versions) {
          const version={...item,...raw};
          const id=version.version_id;
          const matching = version.compatible !== false;
          const text=element("span",undefined,"knowledge-value");
          text.append(element("strong",version.value+" "+(version.unit||"")),element("small",[version.region,version.year,version.publisher].filter(Boolean).join(" · ")));
          const line=element(canSelect ? "label" : "div",undefined,"knowledge-option");
          if (canSelect) {
            const box=element("input");
            box.type="checkbox";
            box.value=id;
            box.checked=selected.has(id);
            box.disabled=!id || (!matching && !box.checked);
            box.onchange=()=>{
              if (box.checked) {
                if (selected.size >= 24 && !versions.some(v=>selected.has(v.version_id))) {
                  box.checked=false; status.textContent="一次最多选用24条证据，请先取消一条。"; return;
                }
                for (const v of versions) if (v.version_id!==id) selected.delete(v.version_id);
                for (const other of entry.querySelectorAll("input")) if(other!==box) other.checked=false;
                selected.add(id);
              } else selected.delete(id);
              apply.textContent=selectionLabel();
            };
            line.append(box);
          }
          line.append(text);
          let versionLabel=version.is_current ? "当前版本" : version.is_archived ? "归档版本" : "历史版本";
          if (canSelect && sourceReportId && version.reports?.some(report=>report.id===sourceReportId)) versionLabel+=" · 原报告所用";
          line.append(element("small",versionLabel,"knowledge-version"));
          entry.append(line);
          const details=element("details",undefined,"knowledge-detail");
          details.append(element("summary","出处与使用记录"));
          details.append(element("p",[version.title,version.locator].filter(Boolean).join(" · ")));
          if (version.data_url || version.url) details.append(link("打开原文 ↗",version.data_url || version.url));
          for (const report of version.reports || []) {
            const a=element("a",(report.title || "研究报告")+" · "+(report.ref || "查看报告"));
            a.href="#"+report.id;
            a.onclick=()=>$("dialog").close();
            details.append(a);
          }
          if(version.digest) details.append(element("p","来源指纹 "+version.digest,"caption"));
          entry.append(details);
          if (!matching && version.reason) entry.append(element("p",version.reason,"scope-warning"));
        }
        return entry;
      });
      list.replaceChildren(...cards);
      if(result.selection_conflicts?.length) {
        const explanation=element("p",result.selection_conflicts.join("；"),"scope-warning");
        list.prepend(explanation);
      }
      status.textContent=items.length ? "找到 "+items.length+" 条知识单元"+(canSelect ? "，勾选后用于本次研究。" : "。") : "没有找到匹配的证据。";
    } catch(err) {
      if (seq===requestNumber && panel.isConnected) {list.replaceChildren(); status.textContent=err.message;}
    }
  }
  filter.onchange=load;
  form.onsubmit=e=>{e.preventDefault();load();};
  panel.append(form,status,list,footer);
  dialog(browse ? "证据库" : sourceReportId ? "选用原报告的证据" : "选择本次研究的证据",panel);
  search.focus();
  load();
}
