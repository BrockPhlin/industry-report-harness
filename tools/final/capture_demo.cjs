const {chromium}=require('playwright'), fs=require('fs'), {execFileSync:run}=require('child_process'), path=require('path');
// From the repository root: start a clean demo.py on 8942, then run this script on macOS.
// The captions and cursor follow actual browser interactions; narration uses the local system voice.
const scenes=[
  [
    "接手一份光伏研究",
    "同事留下一份核对过的旧稿。明天要交一页简报，里面的数字能直接用吗？"
  ],
  [
    "先看上次商定的研究范围",
    "上次问的是组件便宜了吗。聊了两轮，才定下看哪种组件、哪个地区、哪几年。"
  ],
  [
    "查清每瓦七毛是哪一列",
    "点开二零二四年的第五条引用。原表有三列价格，最后一列才是典型价，每瓦七毛。"
  ],
  [
    "改选逐月走势",
    "如果改选逐月走势呢？这三张年表里没有逐月报价，生成按钮就点不了。"
  ],
  [
    "确认范围后生成简报",
    "改回年度价格，选典型价，保留三年。确认后，电脑直接用旧稿里的数据生成简报。"
  ],
  [
    "从三张年表算出两段价差",
    "左边是三年的典型价。右边是程序算出的变化，每瓦先降了三毛，再降了一分。"
  ],
  [
    "旧稿 E5 和新稿 E2 用的是同一条价格",
    "对照两份稿子，九个价格里沿用了三个。二零二四年的引用编号变了，原表位置、价格列和数值都没变。"
  ],
  [
    "试算一分钱会影响哪两段",
    "假设二零二四年每瓦多一分钱。前一段少降一分，后一段多降一分。关掉试算，原稿和简报都没改。"
  ],
  [
    "核对来源，确认导出",
    "逐项核对价格和出处。点击确认，才能下载正式稿。两份稿子的对照记录也能一起交接。"
  ],
  [
    "下一位接手人从哪里查起",
    "这就是导出的一页简报。三个价格都标了出处，下一位同事可以直接查回当时用的那张表。"
  ]
];
const base=fs.mkdtempSync('.build/filming-'), OUT=base+'/demo';
console.log(base);
const stamp=JSON.parse(fs.readFileSync('presentations/03-final/evidence/tests/observations.json')).candidate_commit.slice(0,7);
const hash=run(process.env.QA_PYTHON||'python3',['-B','-S','-c','from tools.final.verify_delivery import source_stamp;print(source_stamp())']).toString().trim();
if (hash !== JSON.parse(fs.readFileSync('presentations/03-final/evidence/tests/observations.json')).code_sha256) throw Error('脚本与应用验收版本不匹配');
fs.mkdirSync(base,{recursive:true}); fs.mkdirSync(OUT,{recursive:true});
const durations=[], tl=[], sound=[];
function speech() {
for(const [i,[title,words]] of scenes.entries()){
  const a=base+'/'+i+'.aiff', w=base+'/'+i+'.wav';
  run('say',['-v','Tingting','-r','230','-o',a,words]);
  const duration=Math.ceil((Number(run('ffprobe',['-v','error','-show_entries','format=duration','-of','csv=p=0',a]))+.92)*25)/25;
  run('ffmpeg',['-v','error','-y','-i',a,'-af','adelay=260,apad','-t',duration.toString(),'-ar','44100','-ac','1',w]);
  durations.push(duration); sound.push("file '"+i+".wav'");
}
fs.writeFileSync(base+'/audio.txt',sound.join('\n')+'\n');
console.log('duration',durations,durations.reduce((a,b)=>a+b));
}
async function film(){
speech();
const browser=await chromium.launch({executablePath:process.env.BROWSER_EXECUTABLE || undefined});
try{
const origin='http://127.0.0.1:'+Number(process.env.DEMO_PORT||8942), W=1440,H=718;
const page=await browser.newPage({viewport:{width:W,height:H},baseURL:origin,acceptDownloads:true});
page.on('pageerror',e=>{throw e;}); page.setDefaultTimeout(6500);
await page.route('**/*',route=>new URL(route.request().url()).origin===origin ? route.continue() : route.abort());
const canvas=await browser.newPage({viewport:{width:W,height:810}});
const date=run('date',['+%Y-%m-%d %H:%M %z']).toString().trim();
await canvas.setContent('<style>body{margin:0;font:21px -apple-system,"PingFang SC";background:#f2f5fa;color:#fff}#shot{width:1440px;height:718px;display:block;object-fit:contain}footer{position:relative;box-sizing:border-box;display:flex;align-items:center;height:92px;padding:0 32px;background:#07396e;border-top:4px solid #006ad0;gap:26px}#n{font-weight:600;color:#b7ddff;font-size:23px}#caption{font-size:29px;font-weight:600;letter-spacing:0.8px}aside{margin-left:auto;font-size:17px;line-height:1.55;text-align:right;color:#e0eeff}#cursor{display:none;position:absolute;border-radius:100%;height:33px;width:33px;background:#ffbf2d3d;box-shadow:0 0 0 3px #ed9001,0 0 0 5px #fffc;transform:translate(-50%,-50%)}#cursor:before{content:"";display:block;width:7px;height:7px;border-radius:100%;margin:13px;background:#c66000}#meter{height:4px;position:absolute;top:-4px;left:0;background:#77d5ff}</style><img id="shot"><div id="cursor"></div><footer><b id="n"></b><div id="caption"></div><aside>第 11 组　光伏研究室　·　离线实录　'+stamp+'<br>'+date+'　·　合成旁白</aside><div id="meter"></div></footer>');
let num=0, picture, previous=[null,null],scene=0,frames=[],duration=0;
const byName=name=>page.getByRole("button",{name,exact:true}), dismiss=page.locator("#dismiss"), archive=page.locator(".home-sample a");
async function draw(t,x,y,pressed=false){
  const id=String(num++).padStart(4,'0');
  await canvas.evaluate(({x,y,pressed})=>{
    const p=document.querySelector("#cursor");p.style.display=x===null?'none':'block';p.style.left=x+'px';p.style.top=y+'px';p.style.scale=pressed?'0.8':'1';
  },{x,y,pressed});
  await canvas.screenshot({type:'jpeg',quality:95,path:base+'/'+id+'.jpg'});
  frames.push([id,t]);duration+=t;
}
async function shot(t,override){
  await page.waitForTimeout(180);
  const bytes=override||await page.screenshot();
  await canvas.evaluate(async url=>{const p=document.querySelector("#shot");p.src=url;await p.decode()},'data:image/png;base64,'+bytes.toString("base64"));
  previous=[null,null];if(t>0)await draw(t,null,null);
}
async function focus(locator,t,click=true) {
  const el=locator.first(); await el.waitFor();
  let box=await el.boundingBox();
  if(!box || box.y<55 || box.y+box.height>H){
    await el.evaluate(e=>e.scrollIntoView({block:'center',behavior:'instant'}));await shot(.3);box=await el.boundingBox();
  }
  const x=box.x+Math.min(box.width*.8,148),y=box.y+box.height*.55;
  let [x1,y1]=previous; if(x1===null){x1=Math.max(38,x-102);y1=y+55>H?y-70:y+55;}
  for(let a=1;a<=7;a++){const p=a/7*(2-a/7);await draw(.04,x1+(x-x1)*p,y1+(y-y1)*p);}
  await draw(t,x,y);previous=[x,y];
  if(click){await draw(.12,x,y,true);await el.click();}
}
async function part(i,work){
  scene=i;frames=[];duration=0;
  await canvas.evaluate(({i,cap})=>{document.getElementById('n').textContent=String(i+1).padStart(2,'0')+' / 10';document.getElementById('caption').textContent=cap;document.querySelector('#meter').style.width=((i+1)/10*100)+'%';},{i,cap:scenes[i][0]});
  await work();
  if(duration>durations[i]-.4)console.log('long scene',i,duration,durations[i]);
  const unit=durations[i]/duration;
  for(const [id,t] of frames)tl.push("file '"+id+".jpg'\nduration "+(t*unit).toFixed(6));
  console.log(i,frames[0][0],frames.at(-1)[0]);
}
const save=async (locator,name)=>{let target=page.waitForEvent('download');await locator.click();await (await target).saveAs(OUT+'/'+name)};
await page.goto('/');await archive.waitFor();
await part(0, async()=>{await shot(4);await focus(archive,.8);await page.locator('.reader').waitFor();await shot(4)});
const thread=page.getByText('研究范围讨论',{exact:true});
await part(1,async()=>{await thread.evaluate(e=>e.scrollIntoView({block:"center"}));await shot(1.3);await focus(thread,.45);await thread.evaluate(e=>e.scrollIntoView({block:'start'}));await shot(7);await page.evaluate(()=>window.scrollTo(0,document.body.scrollHeight));await shot(3.3)});
await part(2,async()=>{await page.evaluate(()=>scrollTo(0,0));await shot(2.8);await focus(byName("2024 年典型价 0.70 元/W 的来源 [E5]"),1.4);await dismiss.waitFor();await page.locator('.source-extract img').evaluate(el=>el.decode());await shot(7.8);await dismiss.click()});
const radio=name=>page.getByRole("radio",{name,exact:true});
await part(3,async()=>{
  await shot(.9); await focus(byName("制作离线价格简报"),.65);
  await page.locator('.price-brief button:enabled').waitFor();
  await shot(1.7); await focus(radio("逐月走势"),.7);
  await page.locator(".scope-reply[data-blocked=true]").waitFor(); await shot(5.8);
});
await part(4,async()=>{
  await shot(.7);await focus(radio("年度价格"),.45);
  await page.locator('.price-brief button:enabled').waitFor();
  await shot(1.7); await focus(radio("典型价"),1.4,false);
  await focus(byName('确认并生成简报'),.65); await page.locator('#compare-revision').waitFor(); await shot(2.4);
});
await part(5,async()=>{await shot(2);await page.locator('.data-figure').first().evaluate(e=>e.scrollIntoView({block:'center'}));await shot(3.6);await focus(page.getByText('-0.30',{exact:true}),1.8,false);await focus(page.getByText('-0.01',{exact:true}),1.5,false);await draw(2.8,null,null)});
const filter=page.getByLabel("筛选对照结果");
const yr=page.locator(".revision-item").filter({has:page.locator("summary").filter({hasText:"2024 年"})});
await part(6,async()=>{await page.evaluate(()=>scrollTo(0,0));await shot(.7);await focus(page.locator('#compare-revision'),.65);await filter.waitFor();await shot(3.2);await focus(filter,.47,false);await filter.selectOption('retained');await shot(1.7);await focus(yr.locator("summary"),.65);await shot(3.4)});
await part(7,async()=>{
  await shot(1.2); const trial=yr.getByRole("checkbox"); await focus(trial,.8); await shot(5);
  await focus(trial,.52); await shot(1.4); await focus(byName("下载对照 JSON"),.5,false);
  await save(byName("下载对照 JSON"),'revision.json'); await shot(.4); await dismiss.click();
});
await part(8,async()=>{await shot(.6);await focus(byName('核对并导出 PDF'),1);await shot(2.5);await focus(byName('确认并生成 PDF'),.58);const down=page.getByRole("link",{name:"下载已核对的 PDF"});await down.waitFor();await shot(2.5);await focus(down,.8,false);await save(down,'brief.pdf');await save(page.getByRole('link',{name:'下载 Markdown'}),'brief.md');await save(page.getByRole('link',{name:'下载证据记录'}),'evidence.json');await draw(1.7,null,null)});
const approved = await page.request.get('/api/research/'+new URL(page.url()).hash.slice(1)+'/revision.json');
fs.writeFileSync(OUT+'/approved-revision.json',await approved.body());
run('pdftoppm' ,['-scale-to','1520','-singlefile','-png',OUT+'/brief.pdf',base+'/printed']);
await part(9,async()=>{
  await canvas.evaluate(()=>{const p=document.querySelector('#shot');p.style.height='auto';p.style.width='770px';p.style.margin='0 auto';p.style.boxShadow='0 0 15px #15376528';document.querySelector("footer").style.position="absolute";document.querySelector('footer').style.bottom='0';document.querySelector('footer').style.width='100%'});
  await shot(4.6,fs.readFileSync(base+'/printed.png'));await canvas.evaluate(()=>document.querySelector('#shot').style.marginTop='-208px');await draw(6.3,null,null);
});
tl.push("file '"+String(num-1).padStart(4,'0')+".jpg'");
fs.writeFileSync(base+'/frames.txt',tl.join('\n')+'\n');
console.log(page.url(),date);
const clock=(t)=>new Date(Math.round(1000*t)).toISOString().slice(11,23);
const subtitle=[],markers=[];
let start=0;
for(const [i, [name, words]] of scenes.entries()){
  const chunks=words.split(/(?<=[。，？])/u).reduce((parts,s)=>{
    if(parts.length && parts.at(-1).length+s.length<=23) parts[parts.length-1]+=s;
    else parts.push(s); return parts;
  },[]);
  let pos=0; markers.push({name,start,duration:durations[i]});
  for(const [k,chunk] of chunks.entries()){
    const a=start+pos/words.length*durations[i];pos+=chunk.length;
    const b=start+pos/words.length*durations[i];
    subtitle.push(clock(a)+' --> '+clock(b)+'\n'+chunk);
  }
  start+=durations[i];
}
fs.writeFileSync(base+'/旁白.vtt','WEBVTT\n\n'+subtitle.join('\n\n')+'\n');
fs.writeFileSync(base+'/subs.srt',subtitle.map((s,k)=>String(k+1)+'\n'+s.replace(/\.(\d{3})/g,',$1')).join('\n\n')+'\n');
fs.writeFileSync(base+'/chapters.json',JSON.stringify({date,stamp,markers,seconds:start},null,2)+'\n');
run('ffmpeg',['-v','error','-y','-f','concat','-safe','0','-i',base+'/frames.txt','-f','concat','-safe','0','-i',base+'/audio.txt',
  '-i',base+'/subs.srt','-map','0:v','-map','1:a','-map','2:s','-metadata:s:s:0','language=zho','-vf','fps=25','-c:v','libx264','-crf','15','-pix_fmt','yuv420p','-t',String(start),'-preset','fast','-c:a','aac','-b:a','144k','-c:s','mov_text','-movflags','+faststart',base+'/demo.mp4'],{stdio:'inherit'});
console.log(base, '演示已生成，核对后再替换交付件');
}finally{await browser.close();}
}
film().catch(err=>{console.error(err);process.exitCode=1});
