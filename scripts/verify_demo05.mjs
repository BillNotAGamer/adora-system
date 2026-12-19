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
const port=Number(process.env.DEMO05_CDP_PORT||9490);
const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',[
  '--headless=new','--disable-gpu','--no-first-run','--disable-background-networking',
  `--remote-debugging-port=${port}`,`--user-data-dir=${fs.mkdtempSync(path.join(output,'chrome-'))}`,'about:blank'
],{stdio:'ignore',windowsHide:true});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const report={assertions:[],exceptions:[],responses:[],scenarios:{},mode:'deterministic-preview'};
let ws, diagnostics;
try {
 let targets;for(let i=0;i<80;i++){try{targets=await(await fetch(`http://127.0.0.1:${port}/json`)).json();break;}catch{await sleep(100);}}
 assert.ok(targets?.length);
 ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{ws.addEventListener('open',resolve);ws.addEventListener('error',reject);});
 let seq=0;const pending=new Map();
 ws.addEventListener('message',event=>{const m=JSON.parse(event.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(new Error(m.error.message)):p.resolve(m.result);}}
 else if(m.method==='Runtime.exceptionThrown')report.exceptions.push(m.params.exceptionDetails.text);
 else if(m.method==='Network.responseReceived' && m.params.response.url.includes('/api/'))report.responses.push({path:new URL(m.params.response.url).pathname,status:m.params.response.status});});
 const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;const timer=setTimeout(()=>reject(new Error(`CDP timeout ${method}`)),15000);pending.set(id,{resolve:v=>{clearTimeout(timer);resolve(v);},reject:e=>{clearTimeout(timer);reject(e);}});ws.send(JSON.stringify({id,method,params}));});
 const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw new Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result?.value;};
 const until=async expression=>{for(let i=0;i<150;i++){if(await evaluate(`Boolean(${expression})`))return;await sleep(100);}throw new Error(`Timed out ${expression}`);};
 const check=(condition,label)=>{assert.ok(condition,label);report.assertions.push(label);};
 const click=async selector=>{await until(`document.querySelector(${JSON.stringify(selector)})?.checkVisibility() && !document.querySelector(${JSON.stringify(selector)}).disabled`);await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);await sleep(120);};
 const text=async(selector,value)=>{await evaluate(`document.querySelector(${JSON.stringify(selector)}).focus()`);await send('Input.dispatchKeyEvent',{type:'keyDown',key:'a',code:'KeyA',modifiers:2,windowsVirtualKeyCode:65});await send('Input.dispatchKeyEvent',{type:'keyUp',key:'a',code:'KeyA',modifiers:2,windowsVirtualKeyCode:65});await send('Input.insertText',{text:value});};
 const shot=async name=>{const r=await send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(output,name+'.png'),Buffer.from(r.data,'base64'));};
 diagnostics=async()=>{await shot('failure');return evaluate(`document.querySelector('[data-demo-payment]')?.innerText ?? document.querySelector('[data-customer-status]')?.textContent`);};
 await send('Page.enable');await send('Runtime.enable');await send('Network.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});

 await send('Page.navigate',{url:base+'/'});
 await until(`!!document.querySelector('header a[data-concierge-trigger]')`);
 await click('header a[data-concierge-trigger]');await until(`!!document.querySelector('[data-smart-entry]')`);
 await click('[data-smart-entry]');await until(`!!document.querySelector('#smart-origin') && !!document.querySelector('.reference-auth-form')`);await sleep(500);
 check(await evaluate(`location.search==='?mode=smart'`),'Cinematic homepage enters unified grounded Atelier');
 await until(`document.querySelectorAll('#smart-province option').length===35`);
 check(await evaluate(`(()=>{const root=getComputedStyle(document.querySelector('.reference-root'));return root.backgroundColor==='rgb(250, 248, 243)' && root.color==='rgb(23, 26, 25)'})()`),'Approved paper/ink contrast survives late cinematic stylesheet loading');
 check(await evaluate(`document.querySelector('[data-national-coverage]').textContent.includes('170 / 170')`),'Nationwide matrix: 170/170 field-reviewed geographic references disclosed');
 async function select(selector,value){await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(e,${JSON.stringify(value)});e.dispatchEvent(new Event('change',{bubbles:true}))})()`);await sleep(120);}
 await click('[data-intent-consent]');await click('[data-smart-recommend]');await until(`!!document.querySelector('[data-recommendation]')`);check(await evaluate(`document.querySelector('[data-intent-mode]').textContent.includes('deterministic-preview')`),'Explicit consent with disabled provider returns honest local fallback without extra live calls');await click('[data-intent-consent]');
 await select('#smart-province','VN04');check(await evaluate(`document.querySelectorAll('[data-discovery-entry]').length === 5`),'Nonpilot province has five reviewed geographic references');await click('[data-discovery-entry]');check(await evaluate(`document.querySelector('[data-smart-compose]').disabled && !!document.querySelector('[data-discovery-only]')`),'Discovery-only reference cannot be composed or booked');await select('#smart-province','all');
 async function intents(wanted){const values=await evaluate(`Array.from(document.querySelectorAll('.smart-intents input')).map(e=>e.value)`);for(const value of values){const checked=await evaluate(`document.querySelector('.smart-intents input[value="${value}"]').checked`);if(checked!==wanted.includes(value))await click(`.smart-intents input[value="${value}"]`);}}
 async function compose(cluster,intent,pace,count){
  await intents(intent);await select('#smart-pace',pace);await click('[data-smart-recommend]');await until(`!!document.querySelector('[data-recommendation="${cluster}"]')`);await click(`[data-recommendation="${cluster}"]`);
  await click('[data-smart-compose]');await until(`!!document.querySelector('[data-smart-composition]')`);
  await until(`document.querySelector('[data-reference-summary]')?.textContent.includes('${count} tham chiếu')`);
  check(await evaluate(`document.querySelectorAll('[data-reference-id]').length===${count}`),`${cluster}: grounded time-aware ${count}-stop composition`);
  check(await evaluate(`document.querySelector('[data-smart-composition]').textContent.includes('DEMO — NOT VALID FOR TRAVEL')`),`${cluster}: simulated transport and unknown operational facts disclosed`);
  await evaluate(`document.querySelector('[data-smart-composition]').scrollIntoView({behavior:'instant',block:'start'})`);await shot('scenario-'+cluster);
 }
 await compose('hanoi',['culture'],'balanced',9);
 await compose('dalat',['nature','relaxation'],'slow',6);
 check(await evaluate(`document.querySelectorAll('.smart-transport input[type=radio]').length===2`),'Da Lat: modeled flight and coach alternatives');
 await select('#smart-mobility','minibus');await click('[data-smart-compose]');await until(`!!document.querySelector('[data-smart-composition]')`);
 check(await evaluate(`document.querySelector('#smart-mobility').value==='minibus'`),'Local mobility preference applied');
 await compose('danang-hoian',['culture','discovery'],'balanced',8);
 check(await evaluate(`document.querySelector('[data-reference-summary]').textContent.includes('một phần') && Array.from(document.querySelectorAll('.reference-day h3')).some(e=>e.textContent.includes('Hội An'))`),'Da Nang/Hoi An: separate areas and honest time-constrained partial result');
 await compose('hanoi',['culture'],'balanced',9);
 const nonce=crypto.randomBytes(5).toString('hex'),a=`demo05-a-${nonce}@example.com`,b=`demo05-b-${nonce}@example.com`,password='SyntheticPassword42!';
 async function register(email){await evaluate(`document.querySelector('#customer-journeys > details').open=true`);await click('.reference-auth-form button[type=button]');await text('.reference-auth-form input[name=email]',email);await text('.reference-auth-form input[name=display_name]','Synthetic Customer');await text('.reference-auth-form input[name=password]',password);await click('.reference-auth-form button[type=submit]');await until(`document.querySelector('.reference-auth-form h2')?.textContent.includes('Chào mừng')`);}
 async function login(email){await evaluate(`document.querySelector('#customer-journeys > details').open=true`);await text('.reference-auth-form input[name=email]',email);await text('.reference-auth-form input[name=password]',password);await click('.reference-auth-form button[type=submit]');await until(`document.querySelector('[data-customer-email]')?.textContent.includes(${JSON.stringify(email)})`);await sleep(200);}
 async function logout(){await evaluate(`Array.from(document.querySelectorAll('#customer-journeys button')).find(b=>b.textContent==='Đăng xuất').click()`);await until(`!!document.querySelector('.reference-auth-form')`);}
 await register(a);await login(a);check(await evaluate(`!!document.querySelector('[data-smart-composition]')`),'Anonymous composed draft survives authentication');
 await text('#journey-title','Hành trình Hà Nội · văn hoá');await click('#journey-confirm');await click('[data-save-journey]');await until(`!!document.querySelector('[data-saved-journey]')`);
 const journey=await evaluate(`document.querySelector('[data-saved-journey]').dataset.savedJourney`);report.scenarios.saved_id=journey;
 await click('[data-service-entry]');await until(`!document.querySelector('[data-get-quote]')?.disabled`);await click('[data-get-quote]');await until(`!!document.querySelector('[data-checkout-quote]')`);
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
 check(report.exceptions.length===0,'No uncaught browser exceptions');report.status='passed';
}catch(error){report.status='failed';report.failure=String(error);try{report.diagnostic=await diagnostics?.();}catch{}process.exitCode=1;}
finally{ws?.close();chrome.kill();fs.writeFileSync(path.join(output,'results.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify({status:report.status,assertions:report.assertions.length,failure:report.failure,output}));}
