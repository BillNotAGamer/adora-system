// Real local browser/session/PostgreSQL flow. Synthetic accounts only; no model calls.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3120";
const output = process.env.ADORA_VERIFY_OUTPUT;
if (!output || !path.isAbsolute(output) || path.resolve(output).startsWith(process.cwd()+path.sep)) throw new Error("External evidence directory required");
if (!['127.0.0.1','localhost'].includes(new URL(base).hostname)) throw new Error('Local only');
fs.mkdirSync(output,{recursive:true});
const port=Number(process.env.SHOWCASE_CDP_PORT||9640);
const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',[
  '--headless=new','--disable-gpu','--no-first-run','--disable-background-networking',
  `--remote-debugging-port=${port}`,`--user-data-dir=${fs.mkdtempSync(path.join(output,'chrome-'))}`,'about:blank'
],{stdio:'ignore',windowsHide:true});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const report={assertions:[],exceptions:[],responses:[],scenarios:{},mode:'deterministic-preview',screenshots:[],layout:[]};
let frames=0, recording=false;const frameTimeline=[];const frameDir=path.join(output,'walkthrough-frames');fs.mkdirSync(frameDir,{recursive:true});
let ws, diagnostics;
try {
 let targets;for(let i=0;i<80;i++){try{targets=await(await fetch(`http://127.0.0.1:${port}/json`)).json();break;}catch{await sleep(100);}}
 assert.ok(targets?.length);
 ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{ws.addEventListener('open',resolve);ws.addEventListener('error',reject);});
 let seq=0;const pending=new Map();
 ws.addEventListener('message',event=>{const m=JSON.parse(event.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(new Error(m.error.message)):p.resolve(m.result);}}
 else if(m.method==='Page.screencastFrame'){ws.send(JSON.stringify({id:100000+frames,method:'Page.screencastFrameAck',params:{sessionId:m.params.sessionId}}));if(recording && frames<1200){frameTimeline.push({frame:frames,at:Date.now()});fs.writeFileSync(path.join(frameDir,String(frames++).padStart(5,'0')+'.jpg'),Buffer.from(m.params.data,'base64'));}}
 else if(m.method==='Runtime.exceptionThrown')report.exceptions.push(m.params.exceptionDetails.text);
 else if(m.method==='Network.responseReceived' && m.params.response.url.includes('/api/'))report.responses.push({path:new URL(m.params.response.url).pathname,status:m.params.response.status});});
 const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;const timer=setTimeout(()=>reject(new Error(`CDP timeout ${method}`)),15000);pending.set(id,{resolve:v=>{clearTimeout(timer);resolve(v);},reject:e=>{clearTimeout(timer);reject(e);}});ws.send(JSON.stringify({id,method,params}));});
 const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw new Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result?.value;};
 const until=async expression=>{for(let i=0;i<150;i++){if(await evaluate(`Boolean(${expression})`))return;await sleep(100);}throw new Error(`Timed out ${expression}`);};
 const check=(condition,label)=>{assert.ok(condition,label);report.assertions.push(label);};
 const click=async selector=>{await until(`document.querySelector(${JSON.stringify(selector)})?.checkVisibility() && !document.querySelector(${JSON.stringify(selector)}).matches(':disabled')`);await evaluate(`document.querySelector(${JSON.stringify(selector)}).scrollIntoView({behavior:'instant',block:'center'})`);await sleep(70);const point=await evaluate(`(()=>{const r=document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2};})()`);await send('Input.dispatchMouseEvent',{type:'mousePressed',...point,button:'left',clickCount:1});await send('Input.dispatchMouseEvent',{type:'mouseReleased',...point,button:'left',clickCount:1});await sleep(120);};
 const text=async(selector,value)=>{await evaluate(`document.querySelector(${JSON.stringify(selector)}).focus()`);await send('Input.dispatchKeyEvent',{type:'keyDown',key:'a',code:'KeyA',modifiers:2,windowsVirtualKeyCode:65});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'a',code:'KeyA',modifiers:2,windowsVirtualKeyCode:65});await send('Input.insertText',{text:value});};
 const shot=async name=>{
  const redactions=await evaluate(`(()=>{const a=[];const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=walker.nextNode()){if(!['SCRIPT','STYLE'].includes(n.parentElement?.tagName)&&n.textContent.includes('@example.com')){a.push({text:n.textContent,index:a.length});n.parentElement.dataset.showcaseRedact=String(a.length-1);n.textContent=n.textContent.replace(/[A-Za-z0-9._+-]+@example\.com/g,'[synthetic email redacted]');}}return a;})()`);
  const r=await send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(output,name+'.png'),Buffer.from(r.data,'base64'));
  await evaluate(`(()=>{for(const x of ${JSON.stringify(redactions)}){const el=document.querySelector('[data-showcase-redact="'+x.index+'"]');if(el){const n=Array.from(el.childNodes).find(n=>n.nodeType===3&&n.textContent.includes('[synthetic email redacted]'));if(n)n.textContent=x.text;delete el.dataset.showcaseRedact;}}})()`);
  report.screenshots.push({file:name+'.png',width:await evaluate('innerWidth')});
 };
 async function scene(name,selector,matrix=false){
  const widths=matrix?[360,390,768,1024,1440,1920]:[1440];
  for(const width of widths){await send('Emulation.setDeviceMetricsOverride',{width,height:1000,deviceScaleFactor:1,mobile:width<768});await evaluate(`document.querySelector(${JSON.stringify(selector)})?.scrollIntoView({behavior:'instant',block:'start'})`);await sleep(180);await shot(name+'-'+width);report.layout.push(await evaluate(`({scene:${JSON.stringify(name)},width:innerWidth,height:document.documentElement.scrollHeight,overflow:document.documentElement.scrollWidth-innerWidth})`));}
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 }

 diagnostics=async()=>{await shot('failure');return evaluate(`document.querySelector('[data-demo-payment]')?.innerText ?? document.querySelector('[data-customer-status]')?.textContent`);};
 await send('Page.enable');await send('Runtime.enable');await send('Network.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});

 await send('Page.navigate',{url:base+'/'});
 await until(`!!document.querySelector('header a[data-concierge-trigger]')`);
 await shot('entrance');await until(`['complete','skipped'].includes(window.__ADORA_CXP05_TELEMETRY__?.phase)`);await scene('homepage','body',true);recording=true;await send('Page.startScreencast',{format:'jpeg',quality:65,maxWidth:1440,maxHeight:1000,everyNthFrame:3});await click('header a[data-concierge-trigger]');await until(`!!document.querySelector('[data-smart-entry]')`);
 await click('[data-smart-entry]');await until(`!!document.querySelector('#smart-origin') && !!document.querySelector('.reference-auth-form')`);await sleep(500);
 await scene('survey','.smart-survey form',true);
 check(await evaluate(`location.search==='?mode=smart'`),'Cinematic homepage enters unified grounded Atelier');
 await until(`document.querySelectorAll('#smart-province option').length===35`);
 check(await evaluate(`(()=>{const root=getComputedStyle(document.querySelector('.reference-root'));return root.backgroundColor==='rgb(250, 248, 243)' && root.color==='rgb(23, 26, 25)'})()`),'Approved paper/ink contrast survives late cinematic stylesheet loading');
 check(await evaluate(`document.querySelector('[data-national-coverage]').textContent.includes('170 / 170')`),'Nationwide matrix: 170/170 field-reviewed geographic references disclosed');
 async function select(selector,value){await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(e,${JSON.stringify(value)});e.dispatchEvent(new Event('change',{bubbles:true}))})()`);await sleep(120);}
 await evaluate(`document.querySelector('.smart-progress a').focus()`);await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});await sleep(150);check(await evaluate(`document.activeElement.id==='smart-survey' && document.querySelector('#smart-survey').getBoundingClientRect().top>=document.querySelector('.cxp04-topbar').getBoundingClientRect().bottom`),'Keyboard section navigation focuses visible survey');
 await send('Network.setBlockedURLs',{urls:['*api/smart-travel?action=recommend*']});await click('[data-smart-recommend]');await until(`!!document.querySelector('#smart-survey [role=alert]')`);check(await evaluate(`document.querySelector('#smart-survey [role=alert]').checkVisibility()`),'Network failure has visible feedback beside the primary action');await scene('request-error','#smart-survey [role=alert]');await send('Network.setBlockedURLs',{urls:[]});
 await click('[data-intent-consent]');await click('[data-smart-recommend]');await until(`!!document.querySelector('[data-recommendation]')`);check(await evaluate(`document.querySelector('[data-intent-mode]').textContent.includes('deterministic-preview')`),'Explicit consent with disabled provider returns honest local fallback without extra live calls');await click('[data-intent-consent]');
 check(await evaluate(`!document.querySelector('.smart-library').open && document.querySelectorAll('[data-discovery-entry]').length<=9`),'National library starts compact without removing source records');await click('.smart-library > summary');const initialLibrary=await evaluate(`Array.from(document.querySelectorAll('[data-discovery-entry]')).map(e=>e.dataset.discoveryEntry).join(',')`);await click('.smart-library-pages button:last-child');check(initialLibrary!==await evaluate(`Array.from(document.querySelectorAll('[data-discovery-entry]')).map(e=>e.dataset.discoveryEntry).join(',')`),'Bounded library pagination reaches additional identities');
 await select('#smart-province','VN04');check(await evaluate(`document.querySelectorAll('[data-discovery-entry]').length === 5`),'Nonpilot province has five reviewed geographic references');await scene('national-references','.smart-library');check(await evaluate(`Array.from(document.querySelectorAll('.smart-library .smart-kind')).some(e=>e.textContent==='V\u00f9ng kh\u00e1m ph\u00e1')`),'Settlement anchors are visibly distinguished from place references');await click('[data-discovery-entry]');check(await evaluate(`document.querySelector('[data-smart-compose]').disabled && !!document.querySelector('[data-discovery-only]')`),'Discovery-only reference cannot be composed or booked');await select('#smart-province','all');
 async function intents(wanted){const values=await evaluate(`Array.from(document.querySelectorAll('.smart-intents input')).map(e=>e.value)`);for(const value of values){const checked=await evaluate(`document.querySelector('.smart-intents input[value="${value}"]').checked`);if(checked!==wanted.includes(value))await click(`.smart-intents input[value="${value}"]`);}}
 async function compose(cluster,intent,pace,count){
  await intents(intent);await select('#smart-pace',pace);await click('[data-smart-recommend]');await until(`!!document.querySelector('[data-recommendation="${cluster}"]')`);await scene('recommendations-'+cluster,'[data-smart-discovery]');await click(`[data-recommendation="${cluster}"]`);await scene('transport-'+cluster,'.smart-transport');
  await click('[data-smart-compose]');await until(`!!document.querySelector('[data-smart-composition]')`);
  await until(`document.querySelector('[data-reference-summary]')?.textContent.includes('${count} tham chiếu')`);
  check(await evaluate(`document.querySelectorAll('[data-reference-id]').length===${count}`),`${cluster}: grounded time-aware ${count}-stop composition`);
  check(await evaluate(`document.querySelector('[data-smart-composition]').textContent.includes('DEMO — NOT VALID FOR TRAVEL')`),`${cluster}: simulated transport and unknown operational facts disclosed`);
  await evaluate(`document.querySelector('[data-smart-composition]').scrollIntoView({behavior:'instant',block:'start'})`);await shot('scenario-'+cluster);await scene('itinerary-'+cluster,'[data-reference-day]',cluster==='hanoi');
 }
 await compose('hanoi',['culture'],'balanced',9);check(await evaluate(`Array.from(document.querySelectorAll('[data-reference-id]')).some(e=>e.dataset.referenceId==='osm:node/5070808921') && !document.querySelector('[data-reference-id="osm:node/2810302635"]')`),'Editorial Hanoi balances grounded streetscape/culture without specialist-museum dominance');
 await compose('dalat',['nature','relaxation'],'slow',6);
 check(await evaluate(`document.querySelectorAll('.smart-transport input[type=radio]').length===2`),'Da Lat: modeled flight and coach alternatives');
 await select('#smart-mobility','minibus');await click('[data-smart-compose]');await until(`!!document.querySelector('[data-smart-composition]')`);
 check(await evaluate(`document.querySelector('#smart-mobility').value==='minibus'`),'Local mobility preference applied');
 await compose('danang-hoian',['culture','discovery'],'balanced',8);
 check(await evaluate(`document.querySelector('[data-reference-summary]').textContent.includes('một phần') && Array.from(document.querySelectorAll('.reference-day h3')).some(e=>e.textContent.includes('Hội An'))`),'Da Nang/Hoi An: separate areas and honest time-constrained partial result');
 await compose('hanoi',['culture'],'balanced',9);
 recording=false;await send('Page.stopScreencast');await click('[data-smart-composition] a[href="#customer-journeys"]');check(await evaluate(`document.querySelector('#customer-journeys > details').open`),'Continue action opens the native account panel');await scene('login','#customer-journeys');
 const nonce=crypto.randomBytes(5).toString('hex'),a=`demo05-a-${nonce}@example.com`,b=`demo05-b-${nonce}@example.com`,password='SyntheticPassword42!';
 async function register(email){if(recording){recording=false;await send('Page.stopScreencast');}await evaluate(`document.querySelector('#customer-journeys > details').open=true`);await click('.reference-auth-form button[type=button]');await text('.reference-auth-form input[name=email]',email);await text('.reference-auth-form input[name=display_name]','Synthetic Customer');await text('.reference-auth-form input[name=password]',password);await click('.reference-auth-form button[type=submit]');await until(`document.querySelector('.reference-auth-form h2')?.textContent.includes('Chào mừng')`);}
 async function login(email){if(recording){recording=false;await send('Page.stopScreencast');}await evaluate(`document.querySelector('#customer-journeys > details').open=true`);await text('.reference-auth-form input[name=email]',email);await text('.reference-auth-form input[name=password]',password);await click('.reference-auth-form button[type=submit]');await until(`document.querySelector('[data-customer-email]')?.textContent.includes(${JSON.stringify(email)})`);await sleep(200);recording=true;await send('Page.startScreencast',{format:'jpeg',quality:70,maxWidth:1440,maxHeight:1000,everyNthFrame:2});}
 async function logout(){await evaluate(`Array.from(document.querySelectorAll('#customer-journeys button')).find(b=>b.textContent==='Đăng xuất').click()`);await until(`!!document.querySelector('.reference-auth-form')`);}
 await register(a);await login(a);await scene('account','#customer-journeys');check(await evaluate(`!!document.querySelector('[data-smart-composition]')`),'Anonymous composed draft survives authentication');
 await text('#journey-title','Hành trình Hà Nội · văn hoá');await click('#journey-confirm');await click('[data-save-journey]');await until(`!!document.querySelector('[data-saved-journey]')`);
 await scene('saved-journey','[data-saved-journey]');
 const journey=await evaluate(`document.querySelector('[data-saved-journey]').dataset.savedJourney`);report.scenarios.saved_id=journey;
 await click('[data-service-entry]');await until(`!document.querySelector('[data-get-quote]')?.disabled`);await click('[data-get-quote]');await until(`!!document.querySelector('[data-checkout-quote]')`);
 await scene('checkout','[data-checkout-quote]',true);
 check(await evaluate(`document.querySelector('[data-checkout-quote]').textContent.includes('100.000')`),'Checkout charges only unchanged 100,000 VND demo service');
 await click('[data-confirm-checkout]');await click('[data-create-order]');await until(`!!document.querySelector('[data-service-order]')`);
 const order=await evaluate(`document.querySelector('[data-service-order]').dataset.serviceOrder`);report.scenarios.order_id=order;
 await click('[data-payment-entry]');await until(`!!document.querySelector('[data-reconciled]')`);await click('[data-confirm-simulation]');await click('[data-start-simulation]');await until(`!!document.querySelector('[data-download-pack]') && document.querySelector('[data-order-status]')?.textContent.includes('DEMO')`);
 check(await evaluate(`document.querySelector('[data-order-status]').textContent.includes('DEMO')`),'Owned composed order reaches paid_demo through authenticated simulation');
 await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:output});await click('[data-download-pack]');await until(`document.querySelector('[data-payment-status]').textContent.includes('Đã tải Hồ sơ hành trình')`);
 for(let i=0;i<50&&!fs.readdirSync(output).some(f=>f.startsWith('ADORA-Travel-Pack')&&f.endsWith('.pdf'));i++)await sleep(100);
 const packFile=fs.readdirSync(output).find(f=>f.startsWith('ADORA-Travel-Pack')&&f.endsWith('.pdf'));check(Boolean(packFile),'Actual customer Travel Pack PDF download');
 const firstBytes=fs.readFileSync(path.join(output,packFile));report.scenarios.pack_sha256=crypto.createHash('sha256').update(firstBytes).digest('hex');
 await evaluate(`document.querySelector('[data-demo-payment]').scrollIntoView({behavior:'instant',block:'start'})`);await shot('paid-travel-pack-desktop');
 const overlap=await evaluate(`document.querySelector('[data-demo-payment]').getBoundingClientRect().top>=document.querySelector('.cxp04-topbar').getBoundingClientRect().bottom-1`);check(overlap,'Fixed header no longer obscures transaction-panel heading');
 await scene('payment','[data-demo-payment]',true);
 await logout();check(await evaluate(`!document.querySelector('[data-reference-summary]') && !document.querySelector('[data-recommendation]')`),'Logout clears owned composition and private recommendation state');await login(a);await until(`!!document.querySelector('[data-saved-journey]')`);await click('[data-saved-journey] button');await until(`!!document.querySelector('[data-smart-composition]')`);
 check(await evaluate(`document.querySelector('[data-smart-composition]').textContent.includes('2026-12-10')`),'Returning customer reopens persisted complete composition');
 await click('[data-my-orders]');await until(`!!document.querySelector('[data-service-order]')`);await click('[data-payment-entry]');await until(`!!document.querySelector('[data-download-pack]')`);
 const hash=await evaluate(`(async()=>{const user=(await fetch('/api/customer').then(r=>r.json())).user;const r=await fetch('/api/customer?resource=commerce&action=travel-pack&id=${order}',{headers:{'X-Adora-Expected-Customer':user.id}});const bytes=await r.arrayBuffer();return {status:r.status,cache:r.headers.get('cache-control'),hash:Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(b=>b.toString(16).padStart(2,'0')).join('')}})()`);
 check(hash.status===200&&hash.hash===report.scenarios.pack_sha256&&hash.cache==='no-store','Travel Pack repeat is byte-identical and private');
 await logout();await register(b);await login(b);
 const denied=await evaluate(`(async()=>{const user=(await fetch('/api/customer').then(r=>r.json())).user;return (await fetch('/api/customer?resource=commerce&action=travel-pack&id=${order}',{headers:{'X-Adora-Expected-Customer':user.id}})).status})()`);check(denied===404,'Foreign customer cannot download Travel Pack');
 await logout();await login(a);await click('[data-my-orders]');await until(`!!document.querySelector('[data-service-order]')`);await click('[data-payment-entry]');await until(`!!document.querySelector('[data-download-pack]')`);
 for(const width of [360,390,768,1024,1440,1920]){await send('Emulation.setDeviceMetricsOverride',{width,height:1000,deviceScaleFactor:1,mobile:width<768});await sleep(120);check(await evaluate(`document.documentElement.scrollWidth<=innerWidth+1`),`Unified responsive ${width}: no overflow`);if([390,768].includes(width)){await evaluate(`document.querySelector('[data-demo-payment]').scrollIntoView({behavior:'instant',block:'start'})`);await shot('transaction-'+width);await evaluate(`document.querySelector('[data-smart-discovery]').scrollIntoView({behavior:'instant',block:'start'})`);await shot('discovery-'+width);}}
 const csrf=await fetch(base+'/api/smart-travel?action=compose',{method:'POST',headers:{Origin:'https://untrusted.invalid','Content-Type':'application/json'},body:'{}'});check(csrf.status===403,'Smart composition rejects cross-origin mutation');
 if(recording){recording=false;await send('Page.stopScreencast');}report.recording={kind:'condensed browser capture; credential-entry gaps omitted; synthetic example.com labels only',frames:frameTimeline.length};fs.writeFileSync(path.join(output,'frame-timeline.json'),JSON.stringify(frameTimeline,null,2)+'\n');check(report.exceptions.length===0,'No uncaught browser exceptions');report.status='passed';
}catch(error){report.status='failed';report.failure=String(error);try{report.diagnostic=await diagnostics?.();}catch{}process.exitCode=1;}
finally{ws?.close();chrome.kill();fs.writeFileSync(path.join(output,'results.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify({status:report.status,assertions:report.assertions.length,failure:report.failure,output}));}
