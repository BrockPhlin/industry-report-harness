// Standalone QA of an extracted release. Run with Node, Playwright and Chrome.
const {chromium}=require("playwright");
const {pathToFileURL}=require("node:url");
const path=require("node:path");
const fs=require("node:fs");
const assert=require("node:assert/strict");
const root=path.resolve(process.argv[2]);
const captures=process.env.NAV_SCREENS;
const source=JSON.parse(fs.readFileSync(path.join(root,"presentations/03-final/ppt/slides.json"),"utf8"));
const clip=JSON.parse(fs.readFileSync(path.join(root,"presentations/03-final/video/chapters.json"),"utf8"));
const local=file=>pathToFileURL(path.join(root,file)).href;
async function verify(browser,width){
  const page=await browser.newPage({viewport:{width,height:width<600?844:940}});
  const problems=[];
  page.on("pageerror",e=>problems.push(String(e)));
  page.on("requestfailed",r=>{if(r.resourceType()!=="media")problems.push([r.url().slice(0,100),r.failure()])});
  await page.route(/^https?:\/\//,route=>{problems.push("external request");return route.abort()});
  const show=async label=>{
    await page.evaluate(()=>document.fonts.ready);
    const box=await page.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
    assert.ok(box[0]<=box[1], label+" overflows "+box);
    if(captures) await page.screenshot({path:path.join(captures,label+"-"+width+".png"),fullPage:true});
  };
  page.setDefaultTimeout(6000);
  try {
    await page.goto(local("index.html"));
    await show("home");
    for(const file of await page.locator("a").evaluateAll(links=>links.map(a=>a.getAttribute("href")))){
      assert.ok(fs.statSync(path.join(root,file)).isFile(),file);
    }
    await page.locator("summary").click();
    await show("help");
    assert.equal(clip.stamp,source.software_commit);
    assert.equal(clip.markers.length,10);
    assert.ok(clip.seconds>0 && clip.seconds<=source.slides[4].seconds);
    assert.ok(!(await page.locator("body").innerText()).includes("__RECORDING__"));
    await page.waitForFunction(()=>Number.isFinite(document.querySelector("video").duration));
    assert.ok(Math.abs(await page.locator('video').evaluate(v=>v.duration)-clip.seconds)<.35);
    await page.locator("video").evaluate(v=>{v.muted=true;v.textTracks[0].mode="showing"});
    await page.waitForFunction(()=>document.querySelector("video").textTracks[0]?.cues?.length>=20);
    for(const button of await page.locator("[data-start]").all()){
      await button.click();
      const t=Number(await button.getAttribute("data-start"));
      await page.waitForFunction(x=>{const v=document.querySelector("video");return !v.paused&&v.currentTime>x+.05&&v.currentTime<x+2},t);
      assert.ok(await page.locator("video").evaluate(v=>v.textTracks[0].activeCues.length));
      await page.locator("video").evaluate(v=>v.pause());
    }
    await page.getByText("逐项查证",{exact:true}).click();
    await page.waitForURL(local("验收证据.html"));
    assert.equal(await page.locator(".case").count(),11);
    assert.equal(await page.locator(".source>div").count(),12);
    await page.locator("#TC07>summary").click();
    await page.locator("#TC07 .raw summary").click();
    assert.match(await page.locator("#TC07 pre").textContent(),/trialDeltas/);
    await show("evidence");
    await page.getByText("返回光伏研究室",{exact:true}).click();
    await page.getByText("打开计时提词页",{exact:true}).click();
    await page.waitForURL(local("演讲提词.html"));
    await show("first");
    assert.equal(await page.locator("#go option").count(),12);
    assert.ok(await page.locator("#prev").isDisabled());
    await page.locator("#start").click();
    await page.waitForFunction(()=>document.querySelector("#clock").textContent!=="07:00");
    await page.locator("#start").click();
    const left=await page.locator("#clock").textContent();
    for(const [idx,s] of source.slides.entries()){
      assert.equal(await page.locator("#topic").textContent(),s.title);
      assert.equal((await page.locator("#speech p").allTextContents()).join("\n\n"),s.speech);
      assert.equal(await page.locator("#cue").textContent(),s.cue);
      if(idx===4){
        await page.locator("#plus").click();
        await show("demo");
        await page.locator("#minus").click();
      }
      if(idx===1)await page.keyboard.press("ArrowRight");
      else await page.locator("#next").click();
    }
    assert.equal(await page.locator("#clock").textContent(),left);
    assert.ok(await page.locator("#qa").evaluate(e=>e.open));
    assert.equal(await page.locator("#qa details").count(),10);
    await page.locator("#qa details summary").first().click();
    await show("questions");
    await page.locator("#reset").click();
    assert.equal(await page.locator("#clock").textContent(),"07:00");
    await page.locator("#go").selectOption("6");
    await page.keyboard.press("ArrowLeft");
    assert.equal(await page.locator("#topic").innerText(),source.slides[5].title);
    assert.deepEqual(problems,[]);
    console.log("OK",width,"links, captions, chapters, clock, 12 speaker notes and 10 questions.");
  }finally{
    await page.close();
  }
}
(async()=>{
  if(captures)fs.mkdirSync(captures,{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.BROWSER_EXECUTABLE||undefined});
  try{await Promise.all([1440,820,390,320].map(w=>verify(browser,w)))}
  finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
