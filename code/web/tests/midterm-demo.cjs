// Run against an isolated local app. A local PDF export requires Typst.
// MIDTERM_SCREENSHOTS is an optional existing directory for presentation captures.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {createHash} = require("node:crypto");
const { chromium } = require("playwright");

const url = new URL(process.argv[2]);
assert.ok(["localhost","127.0.0.1","[::1]"].includes(url.hostname));

async function verify(browser, name, width, height) {
  const context = await browser.newContext({baseURL:url.origin,viewport:{width,height},deviceScaleFactor:1,acceptDownloads:true});
  await context.route("**/*", route => new URL(route.request().url()).origin === url.origin ? route.continue() : route.abort());
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", err=>errors.push(err.message));
  async function screenshot(label) {
    if (process.env.MIDTERM_SCREENSHOTS) await page.screenshot({
      path:path.join(process.env.MIDTERM_SCREENSHOTS,label + "-" + name + ".png")});
  }
  async function noOverflow() {
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  }
  try {
    await page.goto("/");
    const menu=page.getByRole("button",{name:"打开研究菜单"});
    if(width<=760) await menu.click();
    await page.locator("#tools-menu summary").click();
    const run=page.locator("#run-example");
    await page.locator("#fixture-facts span").first().waitFor();
    const factValues=await page.locator("#fixture-facts").innerText();
    assert.match(factValues,/588 GW/); assert.match(factValues,/2.78 亿千瓦/);
    for (const loc of ["/samples/2024-full.pdf","/samples/2024-missing.pdf"]) {
      const sampleLink = page.locator('#tools-menu a[href="' + loc + '"]');
      assert.ok((await sampleLink.boundingBox()).height >= 44);
      const sample = await context.request.get(loc);
      assert.equal((await sample.body()).subarray(0,5).toString(),"%PDF-");
    }
    await page.getByRole("button",{name:"离线示例可用"}).click();
    await page.getByRole("dialog",{name:"模型连接"}).waitFor();
    await page.locator("#dismiss").click();
    if (width <= 760) await page.locator("#close-nav").click();
    assert.ok(await page.locator("#offline-info").isVisible());
    assert.ok(await page.locator("#send").isDisabled());
    await noOverflow();
    await screenshot("home");
    if(width<=760) await menu.click();
    const created = page.waitForRequest(req=>req.method()==="POST"&&new URL(req.url()).pathname==="/api/research");
    await run.click();
    const payload = (await created).postDataJSON();
    assert.equal(payload.mode,"fixture");
    assert.deepEqual(payload.focus,["制造与价格","发电新增装机"]);
    const report = page.locator(".brief-sheet");
    await report.waitFor({timeout:30000});
    const key = new URL(page.url()).hash.slice(1);
    const row = async ()=>(await (await context.request.get("/api/research/" + key)).json());
    assert.match((await row()).markdown,/588 GW/);
    assert.equal(await report.locator(".fact-line").count(),3);
    assert.ok(await page.locator("#breadcrumb").evaluate(el=>el.scrollWidth <= el.clientWidth + 1));
    for (const line of await report.locator(".fact-line").all()) {
      const value = await line.locator("strong").boundingBox();
      const control = await line.getByRole("button",{name:/来源/}).boundingBox();
      assert.ok(control.height >= (width <= 560 ? 44 : 32));
      assert.ok(control.y >= value.y + value.height - 1);
    }
    await noOverflow();
    await screenshot("brief");
    await report.getByRole("button",{name:"来源 [NEA]",exact:true}).click();
    const card = page.getByRole("dialog",{name:"NEA · 核对来源"});
    await card.waitFor();
    assert.match(await card.innerText(),/2.78 亿千瓦/);
    assert.match(await card.innerText(),/（三）光伏发电建设和运行情况/);
    assert.match(await card.getByRole("link").getAttribute("href"),/^https:\/\/www\.nea\.gov\.cn\//);
    assert.match(await report.locator(".fact-line.checking").textContent(), /2.78 亿千瓦/);
    await screenshot("source");
    await page.getByRole("button",{name:"关闭",exact:true}).click();
    await report.locator(".fact-line.checking").waitFor({state:"detached"});
    await report.getByRole("button",{name:"核对并导出 PDF"}).click();
    await page.getByRole("button",{name:"确认并生成 PDF"}).click();
    const file = report.getByRole("link",{name:"下载已核对的 PDF"});
    await file.waitFor();
    assert.equal((await row()).approved,true);
    await page.evaluate(()=>scrollTo(0,0));
    await screenshot("approved");
    const downloaded = page.waitForEvent("download");
    await file.click();
    assert.equal((await fs.readFile(await (await downloaded).path())).subarray(0,5).toString(),"%PDF-");
    await page.reload();
    await report.getByRole("link",{name:"下载已核对的 PDF"}).waitFor();
    assert.deepEqual(errors,[]);
    return {viewport:[width,height],sources:["MIIT","NEA"],metrics:3,approved:true,verifiedPDF:true};
  } finally {await context.close();}
}

// Open the shipped, read-only GLM report on a clean install and follow its real artifacts.
async function archive(browser, width) {
  const ctx = await browser.newContext({baseURL:url.origin,viewport:{width,height:900},acceptDownloads:true});
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", err=>errors.push(err.message));
  try {
    await page.goto("/");
    await page.locator('.home-sample a[href="#sample-price"]').click();
    const reader = page.locator(".reader");
    await reader.waitFor();
    await page.reload();
    await reader.waitFor();
    assert.equal(new URL(page.url()).hash,"#sample-price");
    assert.ok(await page.locator("#composer").isHidden());
    assert.equal(await page.getByRole("button",{name:"润色草稿"}).count(),0);
    assert.equal(await reader.locator(".reader-index").evaluate(el=>el.open),width >= 1200);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth + 1));
    const apiPrefix="/api/samples/module-prices";
    const entry = await (await ctx.request.get(apiPrefix)).json();
    assert.equal(entry.archived,true);
    const e=entry.evidence.find(s=>s.metric?.includes("典型价") && s.locator.includes("2024年"));
    const direct = reader.getByRole("button",{name:"2024 年典型价 0.70 元/W 的来源 ["+e.ref+"]",exact:true}).first();
    await direct.click();
    const details = page.getByRole("dialog");
    assert.match(await details.innerText(),/0\.70 元\/W/);
    assert.match(await details.innerText(),/印刷第11页/);
    assert.match(await details.getByRole("link").getAttribute("href"),/#page=13$/);
    await page.locator("#dismiss").click();
    const group = reader.locator(".citation-group").first();
    await group.getByRole("button",{name:/查看本段/}).click();
    assert.ok(await group.locator(".citation-list button").count() > 2);
    await group.getByRole("button",{name:"收起依据"}).click();
    assert.ok(await group.locator(".citation-list").isHidden());
    const files = {};
    for (const kind of ["markdown","pdf","evidence.json"]) {
      const download=page.waitForEvent("download");
      await page.locator('a[href="'+apiPrefix+'/'+kind+'"]').click();
      files[kind] = await fs.readFile(await (await download).path());
    }
    assert.equal(files.pdf.subarray(0,5).toString(),"%PDF-");
    const evidence=JSON.parse(files["evidence.json"]);
    assert.equal(createHash("sha256").update(files.markdown).digest("hex"),evidence.markdown_sha256);
    assert.deepEqual(errors,[]);
    return {width,ref:e.ref,exports:Object.keys(files)};
  } finally { await ctx.close(); }
}

