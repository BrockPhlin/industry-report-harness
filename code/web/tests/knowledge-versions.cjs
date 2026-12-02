// Run with Node, Playwright and the project's Python virtual environment.
// The fixture injects a corrected observation into a temporary database only.
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {createHash} = require("node:crypto");
const {once} = require("node:events");
const path = require("node:path");
const {createInterface} = require("node:readline");
const {chromium} = require("playwright");

const root = path.resolve(__dirname,"../../..");
const fixture = `from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import signal
from report_app.service import Service
from report_app.store import Store
from report_app.solar_data import SolarLibrary
from report_app.server import make_server

def discuss(*args, scope="", outline=(), **kwargs):
    return dict(reply="沿用这次商定的年度价格范围。", scope=scope, outline=list(outline), open_questions=[])

def stop(*args):
    raise SystemExit(0)

signal.signal(signal.SIGTERM, stop)
with TemporaryDirectory() as tmp:
    store=Store(Path(tmp)/"isolated.sqlite")
    SolarLibrary(store)
    with closing(store.connect()) as db, db:
        changed=db.execute("UPDATE solar_observations SET value='0.71' WHERE year=2024 AND metric='标准晶硅组件年度典型价' AND value='0.70'").rowcount
        assert changed==1
    cfg=dict(MODEL_NAME="local-version-qa", MODEL_ENDPOINT="http://127.0.0.1:1", MODEL_API_KEY="dummy")
    with patch("report_app.long_report.discuss",discuss), make_server(Service(store,cfg),port=0) as service:
        print(service.server_port,flush=True)
        service.serve_forever()
`;

async function archiveFiles(request) {
  const result={};
  for (const name of ["markdown","evidence.json","pdf"]) {
    const response=await request.get("/api/samples/module-prices/"+name);
    assert.equal(response.status(),200);
    result[name]=createHash("sha256").update(await response.body()).digest("hex");
  }
  return result;
}

async function inspectVersions(page, value) {
  const dialog=page.getByRole("dialog");
  // The default edition can change across filters. Only actual references prove use by the parent.
  for (const filter of ["prior","all","question"]) {
    const select=dialog.getByLabel("证据范围");
    const search=dialog.getByLabel("查找证据");
    await search.fill("2024 年组件典型价");
    const response=page.waitForResponse(r=>new URL(r.url()).pathname==="/api/knowledge");
    if (await select.inputValue()===filter) await dialog.getByRole("button",{name:"搜索",exact:true}).click();
    else await select.selectOption(filter);
    await response;
    const row=dialog.locator(".knowledge-item").filter({has:page.getByRole("heading",{name:/年度典型价/})})
      .filter({has:page.locator(".knowledge-option",{hasText:"2024"})});
    const oldLabel=row.locator(".knowledge-option",{hasText:"0.70"});
    await oldLabel.waitFor();
    assert.match(await oldLabel.innerText(),/原报告所用/);
    assert.doesNotMatch(await row.locator(".knowledge-option",{hasText:"0.71"}).innerText(),/原报告所用/);
  }
  const card=dialog.locator(".knowledge-item").filter({has:page.getByRole("heading",{name:/年度典型价/})})
    .filter({has:page.locator(".knowledge-option",{hasText:"2024"})});
  const old=card.locator(".knowledge-option",{hasText:"0.70"});
  const latest=card.locator(".knowledge-option",{hasText:"0.71"});
  await old.waitFor(); await latest.waitFor();
  assert.match(await old.innerText(),/归档版本/);
  assert.match(await latest.innerText(),/当前版本/);
  const currentBox=latest.getByRole("checkbox");
  const oldBox=old.getByRole("checkbox");
  if (value==="0.71") assert.equal(await oldBox.isChecked(),true);
  const choice=value==="0.70" ? oldBox : currentBox;
  await choice.check();
  assert.equal(await (value==="0.70" ? currentBox : oldBox).isChecked(),false);
  const selected=await choice.getAttribute("value");
  await dialog.getByRole("button",{name:"使用所选证据（1）"}).click();
  await dialog.waitFor({state:"hidden"});
  return selected;
}

(async()=>{
  const app=spawn(process.env.QA_PYTHON || path.join(root,".venv/bin/python"),["-u","-c",fixture],
    {cwd:root,env:{...process.env,PYTHONPATH:path.join(root,"code")},stdio:["ignore","pipe","inherit"]});
  const exited=once(app,"exit");
  let browser;
  try {
    const stdout=createInterface({input:app.stdout});
    const [port]=await Promise.race([once(stdout,"line"),exited.then(()=>{throw new Error("临时服务启动失败");})]);
    assert.match(port,/^\d+$/);
    const baseURL="http://127.0.0.1:"+port;
    browser=await chromium.launch({executablePath:process.env.BROWSER_EXECUTABLE || undefined});
    const page=await browser.newPage({baseURL});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    const original=await archiveFiles(page.request);
    await page.goto("/#sample-price");
    await page.locator("#continue-research").click();
    const archiveVersion=await inspectVersions(page,"0.70");
    await page.locator("#prompt").fill("请用年度典型价更新中国组件价格研究。");
    await page.locator("#send").click();
    await page.locator("#confirm-writing").waitFor();
    const id=new URL(page.url()).hash.slice(1);
    const readTask=async()=> (await page.request.get("/api/research/"+id)).json();
    let task=await readTask();
    assert.equal(task.spec.parent_report_id,"sample-price");
    assert.deepEqual(task.spec.knowledge_version_ids,[archiveVersion]);
    assert.equal(task.spec.knowledge_records[0].value,"0.70");
    await page.locator(".scope-sheet").getByRole("button",{name:/查看可复用证据/}).click();
    const revisedVersion=await inspectVersions(page,"0.71");
    assert.notEqual(revisedVersion,archiveVersion);
    task=await readTask();
    assert.deepEqual(task.spec.knowledge_version_ids,[revisedVersion]);
    assert.equal(task.spec.knowledge_records[0].value,"0.71");
    await page.reload();
    await page.locator(".scope-sheet").getByText(/0\.71 元\/W/).waitFor();
    await page.goto("/#sample-price");
    await page.locator(".reader").getByRole("button",{name:"2024 年典型价 0.70 元/W 的来源 [E5]",exact:true}).first().click();
    assert.match(await page.getByRole("dialog").innerText(),/0\.70 元\/W/);
    assert.deepEqual(await archiveFiles(page.request),original);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({old:"0.70",corrected:"0.71",distinctVersions:true,explicitSwitchPersisted:true,
      archiveRef:"E5",archiveHashesUnchanged:Object.keys(original),provider:"local fixture"}));
  } finally {
    try {if(browser) await browser.close();}
    finally {if(app.exitCode===null) app.kill("SIGTERM"); await exited;}
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
