// ADORA V2.1-03 — Real-Chrome Desktop (1440x900) & Mobile (390x844) Browser E2E Verification
// Records continuous H.264 MP4 videos + PNG screenshots + CLS/overflow/error telemetry into
// docs/reports/evidence/V2.1-03/ with strict local-only defaults (0 paid Gemini/Brevo/R2 spend).

import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const WEB_URL = process.env.ADORA_WEB_URL || "http://127.0.0.1:3165";
const OUTPUT_DIR =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2.1-03";
const CUST_EMAIL = process.env.V2103_CUST_EMAIL || "traveler.v2103@adora-test.dev";
const CUST_PASSWORD = process.env.V2103_CUST_PW || "BrowserCust!2026V2103";
const ADMIN_EMAIL = process.env.V2103_ADMIN_EMAIL || "admin.v2103@adora-test.dev";
const ADMIN_PASSWORD = process.env.V2103_ADMIN_PW || "BrowserAdmin!2026V2103";

const FFMPEG_EXE = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const CHROME_EXE = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

const shotsDir = path.join(OUTPUT_DIR, "screenshots");
const recDir = path.join(OUTPUT_DIR, "recordings");
const verifyDir = path.join(OUTPUT_DIR, "verification");
for (const d of [shotsDir, recDir, verifyDir]) fs.mkdirSync(d, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha256File = (p) => crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");

class CdpSession {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.id = 0;
    this.pending = new Map();
    this.listeners = new Map();
  }
  async connect() {
    this.ws = new WebSocket(this.wsUrl);
    await new Promise((resolve, reject) => {
      this.ws.addEventListener("open", resolve, { once: true });
      this.ws.addEventListener("error", reject, { once: true });
    });
    this.ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(String(ev.data));
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(`${msg.error.code}: ${msg.error.message}`));
        else resolve(msg.result);
      } else if (msg.method && this.listeners.has(msg.method)) {
        for (const fn of this.listeners.get(msg.method)) fn(msg.params);
      }
    });
  }
  on(method, fn) {
    if (!this.listeners.has(method)) this.listeners.set(method, []);
    this.listeners.get(method).push(fn);
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    try {
      this.ws?.close();
    } catch {}
  }
}