// Simulate an interrupted worker and a rejected submission on the loopback app.
async function failureStates(browser) {
  const page = await browser.newPage({baseURL:url.origin});
  try {
    await page.route("**/api/research/settings", route=>route.abort(), {times:1});
    await page.goto("/");
    await page.getByRole("button",{name:"重新连接"}).click();
    await page.locator("#offline-info").waitFor();
    const key = "00000000000000000000000000000002";
    const task = {id:key,status:"failed",mode:"live",question:"中断的研究",error:"上次运行中断，可从已完成的章节继续。"};
    await page.route("**/api/research/" + key, route=>route.fulfill({json:task}));
    await page.goto("/#" + key);
    await page.getByRole("heading",{name:"生成已中断"}).waitFor();
    assert.equal(await page.getByRole("button",{name:"继续生成"}).isDisabled(),true);
    await page.getByRole("button",{name:"新建研究"}).click();
    await page.route("**/api/research",route=>route.request().method()==="POST"
      ? route.fulfill({status:503,json:{error:{message:"测试服务暂不可用"}}}) : route.continue());
    await page.locator("#tools-menu summary").click();
    const run=page.locator("#run-example");
    await run.click();
    await page.getByText("测试服务暂不可用").waitFor();
    assert.equal(await run.isEnabled(),true);
  } finally {await page.close();}
}

