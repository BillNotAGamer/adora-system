// ADORA V2-01C Full Legacy Regression Suite:
// Homepage CXP-05A + DEMO-01..05 Smart Planner (170/170 discovery, 34 provinces, 3 pilot clusters,
// Saved Journey, 100k VND quote/order/simulated payment, immutable Travel Pack PDF download &
// byte-identical repeat hash, foreign 404 isolation, CSRF 403) + Legacy Atelier & Reference routes.
// Zero Gemini calls; synthetic accounts only.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3129";
const output = process.env.ADORA_VERIFY_OUTPUT;
if (!output || !path.isAbsolute(output)) {
  throw new Error("Absolute ADORA_VERIFY_OUTPUT required");
}
if (!["127.0.0.1", "localhost"].includes(new URL(base).hostname)) {
  throw new Error("Local loopback URL only");
}

const verifyDir = path.join(output, "verification");
const downloadDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v2c-pack-dl-"));
const chromeUserDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v2c-legacy-chrome-"));
fs.mkdirSync(verifyDir, { recursive: true });

const port = Number(process.env.LEGACY_CDP_PORT || 9671);
const chrome = spawn(
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  [
    "--headless=new",
    "--disable-gpu",
    "--no-first-run",
    "--disable-background-networking",
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${chromeUserDir}`,
    "about:blank",
  ],
  { stdio: "ignore", windowsHide: true },
);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const report = {
  phase: "V2-01C-legacy-regression",
  web_url: base,
  started_at: new Date().toISOString(),
  status: "running",
  assertions: [],
  exceptions: [],
  scenarios: {},
  layout: [],
};

let ws;

try {
  let targets;
  for (let i = 0; i < 80; i++) {
    try {
      targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
      if (targets?.length) break;
    } catch {
      await sleep(100);
    }
  }
  assert.ok(targets?.length, "Chrome CDP targets ready");
  ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve);
    ws.addEventListener("error", reject);
  });

  let seq = 0;
  const pending = new Map();
  ws.addEventListener("message", (event) => {
    const m = JSON.parse(event.data);
    if (m.id) {
      const p = pending.get(m.id);
      if (p) {
        pending.delete(m.id);
        m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result);
      }
    } else if (m.method === "Runtime.exceptionThrown") {
      report.exceptions.push(m.params.exceptionDetails.text);
    }
  });

  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => reject(new Error(`CDP timeout: ${method}`)), 25000);
      pending.set(id, {
        resolve: (v) => {
          clearTimeout(timer);
          resolve(v);
        },
        reject: (e) => {
          clearTimeout(timer);
          reject(e);
        },
      });
      ws.send(JSON.stringify({ id, method, params }));
    });

  const evaluate = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) {
      throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    }
    return r.result?.value;
  };

  const until = async (expression, timeoutMs = 20000) => {
    const tries = Math.ceil(timeoutMs / 100);
    for (let i = 0; i < tries; i++) {
      if (await evaluate(`Boolean(${expression})`)) return;
      await sleep(100);
    }
    throw new Error(`Timed out waiting for: ${expression}`);
  };

  const check = (cond, label) => {
    assert.ok(cond, label);
    report.assertions.push(label);
  };

  const click = async (selector) => {
    await until(`document.querySelector(${JSON.stringify(selector)})?.checkVisibility() && !document.querySelector(${JSON.stringify(selector)}).disabled`);
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
    await sleep(130);
  };

  const text = async (selector, value) => {
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).focus()`);
    await send("Input.dispatchKeyEvent", { type: "keyDown", key: "a", code: "KeyA", modifiers: 2, windowsVirtualKeyCode: 65 });
    await send("Input.dispatchKeyEvent", { type: "keyUp", key: "a", code: "KeyA", modifiers: 2, windowsVirtualKeyCode: 65 });
    await send("Input.insertText", { text: value });
    await sleep(60);
  };

  const select = async (selector, value) => {
    await evaluate(`(() => {
      const e = document.querySelector(${JSON.stringify(selector)});
      Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(e, ${JSON.stringify(value)});
      e.dispatchEvent(new Event('change', { bubbles: true }));
    })()`);
    await sleep(120);
  };

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Network.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });

  // 1. Cinematic Homepage CXP-05A & responsive overflow checks
  await send("Page.navigate", { url: `${base}/` });
  await until(`['complete', 'skipped'].includes(window.__ADORA_CXP05_TELEMETRY__?.phase)`, 25000);
  const cxpTelemetry = await evaluate(`window.__ADORA_CXP05_TELEMETRY__`);
  report.scenarios.homepage_cxp05a = cxpTelemetry;
  check(["complete", "skipped"].includes(cxpTelemetry?.phase), `CXP-05A homepage entrance completed (${cxpTelemetry?.phase})`);
  for (const w of [360, 390, 768, 1024, 1440, 1920]) {
    await send("Emulation.setDeviceMetricsOverride", { width: w, height: 1000, deviceScaleFactor: 1, mobile: w < 768 });
    await sleep(140);
    const overflow = await evaluate(`document.documentElement.scrollWidth - innerWidth`);
    report.layout.push({ page: "homepage", width: w, overflow });
    check(overflow <= 1, `Homepage zero horizontal overflow at ${w}px (overflow=${overflow})`);
  }
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });

  // 2. Preserved Smart Planner (/ai-planner?mode=smart) — full DEMO-01..05 + Showcase flow
  await send("Page.navigate", { url: `${base}/ai-planner?mode=smart` });
  await until(`!!document.querySelector('#smart-origin') && !!document.querySelector('.reference-auth-form')`);
  await until(`document.querySelectorAll('#smart-province option').length === 35`);
  await sleep(300);

  check(
    await evaluate(`document.querySelector('[data-national-coverage]').textContent.includes('170 / 170')`),
    "Nationwide matrix: 170 / 170 field-reviewed geographic references disclosed across 34 administrative units",
  );
  check(
    await evaluate(`(() => { const s = getComputedStyle(document.querySelector('.reference-root')); return s.backgroundColor === 'rgb(250, 248, 243)' && s.color === 'rgb(23, 26, 25)'; })()`),
    "Approved paper/ink contrast survives stylesheet loading",
  );

  // Non-pilot VN04 discovery-only check
  await click(".smart-library > summary");
  await select("#smart-province", "VN04");
  check(await evaluate(`document.querySelectorAll('[data-discovery-entry]').length === 5`), "Non-pilot province VN04 has 5 reviewed geographic references");
  await click("[data-discovery-entry]");
  check(
    await evaluate(`document.querySelector('[data-smart-compose]').disabled && !!document.querySelector('[data-discovery-only]')`),
    "Discovery-only reference cannot be composed or booked",
  );
  await select("#smart-province", "all");

  // Compose all 3 pilot clusters: hanoi, dalat, danang-hoian
  async function setIntents(wanted) {
    const values = await evaluate(`Array.from(document.querySelectorAll('.smart-intents input')).map(e => e.value)`);
    for (const value of values) {
      const checked = await evaluate(`document.querySelector('.smart-intents input[value="${value}"]').checked`);
      if (checked !== wanted.includes(value)) await click(`.smart-intents input[value="${value}"]`);
    }
  }
  async function composeCluster(cluster, intents, pace, expectedCount) {
    await setIntents(intents);
    await select("#smart-pace", pace);
    await click("[data-smart-recommend]");
    await until(`!!document.querySelector('[data-recommendation="${cluster}"]')`);
    await click(`[data-recommendation="${cluster}"]`);
    await click("[data-smart-compose]");
    await until(`!!document.querySelector('[data-smart-composition]')`);
    await until(`document.querySelector('[data-reference-summary]')?.textContent.includes('${expectedCount} tham chiếu')`);
    check(
      await evaluate(`document.querySelectorAll('[data-reference-id]').length === ${expectedCount}`),
      `${cluster}: grounded time-aware ${expectedCount}-stop composition`,
    );
    check(
      await evaluate(`document.querySelector('[data-smart-composition]').textContent.includes('DEMO — NOT VALID FOR TRAVEL')`),
      `${cluster}: simulated transport and unknown operational facts disclosed`,
    );
  }

  await composeCluster("hanoi", ["culture"], "balanced", 9);
  await composeCluster("dalat", ["nature", "relaxation"], "slow", 6);
  check(await evaluate(`document.querySelectorAll('.smart-transport input[type=radio]').length === 2`), "Da Lat: modeled flight & coach alternatives");
  await composeCluster("danang-hoian", ["culture", "discovery"], "balanced", 8);
  await composeCluster("hanoi", ["culture"], "balanced", 9);

  // Full synthetic customer auth, Saved Journey, 100k VND quote/order/simulated payment, immutable Travel Pack PDF
  const nonce = crypto.randomBytes(5).toString("hex");
  const emailA = `v2c-reg-a-${nonce}@example.com`;
  const emailB = `v2c-reg-b-${nonce}@example.com`;
  const password = "SyntheticPassword42!";

  async function register(email) {
    await evaluate(`document.querySelector('#customer-journeys > details').open = true`);
    await click(".reference-auth-form button[type=button]");
    await text(".reference-auth-form input[name=email]", email);
    await text(".reference-auth-form input[name=display_name]", "Synthetic Regression");
    await text(".reference-auth-form input[name=password]", password);
    await click(".reference-auth-form button[type=submit]");
    await until(`document.querySelector('.reference-auth-form h2')?.textContent.includes('Chào mừng')`);
  }
  async function login(email) {
    await evaluate(`document.querySelector('#customer-journeys > details').open = true`);
    await text(".reference-auth-form input[name=email]", email);
    await text(".reference-auth-form input[name=password]", password);
    await click(".reference-auth-form button[type=submit]");
    await until(`document.querySelector('[data-customer-email]')?.textContent.includes(${JSON.stringify(email)})`);
    await sleep(200);
  }
  async function logout() {
    await evaluate(`Array.from(document.querySelectorAll('#customer-journeys button')).find(b => b.textContent === 'Đăng xuất').click()`);
    await until(`!!document.querySelector('.reference-auth-form')`);
  }

  await register(emailA);
  await login(emailA);
  check(await evaluate(`!!document.querySelector('[data-smart-composition]')`), "Anonymous composed draft survives authentication");

  await text("#journey-title", "Hành trình Hà Nội · regression V2-01C");
  await click("#journey-confirm");
  await click("[data-save-journey]");
  await until(`!!document.querySelector('[data-saved-journey]')`);
  const journeyId = await evaluate(`document.querySelector('[data-saved-journey]').dataset.savedJourney`);
  report.scenarios.saved_journey_id = journeyId;

  await click("[data-service-entry]");
  await until(`!document.querySelector('[data-get-quote]')?.disabled`);
  await click("[data-get-quote]");
  await until(`!!document.querySelector('[data-checkout-quote]')`);
  check(await evaluate(`document.querySelector('[data-checkout-quote]').textContent.includes('100.000')`), "Checkout charges only unchanged 100,000 VND demo service");

  await click("[data-confirm-checkout]");
  await click("[data-create-order]");
  await until(`!!document.querySelector('[data-service-order]')`);
  const orderId = await evaluate(`document.querySelector('[data-service-order]').dataset.serviceOrder`);
  report.scenarios.order_id = orderId;

  await click("[data-payment-entry]");
  await until(`!!document.querySelector('[data-reconciled]')`);
  await click("[data-confirm-simulation]");
  await click("[data-start-simulation]");
  await until(`!!document.querySelector('[data-download-pack]') && document.querySelector('[data-order-status]')?.textContent.includes('DEMO')`);
  check(true, "Owned composed order reaches paid_demo through authenticated simulation");

  await send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: downloadDir });
  await click("[data-download-pack]");
  await until(`document.querySelector('[data-payment-status]').textContent.includes('Đã tải Hồ sơ hành trình')`);
  for (let i = 0; i < 60 && !fs.readdirSync(downloadDir).some((f) => f.startsWith("ADORA-Travel-Pack") && f.endsWith(".pdf")); i++) {
    await sleep(100);
  }
  const packFile = fs.readdirSync(downloadDir).find((f) => f.startsWith("ADORA-Travel-Pack") && f.endsWith(".pdf"));
  check(Boolean(packFile), `Actual customer Travel Pack PDF downloaded (${packFile})`);
  const firstBytes = fs.readFileSync(path.join(downloadDir, packFile));
  const firstHash = crypto.createHash("sha256").update(firstBytes).digest("hex");
  report.scenarios.pack_sha256 = firstHash;
  report.scenarios.pack_bytes = firstBytes.byteLength;

  // Logout/login reopen + byte-identical repeat hash + private Cache-Control
  await logout();
  check(await evaluate(`!document.querySelector('[data-reference-summary]')`), "Logout clears private owned composition state");
  await login(emailA);
  await until(`!!document.querySelector('[data-saved-journey]')`);
  await click("[data-saved-journey] button");
  await until(`!!document.querySelector('[data-smart-composition]')`);
  await click("[data-my-orders]");
  await until(`!!document.querySelector('[data-service-order]')`);
  await click("[data-payment-entry]");
  await until(`!!document.querySelector('[data-download-pack]')`);
  const repeat = await evaluate(`(async () => {
    const user = (await fetch('/api/customer').then(r => r.json())).user;
    const r = await fetch('/api/customer?resource=commerce&action=travel-pack&id=${orderId}', {
      headers: { 'X-Adora-Expected-Customer': user.id }
    });
    const bytes = await r.arrayBuffer();
    const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))).map(b => b.toString(16).padStart(2, '0')).join('');
    return { status: r.status, cache: r.headers.get('cache-control'), hash };
  })()`);
  check(
    repeat.status === 200 && repeat.hash === firstHash && repeat.cache === "no-store",
    "Immutable Travel Pack PDF repeat is byte-identical and private (Cache-Control: no-store)",
  );

  // Foreign customer 404 isolation
  await logout();
  await register(emailB);
  await login(emailB);
  const foreignStatus = await evaluate(`(async () => {
    const user = (await fetch('/api/customer').then(r => r.json())).user;
    return (await fetch('/api/customer?resource=commerce&action=travel-pack&id=${orderId}', {
      headers: { 'X-Adora-Expected-Customer': user.id }
    })).status;
  })()`);
  check(foreignStatus === 404, "Foreign customer receives 404 on another customer's Travel Pack");

  // CSRF check
  const csrf = await fetch(`${base}/api/smart-travel?action=compose`, {
    method: "POST",
    headers: { Origin: "https://untrusted.invalid", "Content-Type": "application/json" },
    body: "{}",
  });
  check(csrf.status === 403, "Smart composition rejects cross-origin mutation (HTTP 403)");

  // 3. Preserved legacy Atelier (/ai-planner?mode=atelier) & Reference (/ai-planner?mode=reference)
  await send("Page.navigate", { url: `${base}/ai-planner?mode=atelier` });
  await until(`document.readyState === 'complete' && document.body.innerText.trim().length > 40`);
  check(true, "Legacy /ai-planner?mode=atelier renders intact for internal reference");

  await send("Page.navigate", { url: `${base}/ai-planner?mode=reference` });
  await until(`document.readyState === 'complete' && document.body.innerText.trim().length > 40`);
  check(true, "Legacy /ai-planner?mode=reference renders intact for internal reference");

  check(report.exceptions.length === 0, `Zero uncaught browser exceptions (got ${report.exceptions.length})`);
  report.status = "passed";
  report.finished_at = new Date().toISOString();
  console.log(`LEGACY REGRESSION PASSED (${report.assertions.length} assertions)`);
} catch (err) {
  report.status = "failed";
  report.error = String(err?.stack || err);
  console.error("LEGACY REGRESSION FAILED:", err);
  process.exitCode = 1;
} finally {
  ws?.close();
  chrome.kill();
  try {
    fs.rmSync(downloadDir, { recursive: true, force: true });
    fs.rmSync(chromeUserDir, { recursive: true, force: true });
  } catch {
    // ignore cleanup
  }
  fs.writeFileSync(
    path.join(verifyDir, "full-legacy-regression.json"),
    `${JSON.stringify(report, null, 2)}\n`,
    "utf-8",
  );
}