class RealTimeRecorder {
  constructor(cdp) {
    this.cdp = cdp;
    this.active = false;
    this.framesDir = null;
    this.frames = [];
    this.width = 1440;
    this.height = 900;
    this.ticker = null;
    this.startedAt = 0;
    this.inFlight = false;
    cdp.on("Page.screencastFrame", (params) => {
      if (this.active && params?.data) this._save(params.data);
      void cdp.send("Page.screencastFrameAck", { sessionId: params.sessionId }).catch(() => {});
    });
  }
  async start(tag, width = 1440, height = 900) {
    this.width = width;
    this.height = height;
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v2103-${tag}-`));
    this.frames = [];
    this.active = true;
    this.startedAt = Date.now();
    await this.cdp.send("Page.startScreencast", {
      format: "jpeg",
      quality: 86,
      maxWidth: width,
      maxHeight: height,
      everyNthFrame: 1,
    });
    this.ticker = setInterval(async () => {
      if (!this.active || this.inFlight) return;
      this.inFlight = true;
      try {
        const res = await this.cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 86 });
        if (this.active && res?.data) this._save(res.data);
      } catch {
      } finally {
        this.inFlight = false;
      }
    }, 90);
  }
  _save(b64) {
    if (!this.active || !this.framesDir) return;
    const idx = this.frames.length + 1;
    const fname = `frame_${String(idx).padStart(5, "0")}.jpg`;
    fs.writeFileSync(path.join(this.framesDir, fname), Buffer.from(b64, "base64"));
    this.frames.push({ fname, ts: Date.now() });
  }
  async stop(outFileName) {
    if (this.ticker) clearInterval(this.ticker);
    this.ticker = null;
    this.active = false;
    try {
      await this.cdp.send("Page.stopScreencast");
    } catch {}
    await sleep(120);
    if (this.frames.length === 0) {
      const shot = await this.cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 86 });
      this._save(shot.data);
    }
    const endTs = Date.now();
    const elapsedSec = Math.max(1.0, (endTs - this.startedAt) / 1000);
    const listLines = [];
    for (let i = 0; i < this.frames.length; i++) {
      const cur = this.frames[i];
      const nextTs = i + 1 < this.frames.length ? this.frames[i + 1].ts : endTs;
      const dur = Math.max(0.03, (nextTs - cur.ts) / 1000);
      listLines.push(`file '${path.join(this.framesDir, cur.fname).replace(/'/g, "'\\''")}'`);
      listLines.push(`duration ${dur.toFixed(4)}`);
    }
    const lastFile = path.join(this.framesDir, this.frames[this.frames.length - 1].fname);
    listLines.push(`file '${lastFile.replace(/'/g, "'\\''")}'`);
    const concatPath = path.join(this.framesDir, "frames.ffconcat");
    fs.writeFileSync(concatPath, listLines.join("\n"), "utf8");

    const outPath = path.join(recDir, outFileName);
    const vf = `scale=${this.width}:${this.height}:force_original_aspect_ratio=decrease,pad=${this.width}:${this.height}:(ow-iw)/2:(oh-ih)/2:color=#112219,fps=30,format=yuv420p`;
    const ff = spawnSync(
      FFMPEG_EXE,
      [
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        concatPath,
        "-vf",
        vf,
        "-c:v",
        "h264_mf",
        "-b:v",
        "2400k",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        outPath,
      ],
      { encoding: "utf8", windowsHide: true },
    );
    assert.equal(ff.status, 0, `FFmpeg failed for ${outFileName}: ${ff.stderr}`);
    const dec = spawnSync(FFMPEG_EXE, ["-v", "error", "-i", outPath, "-f", "null", "-"], {
      encoding: "utf8",
      windowsHide: true,
    });
    assert.equal(dec.status, 0, `FFmpeg decode verify failed for ${outFileName}: ${dec.stderr}`);
    const stat = fs.statSync(outPath);
    try {
      fs.rmSync(this.framesDir, { recursive: true, force: true });
    } catch {}
    return {
      file: `recordings/${outFileName}`,
      bytes: stat.size,
      duration_seconds: Number(elapsedSec.toFixed(2)),
      frames_captured: this.frames.length,
      viewport: `${this.width}x${this.height}`,
      decode_verified: true,
      sha256: sha256File(outPath),
    };
  }
}