// Switching from the price case to another topic restores the user's own options.
async function pricePreset(browser) {
  const page = await browser.newPage({baseURL:url.origin});
  try {
    await page.route("**/api/research/settings", async route => {
      const res = await route.fetch();
      return route.fulfill({json:{...await res.json(), model:"界面测试"}});
    });
    await page.route("**/api/research",route=>route.request().method()==="POST" ?
      route.fulfill({status:409,json:{error:{message:"已记录测试请求"}}}) : route.continue());
    await page.goto("/");
    async function choosePrice() {
      if (!await page.locator("#tools-menu").evaluate(e=>e.open)) await page.locator("#tools-menu summary").click();
      await page.locator("#use-price").click();
      await page.locator("#undo-price").waitFor();
      assert.equal(await page.locator("#focus-btn").textContent(),"约 800 字");
    }
    async function submitSuggestion() {
      await page.locator("#undo-price").click();
      await page.locator("#prompt").fill("比较近五年中德太阳能发电的变化");
      const waiting = page.waitForRequest(req=>req.method()==="POST" && req.url().endsWith("/api/research"));
      await page.locator("#send").click();
      const data = (await waiting).postDataJSON();
      await page.getByText("已记录测试请求").waitFor();
      return data;
    }
    await choosePrice();
    let data = await submitSuggestion();
    assert.equal(data.target,null);
    assert.equal(data.scope,"");
    assert.deepEqual(data.outline,[]);
    assert.deepEqual(data.source_groups,[]);
    await page.locator("#composer-options summary").click();
    await page.locator("#focus-btn").click();
    await page.getByLabel("读者、地区、年份及研究重点").fill("省级调度部门");
    await page.getByLabel("目标正文字数").fill("1350");
    await page.getByRole("button",{name:"保存",exact:true}).click();
    await choosePrice();
    await page.locator("#composer-options summary").click();
    await page.locator("#focus-btn").click();
    await page.getByLabel("目标正文字数").fill("950");
    await page.getByRole("button",{name:"保存",exact:true}).click();
    data = await submitSuggestion();
    assert.equal(data.scope,"省级调度部门");
    assert.equal(data.target,950);
    assert.deepEqual(data.source_groups,[]);
    assert.equal(data.workflow,"discuss");
  } finally { await page.close(); }
}

async function recommendationScope(browser) {
  const page = await browser.newPage({baseURL:url.origin});
  try {
    const key = "00000000000000000000000000000003";
    const initial = "中国2023年组件价格";
    const updated = "中国2025年标准晶硅组件典型价";
    await page.route("**/api/research/"+key, route=>route.fulfill({json:{id:key,question:initial,
      status:"planning",spec:{scope:updated,scope_revision:2,source_groups:[],style:"research",target:800}}}));
    async function openRecommendations(expected) {
      await page.locator("#composer-options summary").click();
      const request = page.waitForRequest(r=>new URL(r.url()).pathname==="/api/knowledge");
      await page.locator("#knowledge-btn").click();
      assert.equal(new URL((await request).url()).searchParams.get("q"),expected);
      assert.equal(await page.getByLabel("证据范围").inputValue(),"question");
      await page.locator("#dismiss").click();
    }
    await page.goto("/");
    await page.locator("#prompt").fill(initial);
    await openRecommendations(initial);
    await page.goto("/#"+key);
    await page.locator("#confirm-writing").waitFor();
    await openRecommendations(updated);
  } finally {await page.close();}
}

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE || undefined});
  try {
    console.log(await verify(browser,"desktop",1440,960));
    console.log(await verify(browser,"mobile",390,844));
    await failureStates(browser);
    await recommendationScope(browser);
    await pricePreset(browser);
    for (const width of [1440,390]) console.log(await archive(browser,width));
  } finally { await browser.close(); }
})().catch(err=>{console.error(err);process.exitCode=1;});
