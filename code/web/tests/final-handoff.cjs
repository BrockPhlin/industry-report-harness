// Run against an isolated workbench. No model, network or pre-existing user data required.
const { chromium } = require("playwright");
const { createHash } = require("node:crypto");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");

const target = new URL(process.argv[2]);
assert.ok(["localhost","127.0.0.1","[::1]"].includes(target.hostname));
const directory = process.env.HANDOFF_CAPTURE;
async function exercise(browser, width) {
  const page = await browser.newPage({baseURL:target.origin, viewport:{width, height:width===390 ? 844 : 826}});
  const failures = [];
  page.on("pageerror", error=>failures.push(error.message));
  page.setDefaultTimeout(10000);
  await page.route("**/*",route=>new URL(route.request().url()).origin===target.origin ? route.continue() : route.abort());
  const archive = "/api/samples/module-prices";
  const checksum = async suffix => createHash("sha256").update(await (await page.request.get(archive + suffix)).body()).digest("hex");
  const hashes = () => Promise.all(["/pdf", "/markdown", "/evidence.json"].map(checksum));
  const before = await hashes();
  const byName = name=>page.getByRole("button",{name,exact:true});
  const capture = async label=>{
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth + 1),label+" overflow");
    if (directory) await page.screenshot({path:path.join(directory,label+"-"+width+".png")});
  };
  try {
    await page.goto("/");
    await page.locator("#model-info:enabled").waitFor({state:"attached"});
    await capture("home");
    await page.locator(".home-sample a").click();
    await page.locator(".reader").waitFor();
    await capture("sample");
    await byName("2024 年典型价 0.70 元/W 的来源 [E5]").first().click();
    assert.match(await page.locator("#dialog").innerText(),/第13页.*表6/);
    await capture("reference");
    await page.locator("#dismiss").click();
    await byName("制作离线价格简报").click();
    const go = byName("确认并生成简报");
    await page.locator(".price-brief button:enabled").waitFor();
    await page.getByRole("radio",{name:"最高价"}).check();
    assert.match(await page.locator(".price-brief").innerText(), /1.80 元\/W/);
    await page.getByRole("radio",{name:"典型价"}).check();
    const boxes=page.locator(".price-brief input[type=checkbox]");
    await boxes.first().uncheck();
    await boxes.last().uncheck();
    assert.ok(await go.isDisabled());
    await boxes.first().check();
    await boxes.last().check();
    await capture("options");
    await go.click();
    await page.locator("#compare-revision").waitFor();
    const id = new URL(page.url()).hash.slice(1);
    const route = "/api/research/"+id;
    const row = await (await page.request.get(route)).json();
    assert.equal(row.approved,false);
    assert.equal((await page.request.get(route+"/pdf")).status(),409);
    assert.deepEqual(row.evidence.map(rec=>rec.raw_series[0][1]), ["1.00","0.70","0.69"]);
    assert.equal(await page.locator(".data-figure meter").count(),3);
    await capture("brief");
    await page.locator("#compare-revision").click();
    await page.getByLabel("筛选对照结果").selectOption("retained");
    const retained = page.locator(".revision-item");
    assert.equal(await retained.count(),3);
    const pair = retained.filter({hasText:"2024 年"});
    await pair.locator("summary").click();
    const details = await pair.innerText();
    assert.match(details,/E5/);
    assert.match(details,/E2/);
    assert.match(details,/第13页/);
    assert.match(details, /0\.70 元\/W\s*E5/);
    assert.match(details, /0\.70 元\/W\s*E2/);
    assert.match(await pair.getByRole("link").first().getAttribute("href"), /#page=13/);
    assert.ok(await pair.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
    await capture("revision");
    const download = page.waitForEvent("download");
    await byName("下载对照 JSON").click();
    const comparison = JSON.parse(await fs.readFile(await (await download).path(),"utf8"));
    assert.equal(comparison.counts.removed,6);
    assert.equal(comparison.counts.retained,3);
    const attachment = await page.request.get(route + "/revision.json");
    assert.match(attachment.headers()["content-disposition"], /report-revision\.json/);
    assert.deepEqual(comparison, await attachment.json());
    await page.locator("#dismiss").click();
    await byName("核对并导出 PDF").click();
    await byName("确认并生成 PDF").click();
    const pdf = page.getByRole("link",{name:"下载已核对的 PDF"});
    await pdf.waitFor();
    await capture("approved");
    const ready = page.waitForEvent("download");
    await pdf.click();
    const content = await fs.readFile(await (await ready).path());
    assert.equal(content.subarray(0,5).toString(),"%PDF-");
    if (directory) await fs.writeFile(path.join(directory,"brief-"+width+".pdf"),content);
    await page.reload();
    await pdf.waitFor();
    await page.locator("#compare-revision").click();
    await page.getByLabel("筛选对照结果").selectOption("removed");
    assert.equal(await page.locator(".revision-item").count(),6);
    await page.getByRole("link", {name:"打开原稿"}).click();
    await byName("2024 年典型价 0.70 元/W 的来源 [E5]").first().waitFor();
    assert.equal(new URL(page.url()).hash, "#sample-price");
    assert.deepEqual(await hashes(),before);
    assert.deepEqual(failures,[]);
    console.log(JSON.stringify({width,id,retained:3,removed:6,source:"E5",current:"E2",pdfBytes:content.length}));
  } finally {await page.close();}
}

(async()=>{
  if (directory) await fs.mkdir(directory,{recursive:true});
  const browser = await chromium.launch({executablePath:process.env.BROWSER_EXECUTABLE || undefined});
  try {for (const width of [1440,390]) await exercise(browser,width);}
  finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
