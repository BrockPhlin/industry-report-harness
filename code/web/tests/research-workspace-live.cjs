// Runs two real, paid writing jobs against a local test database. Opt in with --live.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { chromium } = require("playwright");

const [target, flag] = process.argv.slice(2);
const base = new URL(target);
assert.ok(["127.0.0.1", "localhost", "[::1]"].includes(base.hostname) && flag === "--live",
  "Pass an isolated localhost workbench URL followed by --live.");

async function read(request, route, binary = false) {
  const res = await request.get(route);
  assert.ok(res.ok(), route + " returned " + res.status());
  return binary ? res.body() : res.json();
}

async function sendTurn(page, suffix, text) {
  await page.locator("#prompt").fill(text);
  const pending = page.waitForResponse(r => r.request().method() === "POST" &&
    new URL(r.url()).pathname === suffix, {timeout:180000});
  await page.locator("#send").click();
  const response = await pending;
  const result = await response.json();
  assert.equal(response.ok(), true, JSON.stringify(result.error));
  await page.locator("#confirm-writing").waitFor();
  assert.equal(result.status, "planning");
  return result;
}

async function choose2024(page, include2023 = false) {
  const prices = page.locator(".knowledge-item").filter({has:page.getByRole("heading",{name:/年度典型价/})});
  if (include2023) {
    await prices.locator("label").filter({hasText:"2023"}).getByRole("checkbox").first().check();
  }
  const box = prices.locator("label").filter({hasText:"2024"}).getByRole("checkbox").first();
  await box.check();
  const vid = await box.inputValue();
  await page.getByRole("button", {name:/使用所选证据/}).click();
  await page.locator("#dialog").waitFor({state:"hidden"});
  return vid;
}

async function writeAndReview(page, row, version) {
  const route = "/api/research/" + row.id;
  const start = page.waitForResponse(r=>r.request().method()==="POST" &&
    new URL(r.url()).pathname===route + "/write");
  await page.locator("#confirm-writing").click();
  const accepted = await start;
  assert.equal(accepted.status(), 202, "Confirmation should start this job.");
  const deadline = Date.now() + 25*60*1000;
  let label;
  for (;;) {
    const task = await read(page.request, route);
    const progress = task.spec?.progress || task.status;
    if (progress !== label) console.log(row.id, progress);
    label = progress;
    assert.notEqual(task.status, "failed", task.error);
    if (task.status === "ready") break;
    if (Date.now() > deadline) throw Error("Writing timeout, check task " + row.id);
    await page.waitForTimeout(2000);
  }
  const record = await read(page.request, route + "/evidence.json");
  const evidence = record.evidence.find(x => x.version_id === version && x.knowledge_selected);
  assert.ok(evidence, "The chosen version must appear in the actual writing evidence.");
  assert.equal(evidence.unit, "元/W");
  assert.ok(evidence.series.some(([year,value])=> year === 2024 && Number(value) === 0.70));
  assert.match(evidence.locator,/表6/);
  const draft = await read(page.request, route + "/markdown", true);
  assert.ok(draft.toString().split("## 资料来源")[0].includes("[" + evidence.ref + "]"),
    "The generated report should cite the selected example in its body.");
  await page.getByRole("button",{name:"核对并导出 PDF"}).click();
  await page.getByRole("button",{name:"确认并生成 PDF"}).click();
  await page.locator("#continue-research").waitFor({timeout:90000});
  const [pdf, md, trace] = await Promise.all([
    read(page.request, route + "/pdf", true), read(page.request, route + "/markdown", true),
    read(page.request, route + "/evidence.json")
  ]);
  assert.equal(pdf.subarray(0,5).toString(), "%PDF-");
  assert.equal(createHash("sha256").update(md).digest("hex"), trace.markdown_sha256);
  return {id:row.id, ref:evidence.ref, version, revision:trace.markdown_sha256};
}

async function main() {
  const browser = await chromium.launch({executablePath:process.env.BROWSER_EXECUTABLE || undefined});
  const ctx = await browser.newContext({baseURL:base.origin, viewport:{width:1440,height:960}});
  try {
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", err=>errors.push(err.message));
    await page.goto("/");
    await page.locator("#tools-menu summary").click();
    await page.locator("#use-price").click();
    const first = await sendTurn(page, "/api/research",
      "比较2023至2025年中国标准晶硅组件的年度典型价，使用 IEA PVPS 年度表，按任务书写800字。");
    await page.locator("#composer-options summary").click();
    await page.locator("#knowledge-btn").click();
    const version = await choose2024(page);
    const revised = await sendTurn(page, "/api/research/"+first.id+"/plan",
      "维持年度典型价和相同年表；请明确2024年的典型价取自哪一列。");
    assert.ok(revised.spec.knowledge_version_ids.includes(version));
    const one = await writeAndReview(page, first, version);
    console.log("Completed first report", one);
    await page.setViewportSize({width:390,height:844});
    await page.locator("#continue-research").click();
    assert.equal(await choose2024(page, true), version);
    const second = await sendTurn(page, "/api/research",
      "用同一批年表给新同学写800字简报。继续比较中国标准晶硅组件三年年度典型价，说明2024年的价格口径。");
    assert.notEqual(second.id,first.id);
    assert.equal(second.spec.parent_report_id, first.id);
    assert.ok(second.spec.knowledge_version_ids.includes(version));
    const two = await writeAndReview(page, second, version);
    assert.notEqual(two.ref, one.ref, "Report-local citations may change while the evidence version stays the same.");
    assert.equal((await read(ctx.request, "/api/research/"+first.id+"/evidence.json")).markdown_sha256, one.revision);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1));
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({first:one, second:two}));
  } finally { await ctx.close(); await browser.close(); }
}

main().catch(e=>{console.error(e);process.exitCode=1;});