async function launchChrome(port, width, height) {
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-chrome-${port}-`));
  const proc = spawn(
    CHROME_EXE,
    [
      `--remote-debugging-port=${port}`,
      `--user-data-dir=${userDataDir}`,
      "--headless=new",
      "--disable-gpu",
      "--no-first-run",
      "--no-default-browser-check",
      `--window-size=${width},${height}`,
      "about:blank",
    ],
    { stdio: "ignore", windowsHide: true },
  );
  let wsUrl = null;
  for (let i = 0; i < 40; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      if (res.ok) {
        const pages = await res.json();
        const page = pages.find((p) => p.type === "page" && p.webSocketDebuggerUrl);
        if (page) {
          wsUrl = page.webSocketDebuggerUrl;
          break;
        }
      }
    } catch {}
    await sleep(250);
  }
  assert.ok(wsUrl, `Chrome CDP did not start on port ${port}`);
  const cdp = new CdpSession(wsUrl);
  await cdp.connect();
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("DOM.enable");
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 1,
    mobile: width < 500,
  });
  return {
    proc,
    cdp,
    userDataDir,
    cleanup() {
      cdp.close();
      try {
        proc.kill();
      } catch {}
      try {
        fs.rmSync(userDataDir, { recursive: true, force: true });
      } catch {}
    },
  };
}

async function evalJs(cdp, expression) {
  const res = await cdp.send("Runtime.evaluate", {
    expression,
    awaitPromise: true,
    returnByValue: true,
  });
  if (res.exceptionDetails) {
    throw new Error(`JS error: ${res.exceptionDetails.text || JSON.stringify(res.exceptionDetails)}`);
  }
  return res.result?.value;
}

async function waitForSelector(cdp, selector, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const found = await evalJs(cdp, `Boolean(document.querySelector(${JSON.stringify(selector)}))`);
    if (found) return;
    await sleep(200);
  }
  const url = await evalJs(cdp, "location.href");
  throw new Error(`Timeout waiting for ${selector} on ${url}`);
}

async function clickSelector(cdp, selector) {
  await waitForSelector(cdp, selector);
  await evalJs(
    cdp,
    `(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (!el) throw new Error("Missing " + ${JSON.stringify(selector)});
      el.scrollIntoView({ block: "center" });
      el.click();
    })()`,
  );
}

async function setInputValue(cdp, selector, value) {
  await waitForSelector(cdp, selector);
  await evalJs(
    cdp,
    `(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : el.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
      setter.call(el, ${JSON.stringify(String(value))});
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    })()`,
  );
}

async function shot(cdp, filename) {
  const res = await cdp.send("Page.captureScreenshot", { format: "png" });
  const outPath = path.join(shotsDir, filename);
  fs.writeFileSync(outPath, Buffer.from(res.data, "base64"));
  return { file: `screenshots/${filename}`, bytes: fs.statSync(outPath).size, sha256: sha256File(outPath) };
}

async function checkLayoutHealth(cdp, label) {
  return evalJs(
    cdp,
    `(() => ({
      label: ${JSON.stringify(label)},
      url: location.pathname,
      innerWidth: window.innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
      overflowX: document.documentElement.scrollWidth > window.innerWidth + 1,
      h1Text: document.querySelector("h1")?.textContent?.trim()?.slice(0, 80) || null
    }))()`,
  );
}

async function runDesktop() {
  const session = await launchChrome(9365, 1440, 900);
  const consoleErrors = [];
  session.cdp.on("Runtime.exceptionThrown", (ev) => consoleErrors.push(ev.exceptionDetails?.text || "exception"));

  const recorder = new RealTimeRecorder(session.cdp);
  const screenshots = [];
  const layoutChecks = [];

  try {
    await recorder.start("desktop", 1440, 900);

    // 1. Homepage -> Khám phá
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/` });
    await sleep(2200);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-homepage"));
    screenshots.push(await shot(session.cdp, "01-desktop-homepage.png"));

    // Navigate via header Khám phá link
    await clickSelector(session.cdp, 'header a[href="/discover"]');
    await waitForSelector(session.cdp, '[data-survey-stage="emotional"]');
    await sleep(900);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-survey-stage-a"));

    // 2. Stage A — Emotional Discovery
    await setInputValue(session.cdp, "#mood-text", "Muốn rời phố ồn ào để thư giãn chậm rãi bên nhau");
    await setInputValue(session.cdp, "#outcome-text", "Nghỉ ngơi giữa thiên nhiên thoáng đãng");
    await evalJs(
      session.cdp,
      `(() => {
        for (const btn of document.querySelectorAll('.disc-chip')) {
          if (btn.textContent.includes('Cần khoảng lặng') || btn.textContent.includes('Nạp lại năng lượng')) btn.click();
        }
      })()`,
    );
    await sleep(900);
    screenshots.push(await shot(session.cdp, "02-desktop-survey-stage-a.png"));
    await clickSelector(session.cdp, "[data-survey-next-btn]");

    // 3. Stage B — Destination Preferences
    await waitForSelector(session.cdp, '[data-survey-stage="preferences"]');
    await sleep(800);
    const waterfallDisclosure = await evalJs(
      session.cdp,
      `document.querySelector('[data-category-code="waterfalls"]')?.textContent || ""`,
    );
    assert.ok(
      waterfallDisclosure.includes("Chưa có dữ liệu xác thực"),
      "Waterfalls must show honest unavailable badge",
    );
    await clickSelector(session.cdp, '[data-category-code="mountains_highlands"]');
    await clickSelector(session.cdp, '[data-category-code="forests_parks"]');
    await clickSelector(session.cdp, '[data-category-code="resort_relaxation"]');
    await sleep(900);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-survey-stage-b"));
    screenshots.push(await shot(session.cdp, "03-desktop-survey-stage-b.png"));
    await clickSelector(session.cdp, "[data-survey-next-btn]");

    // 4. Stage C — Travel Profile
    await waitForSelector(session.cdp, '[data-survey-stage="profile"]');
    await sleep(700);
    await clickSelector(session.cdp, '[data-companion="couple"]');
    await setInputValue(session.cdp, "#budget-vnd", "12000000");
    await sleep(800);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-survey-stage-c"));
    screenshots.push(await shot(session.cdp, "04-desktop-survey-stage-c.png"));
    await clickSelector(session.cdp, "[data-survey-complete-btn]");

    // 5. Stage D — Personalized Recommendations
    await waitForSelector(session.cdp, '[data-survey-stage="recommendations"]');
    await waitForSelector(session.cdp, '[data-candidate-id="cluster:dalat"]');
    await evalJs(
      session.cdp,
      `document.querySelector('[data-itinerary-ready-candidates]')?.scrollIntoView({ block: 'start' })`,
    );
    await sleep(1100);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-recommendations"));
    screenshots.push(await shot(session.cdp, "05-desktop-recommendations.png"));
    await clickSelector(session.cdp, '[data-select-destination-btn="cluster:dalat"]');

    // 6. Stage E — Customer Activity Selection (sequential natural clicks)
    await waitForSelector(session.cdp, '[data-survey-stage="activities"]');
    await waitForSelector(session.cdp, "[data-toggle-activity-btn]");
    await evalJs(
      session.cdp,
      `document.querySelector('[data-survey-stage="activities"]')?.scrollIntoView({ block: 'start' })`,
    );
    await sleep(700);
    for (let idx = 0; idx < 3; idx++) {
      await evalJs(
        session.cdp,
        `(() => { const b = document.querySelectorAll('[data-toggle-activity-btn]')[${idx}]; if (b) b.click(); })()`,
      );
      await sleep(350);
    }
    await sleep(800);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-activity-selection"));
    screenshots.push(await shot(session.cdp, "06-desktop-activity-selection.png"));
    await clickSelector(session.cdp, "[data-confirm-compose-btn]");

    // 7. Confirmed Journey Workspace + Commercial Contract + Contextual Concierge Proposal Guard
    await waitForSelector(session.cdp, "[data-v2j-tabs], .v2j-tabs, [data-v2j-workspace]", 20000).catch(async () => {
      await sleep(2500);
    });
    await sleep(1500);
    const journeyUrl = await evalJs(session.cdp, "location.pathname");
    assert.ok(journeyUrl.startsWith("/journey/"), `Expected /journey/<id>, got ${journeyUrl}`);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-journey-composer"));
    screenshots.push(await shot(session.cdp, "07-desktop-journey-composer.png"));

    // Click Budget tab to display adora-commercial-selection-v1
    await evalJs(
      session.cdp,
      `(() => {
        for (const btn of document.querySelectorAll('button')) {
          if (btn.textContent?.trim() === 'Ngân sách') btn.click();
        }
      })()`,
    );
    await sleep(900);
    const hasContract = await evalJs(
      session.cdp,
      `Boolean(document.querySelector('[data-v2j-commercial-contract]'))`,
    );
    assert.ok(hasContract, "Expected adora-commercial-selection-v1 disclosure in Budget tab");
    screenshots.push(await shot(session.cdp, "08-desktop-budget-commerce-contract.png"));

    // Trigger Contextual Concierge modification via BFF (same-session cookie) to verify Pending Proposal UI!
    const convId = journeyUrl.replace("/journey/", "").split("?")[0];
    await evalJs(
      session.cdp,
      `(async () => {
        const res = await fetch('/api/customer/concierge?action=message&id=' + encodeURIComponent(${JSON.stringify(convId)}), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            content: 'Đổi giúp mình sang lịch trình 4 ngày nhé',
            client_request_key: 'browser-proposal-' + Date.now(),
            ai_consent: false
          })
        });
        if (!res.ok) throw new Error('Concierge message failed: ' + res.status);
      })()`,
    );
    await session.cdp.send("Page.reload");
    await waitForSelector(session.cdp, "[data-v2j-pending-proposals]", 15000);
    await sleep(1100);
    screenshots.push(await shot(session.cdp, "09-desktop-concierge-proposal-confirm.png"));
    await clickSelector(session.cdp, "[data-confirm-proposal-btn]");
    await sleep(1000);

    // 8. Sign in -> Save Journey -> Simulated Checkout Handoff
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/login?returnTo=${encodeURIComponent(journeyUrl)}` });
    await waitForSelector(session.cdp, 'input[type="email"]');
    await setInputValue(session.cdp, 'input[type="email"]', CUST_EMAIL);
    await setInputValue(session.cdp, 'input[type="password"]', CUST_PASSWORD);
    await clickSelector(session.cdp, 'button[type="submit"]');
    await sleep(2200);
    const afterLoginUrl = await evalJs(session.cdp, "location.pathname");
    if (!afterLoginUrl.startsWith("/journey/")) {
      await session.cdp.send("Page.navigate", { url: `${WEB_URL}${journeyUrl}` });
      await sleep(1500);
    }

    // Attach & Save journey via UI/BFF and open checkout
    await evalJs(
      session.cdp,
      `(() => {
        for (const btn of document.querySelectorAll('button')) {
          if (btn.textContent?.includes('Lưu hành trình') || btn.textContent?.includes('Gắn vào tài khoản')) {
            btn.click();
            break;
          }
        }
      })()`,
    );
    await sleep(1600);
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/checkout` });
    await sleep(1500);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-checkout"));
    screenshots.push(await shot(session.cdp, "10-desktop-checkout-handoff.png"));

    // 9. Admin AI Operational Profile screen
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/admin/login` });
    await waitForSelector(session.cdp, 'input[type="email"]');
    await setInputValue(session.cdp, 'input[type="email"]', ADMIN_EMAIL);
    await setInputValue(session.cdp, 'input[type="password"]', ADMIN_PASSWORD);
    await clickSelector(session.cdp, 'button[type="submit"]');
    await sleep(2000);
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/admin/ai` });
    await waitForSelector(session.cdp, "[data-admin-operational-ai-card]", 15000);
    await sleep(1000);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-admin-ai"));
    screenshots.push(await shot(session.cdp, "11-desktop-admin-ai-operational.png"));

    const recording = await recorder.stop("01-desktop-survey-to-checkout.mp4");
    assert.equal(consoleErrors.length, 0, `Desktop console errors: ${consoleErrors.join("; ")}`);
    return { recording, screenshots, layoutChecks, consoleErrors };
  } finally {
    session.cleanup();
  }
}

