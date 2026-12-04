// Real local browser/session/PostgreSQL flow. Synthetic accounts only; no model calls.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3116";
const output = process.env.ADORA_VERIFY_OUTPUT;
if (!output || !path.isAbsolute(output) || path.resolve(output).startsWith(process.cwd()+path.sep)) throw new Error("External evidence directory required");
if (!['127.0.0.1','localhost'].includes(new URL(base).hostname)) throw new Error('Local only');
fs.mkdirSync(output,{recursive:true});
const port=Number(process.env.DEMO02_CDP_PORT||9470);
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
 diagnostics=async()=>{await shot('failure');return evaluate(`document.querySelector('[data-customer-status]')?.textContent`);};
 await send('Page.enable');await send('Runtime.enable');await send('Network.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:base+'/ai-planner?mode=reference'});
 await until(`document.querySelector('#ref-cluster') && document.querySelector('.reference-auth-form')`);await sleep(500);
 await click('.reference-form button[type=submit]');await until(`!!document.querySelector('[data-reference-summary]')`);
 check(await evaluate(`document.querySelectorAll('[data-reference-id]').length===9`),'A: anonymous real-source Hanoi preview');
 await text('#ref-days','2');await click('.reference-form button[type=submit]');await until(`document.querySelector('[data-reference-summary]')?.textContent.includes('2 ngày')`);
 check(await evaluate(`document.querySelectorAll('[data-reference-id]').length===6`),'A: preference regeneration changes grounded result');
 await click('#customer-journeys > details > summary');
 const nonce=crypto.randomBytes(5).toString('hex');const a=`demo02-a-${nonce}@example.com`,b=`demo02-b-${nonce}@example.com`,password='SyntheticPassword42!';
 async function register(email){
  await evaluate(`document.querySelector('#customer-journeys > details').open=true`);
  await click('.reference-auth-form button[type=button]');await text('.reference-auth-form input[name=email]',email);await text('.reference-auth-form input[name=display_name]','Synthetic Customer');await text('.reference-auth-form input[name=password]',password);await click('.reference-auth-form button[type=submit]');
  await until(`document.querySelector('.reference-auth-form h2')?.textContent.includes('Chào mừng')`);
 }
 async function login(email){await evaluate(`document.querySelector('#customer-journeys > details').open=true`);await text('.reference-auth-form input[name=email]',email);await text('.reference-auth-form input[name=password]',password);await click('.reference-auth-form button[type=submit]');await until(`document.querySelector('[data-customer-email]')?.textContent.includes(${JSON.stringify(email)})`);await sleep(200);}
 async function logout(){await evaluate(`Array.from(document.querySelectorAll('#customer-journeys button')).find(b=>b.textContent==='Đăng xuất').click()`);await until(`!!document.querySelector('.reference-auth-form')`);}
 await register(a);await login(a);
 check(await evaluate(`!!document.querySelector('[data-reference-summary]')`),'B: anonymous draft survives registration/login');
 check(await evaluate(`document.querySelector('[data-save-journey]').disabled`),'B: explicit account-attachment confirmation required');
 await text('#journey-title','Synthetic journey A');await click('#journey-confirm');await click('[data-save-journey]');
 await until(`!!document.querySelector('[data-saved-journey]')`);
 const identifier=await evaluate(`document.querySelector('[data-saved-journey]').dataset.savedJourney`);
 report.scenarios.saved_id=identifier;
 check(await evaluate(`document.querySelector('[data-customer-status]').textContent.includes('Đã lưu')`),'B: journey saved to PostgreSQL through authenticated API');
 const cookies=(await send('Network.getAllCookies')).cookies.filter(c=>c.name.startsWith('adora_customer'));
 check(cookies.length===2 && cookies.every(c=>c.httpOnly&&c.path==='/api/customer'&&c.sameSite==='Strict'),'B: both browser credentials are HttpOnly, scoped, SameSite Strict');
 const safeProfile=await evaluate(`fetch('/api/customer').then(r=>r.json()).then(v=>!('access_token' in v)&&!('refresh_token' in v))`);
 check(safeProfile,'B: customer JSON never exposes authentication tokens');
 await shot('saved-desktop');
 await send('Network.deleteCookies',{name:'adora_customer_access',url:base+'/api/customer'});
 await send('Page.reload',{ignoreCache:true});await until(`document.querySelector('[data-customer-email]')?.textContent.includes(${JSON.stringify(a)}) && !!document.querySelector('[data-saved-journey]')`);
 check(true,'C: refresh-cookie session restoration after access-cookie loss');
 await logout();check(await evaluate(`!document.querySelector('[data-saved-journey]')&&!document.querySelector('[data-reference-summary]')`),'C: logout removes private journey data from UI');
 await login(a);await click('[data-saved-journey] button');await until(`!!document.querySelector('[data-reference-summary]')`);
 check(await evaluate(`document.querySelector('[data-reference-summary]').textContent.includes('2 ngày')`),'C: returning login retrieves persistent saved itinerary');
 await text('#ref-days','4');await click('.reference-form button[type=submit]');await until(`document.querySelector('[data-reference-summary]')?.textContent.includes('4 ngày')`);
 await click('#journey-confirm');await click('[data-save-journey]');await until(`document.querySelector('[data-saved-journey]')?.textContent.includes('phiên bản 2')`);
 check(true,'D: updated preferences persist with optimistic revision 2');
 await evaluate(`(()=>{window.__demo02Fetch=window.fetch;window.fetch=async function(url,options){if(String(url).includes('resource=journeys&id=')&&(!options?.method||options.method==='GET'))await new Promise(resolve=>{window.__demo02Release=resolve});return window.__demo02Fetch(url,options)}})()`);
 await click('[data-saved-journey] button');await until(`typeof window.__demo02Release==='function'`);
 await evaluate(`(()=>{const channel=new BroadcastChannel('adora-customer-session');channel.postMessage('changed');setTimeout(()=>channel.close(),100);})()`);
 await until(`!!document.querySelector('.reference-auth-form')`);
 check(await evaluate(`!document.querySelector('[data-reference-summary]')&&!document.querySelector('[data-saved-journey]')`),'Security: account-change broadcast clears private cached data');
 await evaluate(`window.__demo02Release();window.fetch=window.__demo02Fetch`);await sleep(600);
 check(await evaluate(`!document.querySelector('[data-reference-summary]')&&!document.querySelector('[data-saved-journey]')`),'Security: late journey response cannot repopulate a changed account');
 await login(a);
 await logout();await register(b);await login(b);
 check(await evaluate(`!!document.querySelector('[data-journeys-empty]')`),'E: second account list is empty');
 const isolation=await evaluate(`(async()=>{
   const preview=await fetch('/api/reference-planning',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cluster:'hanoi',days:3,interests:['culture']})}).then(r=>r.json());
   const payload={title:'Unauthorized',request:preview.request,proposal:{stops:preview.days.flatMap(d=>d.visits.map(v=>({reference_id:v.place.id,day:d.day})))},mode:preview.mode,manifest_sha256:preview.manifest_sha256,receipt:preview.generation_receipt,confirm_attach:true,revision:2};
   const user=(await fetch('/api/customer').then(r=>r.json())).user;
   const url='/api/customer?resource=journeys&id=${identifier}';const statuses=[];
   for(const method of ['GET','PUT','DELETE'])statuses.push((await fetch(url,{method,headers:{'Content-Type':'application/json','X-Adora-Expected-Customer':user.id},...(method==='PUT'?{body:JSON.stringify(payload)}:{})})).status);
   return statuses;
 })()`);
 check(isolation.every(status=>status===404),'E: cross-account read/update/delete all denied');report.scenarios.isolation_statuses=isolation;
 const staleTab=await evaluate(`fetch('/api/customer?resource=journeys',{headers:{'X-Adora-Expected-Customer':'00000000-0000-4000-8000-000000000001'}}).then(r=>r.status)`);
 check(staleTab===401,'Security: stale account expectation cannot receive another customer list');
 const csrf=await fetch(base+'/api/customer',{method:'POST',headers:{Origin:'https://untrusted.invalid','Content-Type':'application/json'},body:JSON.stringify({action:'logout'})});
 check(csrf.status===403,'Security: cross-origin customer mutation denied');
 await logout();await login(a);
 await until(`!!document.querySelector('[data-saved-journey] button')`);
 await send('Network.clearBrowserCookies');await click('[data-saved-journey] button');await until(`!!document.querySelector('.reference-auth-form')`);
 check(await evaluate(`document.querySelector('[data-customer-status]').textContent.includes('Phiên đã hết hạn') && !document.querySelector('[data-saved-journey]')`),'Security: lost/expired session clears private UI and requests login');
 await login(a);await until(`!!document.querySelector('[data-saved-journey] button')`);await evaluate(`Array.from(document.querySelectorAll('[data-saved-journey] button')).find(b=>b.textContent==='Xoá').click()`);
 await evaluate(`Array.from(document.querySelectorAll('[data-saved-journey] button')).find(b=>b.textContent==='Xác nhận xoá').click()`);await until(`!!document.querySelector('[data-journeys-empty]')`);
 check(true,'D: explicit deletion persists and returns empty state');
 for(const width of [360,390,768,1024,1440,1920]){
  await send('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<768});await sleep(100);
  check(await evaluate(`document.documentElement.scrollWidth<=innerWidth+1`),`Responsive ${width}: no overflow`);
  if(width===390){await evaluate(`document.querySelector('#customer-journeys').scrollIntoView({behavior:'instant'})`);await shot('customer-mobile');}
 }
 check(report.exceptions.length===0,'No uncaught browser exceptions');report.status='passed';
}catch(error){report.status='failed';report.failure=String(error);try{report.diagnostic=await diagnostics?.();}catch{}process.exitCode=1;}
finally{ws?.close();chrome.kill();fs.writeFileSync(path.join(output,'results.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify({status:report.status,assertions:report.assertions.length,failure:report.failure,output}));}
