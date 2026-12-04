// Real local browser/session/PostgreSQL flow. Synthetic accounts only; no model calls.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3118";
const output = process.env.ADORA_VERIFY_OUTPUT;
if (!output || !path.isAbsolute(output) || path.resolve(output).startsWith(process.cwd()+path.sep)) throw new Error("External evidence directory required");
if (!['127.0.0.1','localhost'].includes(new URL(base).hostname)) throw new Error('Local only');
fs.mkdirSync(output,{recursive:true});
const port=Number(process.env.DEMO04_CDP_PORT||9481);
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
 await send('Page.navigate',{url:base+'/ai-planner?mode=reference'});
 await until(`document.querySelector('#ref-cluster') && document.querySelector('.reference-auth-form')`);await sleep(500);
 await click('.reference-form button[type=submit]');await until(`!!document.querySelector('[data-reference-summary]')`);
 check(await evaluate(`document.querySelectorAll('[data-reference-id]').length===9`),'A: anonymous real-source Hanoi preview');
 await text('#ref-days','2');await click('.reference-form button[type=submit]');await until(`document.querySelector('[data-reference-summary]')?.textContent.includes('2 ngày')`);
 check(await evaluate(`document.querySelectorAll('[data-reference-id]').length===6`),'A: preference regeneration changes grounded result');
 await click('#customer-journeys > details > summary');
 const nonce=crypto.randomBytes(5).toString('hex');const a=`demo04-a-${nonce}@example.com`,b=`demo04-b-${nonce}@example.com`,password='SyntheticPassword42!';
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
 await click('[data-service-entry]');
 await until(`document.querySelector('[data-get-quote]') && !document.querySelector('[data-get-quote]').disabled`);
 check(await evaluate(`document.querySelector('[data-commerce-panel]').textContent.includes('Giá minh hoạ')`),'Commerce: illustrative service price is explicit');
 await click('[data-get-quote]');await until(`!!document.querySelector('[data-checkout-quote]')`);
 check(await evaluate(`document.querySelector('[data-create-order]').disabled`),'Commerce: explicit demo-order confirmation required');
 await click('[data-confirm-checkout]');
 // Lose the first response AFTER a real local PostgreSQL commit; retry must reuse the same key.
 await evaluate(`(()=>{window.__commerceFetch=window.fetch;window.fetch=async function(url,options){if(String(url).includes('resource=commerce&action=orders')&&options?.method==='POST'&&!window.__commerceLost){window.__commerceLost=true;window.__commerceBody=options.body;const response=await window.__commerceFetch(url,options);window.__commerceFirst=await response.clone().json();throw new TypeError('Synthetic lost order response')}return window.__commerceFetch(url,options)}})()`);
 await click('[data-create-order]');await until(`document.querySelector('[data-commerce-status]')?.textContent.includes('Synthetic lost')`);
 await evaluate(`window.fetch=window.__commerceFetch`);
 await click('[data-create-order]');await until(`!!document.querySelector('[data-service-order]')`);
 const orderId=await evaluate(`document.querySelector('[data-service-order]').dataset.serviceOrder`);
 report.scenarios.order_id=orderId;
 check(await evaluate(`window.__commerceFirst.id===${JSON.stringify(orderId)}`),'Idempotency: network-response loss and retry return the same persisted order');
 check(await evaluate(`document.querySelectorAll('[data-service-order]').length===1 && document.querySelector('[data-order-status]').textContent.includes('chưa thanh toán')`),'Commerce: exactly one pending-payment order, no payment success');
 const replay=await evaluate(`(async()=>{const user=(await fetch('/api/customer').then(r=>r.json())).user;const headers={'Content-Type':'application/json','X-Adora-Expected-Customer':user.id};const raw=JSON.parse(window.__commerceBody);const first=await fetch('/api/customer?resource=commerce&action=orders',{method:'POST',headers,body:JSON.stringify(raw)});const same=await first.json();const tamper=await fetch('/api/customer?resource=commerce&action=orders',{method:'POST',headers,body:JSON.stringify({...raw,amount_vnd:1,currency:'USD',status:'paid'})});const other=await fetch('/api/customer?resource=commerce&action=quotes',{method:'POST',headers,body:JSON.stringify({journey_id:'${identifier}',sku:'ADORA-PLANNING-DEMO'})}).then(r=>r.json());const conflict=await fetch('/api/customer?resource=commerce&action=orders',{method:'POST',headers,body:JSON.stringify({...raw,quote:other.quote})});return {id:same.id,status:first.status,tamper:tamper.status,conflict:conflict.status}})()`);
 check(replay.id===orderId&&replay.status===201&&replay.tamper===422&&replay.conflict===409,'Commerce: replay stable, financial tampering rejected, changed-key payload conflicts');
 await shot('checkout-pending-desktop');
 await logout();await login(a);await click('[data-my-orders]');await until(`!!document.querySelector('[data-service-order]')`);
 check(await evaluate(`document.querySelector('[data-service-order]').dataset.serviceOrder===${JSON.stringify(orderId)}`),'Returning customer: persisted order history survives logout/login');
 await logout();await register(b);await login(b);await click('[data-my-orders]');await until(`!!document.querySelector('[data-orders-empty]')`);
 const denied=await evaluate(`(async()=>{const user=(await fetch('/api/customer').then(r=>r.json())).user;const headers={'Content-Type':'application/json','X-Adora-Expected-Customer':user.id};return [
 (await fetch('/api/customer?resource=commerce&action=quotes',{method:'POST',headers,body:JSON.stringify({journey_id:'${identifier}',sku:'ADORA-PLANNING-DEMO'})})).status,
 (await fetch('/api/customer?resource=commerce&action=orders&id=${orderId}',{headers})).status,
 (await fetch('/api/customer?resource=commerce&action=cancel&id=${orderId}',{method:'POST',headers,body:'{}'})).status,
 (await fetch('/api/customer?resource=commerce&action=orders',{headers:{...headers,'X-Adora-Expected-Customer':'00000000-0000-4000-8000-000000000001'}})).status]})()`);
 check(denied.join(',')==='404,404,404,401','Account isolation: foreign quote/read/cancel and stale-account access denied');report.scenarios.denied=denied;
 const csrf=await fetch(base+'/api/customer?resource=commerce&action=orders',{method:'POST',headers:{Origin:'https://untrusted.invalid','Content-Type':'application/json'},body:'{}'});
 check(csrf.status===403,'Commerce: cross-origin order creation rejected');
 await logout();await login(a);await click('[data-my-orders]');await until(`!!document.querySelector('[data-service-order]')`);
 // Exercise every synthetic outcome on this order, then leave it demo-paid.
 check(await evaluate(`document.querySelector('[data-payment-entry]').textContent === 'Giao dịch mô phỏng / biên nhận'`),'Payment entry: Vietnamese label preserved');
 await click('[data-payment-entry]');await until(`!!document.querySelector('[data-reconciled]')`);
 check(await evaluate(`document.querySelector('[data-start-simulation]').disabled`),'Simulation: explicit synthetic confirmation required');
 async function simulate(outcome,status){
  await until(`!document.querySelector('[data-demo-payment] fieldset')?.disabled`);
  await evaluate(`(()=>{const el=document.querySelector('[data-simulation-outcome]');const setter=Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set;setter.call(el,${JSON.stringify(outcome)});el.dispatchEvent(new Event('change',{bubbles:true}))})()`);
  await click('[data-confirm-simulation]');await click('[data-start-simulation]');
  await until(`document.querySelectorAll('[data-simulation]').length===${status}`);
  await until(`!document.querySelector('[data-resume-simulation]') && document.querySelector('[data-payment-status]')?.textContent === document.querySelector('[data-simulation-status]')?.textContent && !document.querySelector('[data-demo-payment] fieldset')?.disabled`);
 }
 await simulate('declined',1);check(await evaluate(`document.querySelector('[data-simulation-status]').textContent.includes('từ chối')`),'Simulation: declined never marks order successful');
 await simulate('cancelled',2);check(await evaluate(`document.querySelector('[data-simulation-status]').textContent.includes('huỷ')`),'Simulation: cancellation before completion');
 await simulate('timeout',3);check(await evaluate(`document.querySelector('[data-simulation-status]').textContent.includes('thời gian')`),'Simulation: synthetic timeout remains retry eligible');
 await simulate('success',4);await until(`document.querySelector('[data-order-status]').textContent.includes('DEMO')`);
 check(await evaluate(`document.querySelector('[data-order-status]').textContent.includes('không thu tiền thật') && !document.querySelector('[data-cancel-order]')`),'Simulation: explicit demo-paid state, no real settlement or cancellation');
 const attemptId=await evaluate(`document.querySelector('[data-simulation]').dataset.simulation`);
 const receipt=await evaluate(`(async()=>{const user=(await fetch('/api/customer').then(r=>r.json())).user;const r=await fetch('/api/customer?resource=commerce&action=receipt&id=${attemptId}',{headers:{'X-Adora-Expected-Customer':user.id}});const bytes=await r.text();return {status:r.status,type:r.headers.get('content-type'),disposition:r.headers.get('content-disposition'),valid:bytes.startsWith('%PDF-1.4')&&bytes.includes('NO REAL PAYMENT COLLECTED')&&bytes.includes('${orderId}')}})()`);
 check(receipt.status===200&&receipt.type.includes('application/pdf')&&receipt.disposition.includes('attachment')&&receipt.valid,'Receipt: authenticated downloadable PDF with immutable order and disclosures');
 await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:output});
 await click('[data-download-receipt]');await until(`document.querySelector('[data-payment-status]').textContent.includes('Đã tải')`);
 for(let i=0;i<30&&!fs.readdirSync(output).some(f=>f.endsWith('.pdf'));i++)await sleep(100);
 check(fs.readdirSync(output).some(f=>f.endsWith('.pdf')),'Receipt: actual browser download saved');
 await evaluate(`document.querySelector('[data-demo-payment]').scrollIntoView({behavior:'instant',block:'start'})`);await shot('demo-paid-receipt-desktop');
 await send('Page.reload',{ignoreCache:true});await until(`!!document.querySelector('[data-customer-email]')`);await click('[data-my-orders]');await until(`!!document.querySelector('[data-service-order]')`);await click('[data-payment-entry]');await until(`!!document.querySelector('[data-download-receipt]')`);
 check(await evaluate(`document.querySelectorAll('[data-simulation]').length===4 && !!document.querySelector('[data-reconciled]')`),'Returning customer: persisted transaction history and reconciliation');
 await logout();await login(b);
 const paymentDenied=await evaluate(`(async()=>{const user=(await fetch('/api/customer').then(r=>r.json())).user;const headers={'Content-Type':'application/json','X-Adora-Expected-Customer':user.id};return [
 (await fetch('/api/customer?resource=commerce&action=simulations&id=${orderId}',{headers})).status,
 (await fetch('/api/customer?resource=commerce&action=receipt&id=${attemptId}',{headers})).status,
 (await fetch('/api/customer?resource=commerce&action=complete-simulation&id=${attemptId}',{method:'POST',headers,body:JSON.stringify({event_token:'forged'})})).status]})()`);
 check(paymentDenied.join(',')==='404,404,404','Payment isolation: foreign history, receipt and completion denied');
 await logout();await login(a);await click('[data-my-orders]');await until(`!!document.querySelector('[data-service-order]')`);await click('[data-payment-entry]');await until(`!!document.querySelector('[data-download-receipt]')`);
 for(const width of [360,390,768,1024,1440,1920]){await send('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<768});await sleep(100);check(await evaluate(`document.documentElement.scrollWidth<=innerWidth+1`),`Simulation responsive ${width}: no overflow`);if(width===390){await evaluate(`document.querySelector('[data-demo-payment]').scrollIntoView({behavior:'instant'})`);await shot('demo-payment-mobile');}}
 check(report.exceptions.length===0,'No uncaught browser exceptions');report.status='passed';
}catch(error){report.status='failed';report.failure=String(error);try{report.diagnostic=await diagnostics?.();}catch{}process.exitCode=1;}
finally{ws?.close();chrome.kill();fs.writeFileSync(path.join(output,'results.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify({status:report.status,assertions:report.assertions.length,failure:report.failure,output}));}