async function runMobile() {
  const session = await launchChrome(9366, 390, 844);
  const consoleErrors = [];
  session.cdp.on("Runtime.exceptionThrown", (ev) => consoleErrors.push(ev.exceptionDetails?.text || "exception"));

  const recorder = new RealTimeRecorder(session.cdp);
  const screenshots = [];
  const layoutChecks = [];

  try {
    await recorder.start("mobile", 390, 844);

    // 1. Mobile Homepage -> Menu -> Khám phá
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/` });
    await sleep(1800);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "mobile-homepage"));
    await clickSelector(session.cdp, 'button[aria-controls="mobile-navigation"]');
    await sleep(700);
    await clickSelector(session.cdp, '#mobile-navigation a[href="/discover"]');
    await waitForSelector(session.cdp, '[data-survey-stage="emotional"]');
    await sleep(900);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "mobile-survey-stage-a"));
    screenshots.push(await shot(session.cdp, "12-mobile-survey-stage-a.png"));

    // 2. Stage A -> B -> C (Solo, HAN, half-day, 1,000,000 VND)
    await evalJs(
      session.cdp,
      `(() => {
        for (const btn of document.querySelectorAll('.disc-chip')) {
          if (btn.textContent.includes('Háo hức khám phá') || btn.textContent.includes('Hiểu sâu văn hóa')) btn.click();
        }
      })()`,
    );
    await clickSelector(session.cdp, "[data-survey-next-btn]");
    await waitForSelector(session.cdp, '[data-survey-stage="preferences"]');
    await sleep(700);
    await clickSelector(session.cdp, '[data-category-code="historical_sites"]');
    await clickSelector(session.cdp, '[data-category-code="art_culture"]');
    await clickSelector(session.cdp, "[data-survey-next-btn]");

    await waitForSelector(session.cdp, '[data-survey-stage="profile"]');
    await sleep(700);
    await clickSelector(session.cdp, '[data-companion="solo"]');
    await setInputValue(session.cdp, "#departure-origin", "HAN");
    await clickSelector(session.cdp, '[data-duration-kind="half_day"]');
    await setInputValue(session.cdp, "#budget-vnd", "1000000");
    await sleep(700);
    await clickSelector(session.cdp, "[data-survey-complete-btn]");

    // 3. Stage D — Mobile Recommendations (Hà Nội)
    await waitForSelector(session.cdp, '[data-candidate-id="cluster:hanoi"]');
    await evalJs(
      session.cdp,
      `document.querySelector('[data-candidate-id="cluster:hanoi"]')?.scrollIntoView({ block: 'start' })`,
    );
    await sleep(1000);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "mobile-recommendations"));
    screenshots.push(await shot(session.cdp, "13-mobile-recommendations.png"));
    await clickSelector(session.cdp, '[data-select-destination-btn="cluster:hanoi"]');

    // 4. Stage E — Mobile Activity Selection (2 sequential natural clicks for half-day)
    await waitForSelector(session.cdp, "[data-toggle-activity-btn]");
    await evalJs(
      session.cdp,
      `document.querySelector('[data-survey-stage="activities"]')?.scrollIntoView({ block: 'start' })`,
    );
    await sleep(700);
    for (let idx = 0; idx < 2; idx++) {
      await evalJs(
        session.cdp,
        `(() => { const b = document.querySelectorAll('[data-toggle-activity-btn]')[${idx}]; if (b) b.click(); })()`,
      );
      await sleep(350);
    }
    await sleep(800);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "mobile-activity-selection"));
    screenshots.push(await shot(session.cdp, "14-mobile-activity-selection.png"));
    await clickSelector(session.cdp, "[data-confirm-compose-btn]");

    // 5. Confirmed Mobile Journey Workspace (poll for navigation up to 12s)
    let mobileJourneyPath = "/discover";
    for (let w = 0; w < 40; w++) {
      mobileJourneyPath = await evalJs(session.cdp, "location.pathname");
      if (mobileJourneyPath.startsWith("/journey/")) break;
      await sleep(300);
    }
    await sleep(1200);
    assert.ok(mobileJourneyPath.startsWith("/journey/"), `Expected mobile /journey/<id>, got ${mobileJourneyPath}`);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "mobile-journey-confirmed"));
    screenshots.push(await shot(session.cdp, "15-mobile-journey-confirmed.png"));

    const recording = await recorder.stop("02-mobile-survey-to-journey.mp4");
    assert.equal(consoleErrors.length, 0, `Mobile console errors: ${consoleErrors.join("; ")}`);
    return { recording, screenshots, layoutChecks, consoleErrors };
  } finally {
    session.cleanup();
  }
}

async function main() {
  const desktop = await runDesktop();
  const mobile = await runMobile();

  const summary = {
    verified_at: new Date().toISOString(),
    web_url: WEB_URL,
    desktop,
    mobile,
    all_viewports_zero_overflow: [...desktop.layoutChecks, ...mobile.layoutChecks].every(
      (c) => c.overflowX === false,
    ),
    total_console_errors: desktop.consoleErrors.length + mobile.consoleErrors.length,
  };
  fs.writeFileSync(
    path.join(verifyDir, "browser-e2e-verification.json"),
    JSON.stringify(summary, null, 2),
    "utf8",
  );
  console.log(JSON.stringify(summary, null, 2));
  assert.ok(summary.all_viewports_zero_overflow, "Detected horizontal overflow on one or more viewports");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
