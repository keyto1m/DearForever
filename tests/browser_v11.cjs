const {chromium}=require(process.env.PW_MODULE||'playwright');
const fs=require('fs'),path=require('path'),assert=require('node:assert/strict'),{pathToFileURL}=require('url'),{execFileSync}=require('child_process');
const lab=fs.mkdtempSync(path.join(process.env.TEMP,'v11-'));
const vault=path.join(lab,'vault'), url=pathToFileURL(path.join(vault,'index.html')).href;
const py=(...args)=>execFileSync('python',['-B',...args],{encoding:'utf8',stdio:'pipe'});
const build=(name,...args)=>py('build_vault.py',path.join(lab,name+'.zip'),'-o',vault,'--chunks','3',...args);
let ctx,page,errors=[],dialogs=[];
async function open(browser='chrome',profile='first',target=url){
 ctx=await chromium.launchPersistentContext(path.join(lab,profile),{channel:browser,headless:true,acceptDownloads:true,downloadsPath:lab,args:['--disable-background-networking','--no-first-run']});
 page=ctx.pages()[0]||await ctx.newPage();
 page.setDefaultTimeout(6000);
 page.on('pageerror',e=>errors.push(e.message));
 page.on('dialog',async d=>{dialogs.push(d.message());await d.accept(d.type()==='prompt'?'paper':undefined)});
 await page.goto(target);await page.waitForSelector('#btn-import-tags',{state:'attached'});
}
const menuClick=async s=>{if(!await page.locator('#more').evaluate(e=>e.open))await page.click('#btn-more');await page.click(s);};
const state=()=>page.evaluate(()=>JSON.parse(localStorage.getItem('acv_library_v11'))?.current??null);
async function upload(data){
 const chooser=page.waitForEvent('filechooser');
 await menuClick('#btn-import-tags');
 await (await chooser).setFiles({name:'synthetic.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});
}
async function merge(data,changed=true){
 const n=dialogs.length;
 const ready=changed?page.waitForEvent('load'):null;
 await upload(data);
 if(ready)await ready;
 else for(let i=0;i<50&&dialogs.length===n;i++)await page.waitForTimeout(40);
 assert.ok(dialogs.length>n);
}
async function search(){
 await page.keyboard.press('Control+k');
 await page.fill('#sb-search','demo');
 await page.press('#sb-search','Enter');
}
(async()=>{
 py('tests/fixture_v11.py',lab);
 build('base');
 await open();
 const width=()=>page.locator('#sidebar').evaluate(el=>el.offsetWidth);
 const dragTo=async x=>{
   await page.mouse.move(await width(),340);await page.mouse.down();
   await page.mouse.move(x,340,{steps:8});await page.mouse.up();
 };
 await dragTo(493);assert.equal(await width(),493);
 await page.reload();assert.equal(await width(),493);
 await dragTo(0);assert.equal(await width(),265);
 await page.locator('#splitter').dblclick();assert.equal(await width(),366);
 await page.locator('#splitter').press('ArrowRight');assert.equal(await width(),376);
 await page.click('#btn-sb');
 await page.reload();
 assert.equal(await page.getAttribute('#btn-sb','aria-expanded'),'false');
 await page.setViewportSize({width:390,height:820});
 assert.equal(await page.locator('#splitter').isVisible(),false);
 await page.click('#btn-sb');
 assert.equal(await page.getAttribute('#btn-sb','aria-expanded'),'true');
 await page.setViewportSize({width:1280,height:820});
 await page.click('#btn-sb');
 assert.equal(await page.getAttribute('#btn-sb','aria-expanded'),'true');
 assert.equal(await width(),376);
 console.log('PASS sidebar drag, clamp, reset, keyboard and restore');
 for(const theme of ['dark','linen','pine','iris','light']){
   await page.click('#btn-more');await page.selectOption('#btn-theme',theme);
   await page.reload();
   assert.equal(await page.getAttribute('html','data-theme'),theme);
 }
 for(const [locale,label] of Object.entries({en:'Language',fr:'Langue',es:'Idioma',ja:'言語','zh-CN':'语言'})){
   await page.click('#btn-more');
   await page.selectOption('#language',locale);
   assert.equal(await page.getAttribute('#language','aria-label'),label);
   await page.reload();
   assert.equal(await page.getAttribute('html','lang'),locale);
 }
 assert.doesNotMatch(await page.innerText('#sb-meta'),/0\.0 万字/);
 console.log('PASS sidebar collapse, persistence, mobile drawer and theme');
 await page.click('.chat-item[data-id="chatgpt_one"]');
 await page.waitForSelector('[data-node-id="leaf"] .msg-act');
 await page.click('#btn-fav');await page.click('#btn-add-tag');
 await page.click('[data-node-id="leaf"] .msg-act');
 const orig=await state();
 assert.equal(orig.clips[0].nodeId,'leaf');assert.ok(orig.favs.includes('chatgpt_one'));assert.deepEqual(orig.tags.chatgpt_one,['paper']);
 const add={favs:['sample1'],tags:{one:['blue']},clips:[{chatId:'sample1',nodeId:'root',excerpt:'demo library sample1',msgIdx:0}],folderNames:{'g-p-old':'Atlas'}};
 console.log('PASS create');
 await page.evaluate(()=>{const set=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k==='acv_library_v11'){debugger;throw Error('stop');}set.call(this,k,v)}});
 const cdp=await ctx.newCDPSession(page);
 await cdp.send('Debugger.enable');
 const paused=new Promise(resolve=>cdp.once('Debugger.paused',resolve));
 await upload(add);await paused;
 await ctx.close();await open();
 assert.deepEqual(await state(),orig);console.log('PASS close at write boundary');
 await merge(add);
 const saved=await state();
 assert.equal(saved.favs.length,2);assert.equal(saved.clips.length,2);
 assert.deepEqual(saved.tags.chatgpt_one,['paper','blue']);
 await merge(add,false);await merge(add,false);assert.deepEqual(await state(),saved);
 await merge({favs:['bad'],tags:{one:123}},false);assert.deepEqual(await state(),saved);
 const both=()=>page.evaluate(()=>localStorage.getItem('acv_library_v11'));
 const stable=await both();
 assert.deepEqual(JSON.parse(stable).previous,orig);
 await page.evaluate(()=>{
   const set=Storage.prototype.setItem;
   Storage.prototype.setItem=function(k,v){
     if(k==='acv_library_v11')throw new DOMException('quota','QuotaExceededError');
     set.call(this,k,v);
   };
 });
 for(let i=0;i<3;i++){
   await menuClick('#restore-book');
   assert.match(dialogs.at(-1),/无法恢复/);
   assert.equal(await both(),stable);
 }
 await page.reload();
 await page.evaluate(()=>{
   const set=Storage.prototype.setItem;
   Storage.prototype.setItem=function(k,v){
     if(k==='acv_library_v11'){debugger;throw Error('stop');}
     set.call(this,k,v);
   };
 });
 const restoreSession=await ctx.newCDPSession(page);
 await restoreSession.send('Debugger.enable');
 const stopped=new Promise(resolve=>restoreSession.once('Debugger.paused',resolve));
 const click=menuClick('#restore-book').catch(()=>{});
 await stopped;await ctx.close();await click;await open();
 assert.equal(await both(),stable);
 console.log('PASS restore quota x3 + close before restore commit');
 for(const expect of [orig,saved]){
   await Promise.all([page.waitForEvent('load'),menuClick('#restore-book')]);
   assert.deepEqual(await state(),expect);
 }
 console.log('PASS triple import, invalid, restore');
 const download=page.waitForEvent('download');await menuClick('#btn-export-tags');
 const file=path.join(lab,'book.json');const backup=await download;assert.equal(backup.suggestedFilename(),'dearforever-bookmarks.json');await backup.saveAs(file);
 await ctx.close();
 build('next','--merge');
 const idx=path.join(vault,'_data','index.js'),data=fs.readFileSync(idx,'utf8');
 assert.throws(()=>build('short','--merge'));assert.equal(fs.readFileSync(idx,'utf8'),data);
 py('build_vault.py','-o',vault,'--reader-only');assert.equal(fs.readFileSync(idx,'utf8'),data);
 await open();assert.deepEqual(await state(),saved);
 const check=await page.evaluate(async()=>{const p=await loadChatPayload(chatMetaMap.get('chatgpt_one'));return [IDX.total_chats,resolveClipTarget(savedClips[0],p).branchIdx,p.html.includes('note.txt')]});
 assert.deepEqual(check,[157,0,true]);await page.evaluate(()=>{sidebarView='clips';renderClipsList()});
 await page.locator('.ft-card').filter({hasText:'violet keepsake'}).click();
 await page.waitForFunction(()=>activeChatId==='chatgpt_one' && activeBranchIdx===0 && document.querySelector('[data-node-id="leaf"] .msg-act.on')?.textContent.includes('已收藏'));
 assert.equal(await page.locator('[data-node-id="leaf"] .msg-act.on').first().isVisible(),true);
 assert.equal((await state()).clips[0].branchIdx,0);
 console.log('PASS incremental + branch + rollback guard + reader only');
 const shard=path.join(vault,'_data','ft_1.js');
 fs.renameSync(shard,shard+'.paused');
 await page.click('#open-finder');await page.keyboard.press('Escape');
 await page.evaluate(()=>{sidebarView='folders';renderSidebar()});
 await search();await page.waitForSelector('#ft-loading-msg button');
 fs.renameSync(shard+'.paused',shard);
 await page.click('#ft-loading-msg button');await page.waitForSelector('.ft-card');
 assert.equal(await page.locator('.ft-card').count(),157);
 console.log('PASS shard retry 157');
 await ctx.close();
 const dest=path.join(lab,'relocated');fs.mkdirSync(dest);
 fs.cpSync(path.join(vault,'_data'),path.join(dest,'_data'),{recursive:true});
 fs.copyFileSync(path.join(vault,'index.html'),path.join(dest,'index.html'));
 await open('msedge','edge',pathToFileURL(path.join(dest,'index.html')).href);
 assert.equal(await state(),null);
 await merge(JSON.parse(fs.readFileSync(file,'utf8')));assert.deepEqual(await state(),saved);
 await page.evaluate(()=>{sidebarView='clips';renderClipsList()});
 await page.locator('.ft-card').filter({hasText:'violet keepsake'}).click();
 await page.waitForFunction(()=>activeChatId==='chatgpt_one' && activeBranchIdx===0 && document.querySelector('[data-node-id="leaf"] .msg-act.on')?.textContent.includes('已收藏'));
 assert.equal(await page.locator('[data-node-id="leaf"] .msg-act.on').first().isVisible(),true);
 // Recreate a legacy two-key installation and exhaust the real origin quota.
 await page.evaluate(({orig,saved})=>{
   localStorage.setItem('acv_library_v11',JSON.stringify(saved));
   localStorage.setItem('acv_library_v11_previous',JSON.stringify(orig));
   for(let length=16777216;length>=1;length=Math.floor(length/2)){
     try{localStorage.setItem('quota-fill',(localStorage.getItem('quota-fill')||'')+'x'.repeat(length))}
     catch(e){if(e.name!=='QuotaExceededError')throw e}
   }
 },{orig,saved});
 await page.reload();
 const legacy=()=>page.evaluate(()=>[localStorage.getItem('acv_library_v11'),localStorage.getItem('acv_library_v11_previous')]);
 const pair=await legacy();
 const nAlerts=dialogs.length;
 await menuClick('#restore-book');
 for(let i=0;i<50&&dialogs.length<nAlerts+2;i++)await page.waitForTimeout(40);
 assert.match(dialogs.at(-1),/无法恢复/);
 assert.deepEqual(await legacy(),pair);
 await page.evaluate(()=>localStorage.removeItem('quota-fill'));
 await Promise.all([page.waitForEvent('load'),menuClick('#restore-book')]);
 assert.deepEqual(await state(),orig);
 assert.deepEqual(JSON.parse(await both()).previous,saved);
 console.log('PASS actual quota + two-key migration');
 assert.deepEqual(errors,[]);console.log('PASS Chrome to Edge and relocated vault');
})().catch(async e=>{if(page&&!page.isClosed())console.log(await page.evaluate(()=>[activeChatId,activeBranchIdx,document.querySelector('#chat-main').innerText.slice(0,200),document.querySelector('#chat-sub').textContent]));console.error(e.message,e.stack?.split('\n').slice(-3),errors,dialogs.slice(-2));process.exitCode=1}).finally(async()=>{if(ctx)await ctx.close()});
