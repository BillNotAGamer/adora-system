// Production browser -> Next boundary -> FastAPI -> pinned external pilot. No live AI.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3115";
const output = process.env.ADORA_VERIFY_OUTPUT;
if (!output || !path.isAbsolute(output) || path.resolve(output).startsWith(process.cwd() + path.sep))
  throw new Error("An explicit external ADORA_VERIFY_OUTPUT is required");
if (!["127.0.0.1", "localhost"].includes(new URL(base).hostname)) throw new Error("Local verification only");
fs.mkdirSync(output, { recursive: true });
const profile = fs.mkdtempSync(path.join(output, "chrome-"));
const port = Number(process.env.DEMO01_CDP_PORT || 9460);
const chrome = spawn("C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", [
  "--headless=new", "--disable-gpu", "--no-first-run", "--disable-background-networking",
  `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "about:blank",
], { stdio: "ignore", windowsHide: true });
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const report = { scenarios: {}, responsive: {}, errors: [], assertions: [], mode: "deterministic-preview" };
let ws;
let diagnostics;
try {
  let targets;
  for (let i = 0; i < 80; i++) {
    try { targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); break; } catch { await sleep(100); }
  }
  assert.ok(targets?.length, "Chrome CDP available");
  ws = new WebSocket(targets.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.addEventListener("open", resolve); ws.addEventListener("error", reject); });
  let id = 0;
  const waiting = new Map();
  ws.addEventListener("close", () => { for (const item of waiting.values()) item.reject(new Error("Chrome CDP closed")); });
  ws.addEventListener("message", event => {
    const message = JSON.parse(event.data);
    if (message.id) {
      const pending = waiting.get(message.id);
      if (pending) { waiting.delete(message.id); message.error ? pending.reject(new Error(message.error.message)) : pending.resolve(message.result); }
    } else if (message.method === "Runtime.exceptionThrown") report.errors.push(message.params.exceptionDetails.text);
    else if (message.method === "Runtime.consoleAPICalled" && message.params.type === "error")
      report.errors.push(message.params.args.map(arg => arg.value ?? arg.description).join(" "));
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const next = ++id;
    const timer = setTimeout(() => { waiting.delete(next); reject(new Error(`CDP timeout: ${method}`)); }, 15000);
    waiting.set(next, { resolve: value => { clearTimeout(timer); resolve(value); }, reject: error => { clearTimeout(timer); reject(error); } });
    ws.send(JSON.stringify({ id: next, method, params }));
  });
  const evaluate = async expression => {
    const result = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
    return result.result?.value;
  };
  const until = async expression => {
    for (let i = 0; i < 120; i++) { if (await evaluate(expression)) return; await sleep(100); }
    const alert = await evaluate(`document.querySelector('[role=alert]')?.textContent || ''`);
    throw new Error(`Timed out: ${expression}; ${alert}`);
  };
  const screenshot = async name => {
    const { data } = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
    fs.writeFileSync(path.join(output, `${name}.png`), Buffer.from(data, "base64"));
  };
  diagnostics = async () => {
    await screenshot("failure");
    return evaluate(`({forms:Array.from(document.querySelectorAll('.reference-form')).map(f=>({visible:f.checkVisibility(),valid:f.checkValidity(),inputs:Array.from(f.elements).map(e=>({id:e.id,type:e.type,value:e.value,checked:e.checked,disabled:e.disabled,valid:e.checkValidity?.()}))})),text:document.querySelector('.reference-root')?.textContent?.slice(-3000),url:location.href})`);
  };
  const check = (condition, label) => { assert.ok(condition, label); report.assertions.push(label); };
  await send("Page.enable"); await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: `${base}/ai-planner` });
  await until(`!!document.querySelector('[data-reference-entry]')`);
  await evaluate(`document.querySelector('[data-reference-entry]').click()`);
  await until(`!!document.querySelector('#ref-cluster')`);
  await sleep(500); // Let the query-selected client workspace hydrate before synthetic change events.
  check(await evaluate(`location.search === '?mode=reference'`), "Atelier entry opens reference workspace");

  // Native controls and trusted CDP keyboard events exercise React, not DOM-only assignment.
  async function select(id, value) {
    await evaluate(`(() => {const e=document.getElementById(${JSON.stringify(id)}); e.focus();
      Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(e,${JSON.stringify(value)});
      e.dispatchEvent(new Event('change',{bubbles:true}));})()`);
    await sleep(80);
  }
  async function text(id, value) {
    await evaluate(`document.getElementById(${JSON.stringify(id)}).focus()`);
    await send("Input.dispatchKeyEvent", { type: "keyDown", key: "a", code: "KeyA", modifiers: 2, windowsVirtualKeyCode: 65 });
    await send("Input.dispatchKeyEvent", { type: "keyUp", key: "a", code: "KeyA", modifiers: 2, windowsVirtualKeyCode: 65 });
    await send("Input.insertText", { text: value });
  }
  const idsExpression = `Array.from(document.querySelectorAll('[data-reference-id]')).filter(e=>e.checkVisibility()).map(e=>e.dataset.referenceId)`;
  for (const [cluster, interest, pace, count] of [["hanoi", "culture", "balanced", 9], ["dalat", "nature", "slow", 6], ["danang-hoian", "culture", "balanced", 9]]) {
    await select("ref-cluster", cluster); await select("ref-pace", pace);
    await evaluate(`document.querySelectorAll('.reference-form fieldset')[0].querySelectorAll('input').forEach((e,i)=>{
      const wanted=['culture','nature','discovery'][i]===${JSON.stringify(interest)}; if(e.checked!==wanted)e.click();})`);
    await evaluate(`document.querySelector('.reference-form button[type=submit]').click()`);
    await until(`!!document.querySelector('[data-reference-summary]') && !document.querySelector('.reference-result').getAttribute('aria-busy').includes('true')`);
    const ids = await evaluate(idsExpression);
    check(ids.length === count && new Set(ids).size === count, `${cluster}: grounded distinct stops`);
    const summary = await evaluate(`document.querySelector('[data-reference-summary]').textContent`);
    check(summary.includes("chưa xác minh"), `${cluster}: feasibility limits visible`);
    await evaluate(`document.querySelector('.reference-day details').open=true; document.querySelector('.reference-result').scrollIntoView({behavior:'instant'})`);
    const disclosure = await evaluate(`document.querySelector('.reference-day details').textContent`);
    check(disclosure.includes("chưa biết") && disclosure.includes("không phải lối vào"), `${cluster}: provenance and unknown facts visible`);
    check(await evaluate(`document.activeElement === document.querySelector('.reference-result h2')`), `${cluster}: result focus`);
    report.scenarios[cluster] = { ids, summary, disclosure };
    await screenshot(`${cluster}-desktop`);
  }
  const areaNames = await evaluate(`Array.from(document.querySelectorAll('.reference-day h3')).map(e=>e.textContent)`);
  check(areaNames.includes("Đà Nẵng") && areaNames.includes("Hội An"), "Combined cluster retains separate geographic days");

  await text("ref-notes", "Draft test — no personal information");
  await evaluate(`document.querySelector('.reference-form button[type=submit]').click()`);
  await until(`!!document.querySelector('[data-reference-summary]')`);
  await evaluate(`document.querySelector('.reference-root .cxp04-top-link').click()`);
  await until(`!!document.querySelector('[data-reference-entry]')`);
  await evaluate(`document.querySelector('[data-reference-entry]').click()`);
  await until(`!!document.querySelector('#ref-notes')`);
  check(await evaluate(`document.querySelector('#ref-notes').value === 'Draft test — no personal information' && !!document.querySelector('[data-reference-summary]')`), "Anonymous draft and result survive SPA navigation");

  for (const width of [360, 390, 768, 1024, 1440, 1920]) {
    await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 768 });
    await evaluate(`window.scrollTo({top:0,behavior:'instant'})`); await sleep(150);
    const dimensions = await evaluate(`({width:innerWidth,scroll:document.documentElement.scrollWidth})`);
    check(dimensions.scroll <= dimensions.width + 1, `${width}: no horizontal overflow`);
    report.responsive[width] = dimensions;
    if ([390, 1440].includes(width)) await screenshot(`welcome-${width}`);
  }
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await evaluate(`document.documentElement.dataset.motion='off'; document.querySelector('#ref-access').click(); document.querySelector('.reference-form button[type=submit]').click()`);
  await until(`document.querySelector('[data-reference-summary]')?.textContent.includes('Không thể đáp ứng')`);
  check((await evaluate(idsExpression)).length === 0, "Unsupported access guarantee never fabricates itinerary under motion-off");
  await screenshot("unsupported-mobile");
  await send("Page.reload", { ignoreCache: true });
  await until(`!!document.querySelector('#ref-notes')`);
  check(await evaluate(`document.querySelector('#ref-notes').value === '' && !document.querySelector('[data-reference-summary]')`), "Reload resets anonymous draft");
  // The proxy rejects cross-origin invocation before loading any data.
  const rejected = await fetch(`${base}/api/reference-planning`, { method: "POST", headers: { "Origin": "https://untrusted.invalid", "Content-Type": "application/json" }, body: "{}" });
  check(rejected.status === 403, "Cross-origin request rejected");
  check(report.errors.length === 0, "No browser runtime or console errors");
  report.status = "passed";
} catch (error) {
  report.status = "failed"; report.failure = String(error); process.exitCode = 1;
  try { report.diagnostics = await diagnostics?.(); } catch {}
} finally {
  fs.writeFileSync(path.join(output, "browser-results.json"), JSON.stringify(report, null, 2) + "\n");
  ws?.close(); chrome.kill();
  console.log(JSON.stringify({ status: report.status, assertions: report.assertions.length, failure: report.failure, scenarios: Object.keys(report.scenarios), output }));
}
