// ADORA V2.1-04 — Real-Chrome Desktop (1440x900) & Mobile (390x844) Browser Acceptance Suite
// Captures 5 separate H.264 MP4 recordings (A, B, C, D, E) + crisp PNG screenshots +
// J-01 minimal-change diff assertions + J-02 "Nửa ngày" assertions + overflow/CLS/image metrics
// into docs/reports/evidence/V2.1-04/ using local-only runtime defaults (zero external spend).

import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const WEB_URL = process.env.ADORA_WEB_URL || "http://127.0.0.1:3165";
const OUTPUT_DIR =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2.1-04";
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
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v2104-${tag}-`));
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
      { encoding: "utf8" },
    );
    if (ff.status !== 0) {
      throw new Error(`ffmpeg failed (${outFileName}): ${ff.stderr}`);
    }
    const verify = spawnSync(FFMPEG_EXE, ["-v", "error", "-i", outPath, "-f", "null", "-"], {
      encoding: "utf8",
    });
    if (verify.status !== 0) {
      throw new Error(`ffmpeg decode check failed (${outFileName}): ${verify.stderr}`);
    }
    fs.rmSync(this.framesDir, { recursive: true, force: true });
    const stat = fs.statSync(outPath);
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
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-chrome-v2104-${port}-`));
  const proc = spawn(
    CHROME_EXE,
    [
      "--headless=new",
      "--disable-gpu",
      "--no-sandbox",
      "--disable-dev-shm-usage",
      "--hide-scrollbars",
      `--remote-debugging-port=${port}`,
      `--user-data-dir=${userDataDir}`,
      `--window-size=${width},${height}`,
      "about:blank",
    ],
    { stdio: "ignore" },
  );
  let target = null;
  for (let i = 0; i < 40; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      const list = await res.json();
      target = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (target) break;
    } catch {}
    await sleep(200);
  }
  if (!target) {
    proc.kill();
    throw new Error(`Chrome failed to open DevTools on port ${port}`);
  }
  const cdp = new CdpSession(target.webSocketDebuggerUrl);
  await cdp.connect();
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("DOM.enable");
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 1,
    mobile: width < 600,
  });
  return {
    cdp,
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
    throw new Error(`JS Error: ${JSON.stringify(res.exceptionDetails)}`);
  }
  return res.result?.value;
}

async function waitForSelector(cdp, selector, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const found = await evalJs(cdp, `Boolean(document.querySelector(${JSON.stringify(selector)}))`);
    if (found) return;
    await sleep(220);
  }
  throw new Error(`Timed out waiting for selector: ${selector}`);
}

async function clickSelector(cdp, selector) {
  await waitForSelector(cdp, selector);
  await evalJs(
    cdp,
    `(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (!el) throw new Error(${JSON.stringify("Missing " + selector)});
      el.scrollIntoView({ block: "center", behavior: "instant" });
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
      if (!el) throw new Error(${JSON.stringify("Missing " + selector)});
      el.focus();
      const proto = el.tagName === "TEXTAREA"
        ? HTMLTextAreaElement.prototype
        : el.tagName === "SELECT"
          ? HTMLSelectElement.prototype
          : HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
      setter.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    })()`,
  );
}

async function shot(cdp, filename) {
  const res = await cdp.send("Page.captureScreenshot", { format: "png" });
  const out = path.join(shotsDir, filename);
  fs.writeFileSync(out, Buffer.from(res.data, "base64"));
  return { file: `screenshots/${filename}`, bytes: fs.statSync(out).size, sha256: sha256File(out) };
}

async function checkLayoutHealth(cdp, label) {
  return await evalJs(
    cdp,
    `(() => {
      const innerWidth = window.innerWidth;
      const scrollWidth = document.documentElement.scrollWidth;
      const h1 = document.querySelector("h1");
      const imgs = [...document.querySelectorAll("img")].map((img) => ({
        src: img.getAttribute("src") || "",
        complete: img.complete,
        naturalWidth: img.naturalWidth,
      }));
      const brokenImages = imgs.filter((i) => i.src && i.complete && i.naturalWidth === 0).length;
      return {
        label: ${JSON.stringify(label)},
        url: location.pathname,
        innerWidth,
        scrollWidth,
        overflowX: scrollWidth > innerWidth + 2,
        h1Text: h1 ? h1.textContent.trim().slice(0, 90) : null,
        imageCount: imgs.length,
        brokenImages,
      };
    })()`,
  );
}

async function runDesktopFlows() {
  const session = await launchChrome(9375, 1440, 900);
  const consoleErrors = [];
  session.cdp.on("Runtime.exceptionThrown", (ev) =>
    consoleErrors.push(ev.exceptionDetails?.text || "exception"),
  );
  session.cdp.on("Log.entryAdded", (ev) => {
    if (ev.entry?.level === "error") consoleErrors.push(ev.entry.text);
  });

  const recorder = new RealTimeRecorder(session.cdp);
  const screenshots = [];
  const layoutChecks = [];
  const recordings = {};

  try {
    // ===== RECORDING A: Homepage -> Complete Premium Survey (Stages A/B/C) =====
    await recorder.start("rec-a", 1440, 900);
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/` });
    await sleep(1800);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-homepage"));
    screenshots.push(await shot(session.cdp, "01-desktop-homepage.png"));

    await clickSelector(session.cdp, 'header a[href="/discover"]');
    await waitForSelector(session.cdp, '[data-survey-stage="emotional"]');
    await sleep(900);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-survey-stage-a"));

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

    await waitForSelector(session.cdp, '[data-survey-stage="preferences"]');
    await sleep(1000);
    // Verify V2.1-04 taxonomy correction & honest camping unavailable state
    const stageBCheck = await evalJs(
      session.cdp,
      `(() => ({
        waterfalls: document.querySelector('[data-category-code="waterfalls"]')?.textContent || "",
        camping: document.querySelector('[data-category-code="camping"]')?.textContent || "",
        visualCards: document.querySelectorAll('.disc-cat-media img').length,
      }))()`,
    );
    assert.ok(stageBCheck.waterfalls.includes("5"), `Expected waterfalls 5 places: ${stageBCheck.waterfalls}`);
    assert.ok(
      stageBCheck.camping.includes("Chưa có dữ liệu"),
      `Expected camping unavailable badge: ${stageBCheck.camping}`,
    );
    assert.ok(stageBCheck.visualCards >= 4, "Expected refined visual category cards on Stage B");

    await clickSelector(session.cdp, '[data-category-code="mountains_highlands"]');
    await clickSelector(session.cdp, '[data-category-code="waterfalls"]');
    await clickSelector(session.cdp, '[data-category-code="resort_relaxation"]');
    await sleep(900);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-survey-stage-b"));
    screenshots.push(await shot(session.cdp, "03-desktop-survey-stage-b.png"));
    await clickSelector(session.cdp, "[data-survey-next-btn]");

    await waitForSelector(session.cdp, '[data-survey-stage="profile"]');
    await sleep(700);
    await clickSelector(session.cdp, '[data-companion="couple"]');
    await setInputValue(session.cdp, "#budget-vnd", "12000000");
    await sleep(900);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-survey-stage-c"));
    screenshots.push(await shot(session.cdp, "04-desktop-survey-stage-c.png"));
    recordings.A_homepage_to_survey = await recorder.stop("01-desktop-homepage-to-survey.mp4");

    // ===== RECORDING B: Recommendations -> Activity Selection -> Confirmed Itinerary =====
    await recorder.start("rec-b", 1440, 900);
    await clickSelector(session.cdp, "[data-survey-complete-btn]");
    await waitForSelector(session.cdp, '[data-survey-stage="recommendations"]');
    await waitForSelector(session.cdp, '[data-candidate-id="cluster:dalat"]');
    await evalJs(
      session.cdp,
      `document.querySelector('[data-itinerary-ready-candidates]')?.scrollIntoView({ block: 'start' })`,
    );
    await sleep(1100);
    const recText = await evalJs(
      session.cdp,
      `document.querySelector('[data-candidate-id="cluster:dalat"]')?.textContent || ""`,
    );
    assert.ok(!recText.includes("/100"), `Should not expose raw heuristic /100 score: ${recText}`);
    assert.ok(!recText.includes("Pilot batch"), `Should not expose Pilot batch jargon: ${recText}`);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-recommendations"));
    screenshots.push(await shot(session.cdp, "05-desktop-recommendations.png"));
    await clickSelector(session.cdp, '[data-select-destination-btn="cluster:dalat"]');

    await waitForSelector(session.cdp, '[data-survey-stage="activities"]');
    await waitForSelector(session.cdp, "[data-toggle-activity-btn]");
    await evalJs(
      session.cdp,
      `document.querySelector('[data-survey-stage="activities"]')?.scrollIntoView({ block: 'start' })`,
    );
    await sleep(700);
    const actText = await evalJs(
      session.cdp,
      `document.querySelector('[data-eligible-activities-list]')?.textContent || ""`,
    );
    assert.ok(!actText.includes("· R2"), `Should not show developer tier R2 in activity card`);
    for (let idx = 0; idx < 3; idx++) {
      await evalJs(
        session.cdp,
        `(() => { const b = document.querySelectorAll('[data-toggle-activity-btn]')[${idx}]; if (b) b.click(); })()`,
      );
      await sleep(380);
    }
    await sleep(900);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-activity-selection"));
    screenshots.push(await shot(session.cdp, "06-desktop-activity-selection.png"));
    await clickSelector(session.cdp, "[data-confirm-compose-btn]");

    await waitForSelector(session.cdp, "[data-v2j-duration-label]", 20000);
    await sleep(1300);
    const journeyUrl = await evalJs(session.cdp, "location.pathname");
    assert.ok(journeyUrl.startsWith("/journey/"), `Expected /journey/<id>, got ${journeyUrl}`);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-journey-confirmed"));
    screenshots.push(await shot(session.cdp, "07-desktop-journey-confirmed.png"));
    recordings.B_recommendations_to_itinerary = await recorder.stop(
      "02-desktop-recommendations-to-itinerary.mp4",
    );

    // ===== RECORDING C: J-01 Concierge Minimal-Change Diff -> Explicit Confirmation =====
    await recorder.start("rec-c", 1440, 900);
    const convId = journeyUrl.replace("/journey/", "").split("?")[0];
    await evalJs(
      session.cdp,
      `(async () => {
        const res = await fetch('/api/customer/concierge?action=message&id=' + encodeURIComponent(${JSON.stringify(convId)}), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            content: 'Đổi giúp mình sang lịch trình 4 ngày nhé',
            client_request_key: 'v2104-diff-' + Date.now(),
            ai_consent: false
          })
        });
        if (!res.ok) throw new Error('Concierge message failed: ' + res.status);
      })()`,
    );
    await session.cdp.send("Page.reload");
    await waitForSelector(session.cdp, "[data-v2j-pending-proposals]", 15000);
    await waitForSelector(session.cdp, "[data-proposal-diff]", 15000);
    await sleep(1200);
    const diffCardText = await evalJs(
      session.cdp,
      `document.querySelector('[data-proposal-diff]')?.textContent || ""`,
    );
    assert.ok(
      diffCardText.includes("3 điểm đã chọn"),
      `J-01 diff must confirm 3 activities preserved verbatim (not 12!): ${diffCardText}`,
    );
    screenshots.push(await shot(session.cdp, "08-desktop-concierge-diff-proposal.png"));

    await clickSelector(session.cdp, "[data-confirm-proposal-btn]");
    await sleep(1400);
    const afterConfirmDuration = await evalJs(
      session.cdp,
      `document.querySelector('[data-v2j-duration-label]')?.textContent || ""`,
    );
    assert.ok(
      afterConfirmDuration.includes("4 ngày"),
      `Expected 4 ngày after confirming proposal, got: ${afterConfirmDuration}`,
    );
    screenshots.push(await shot(session.cdp, "09-desktop-concierge-confirmed-4days.png"));
    recordings.C_concierge_diff_confirm = await recorder.stop(
      "03-desktop-concierge-diff-confirm.mp4",
    );

    // ===== RECORDING E: Updated Checkout & Document / Admin Presentation =====
    await recorder.start("rec-e", 1440, 900);
    await evalJs(
      session.cdp,
      `(() => {
        for (const btn of document.querySelectorAll('button')) {
          if (btn.textContent?.trim() === 'Ngân sách') btn.click();
        }
      })()`,
    );
    await sleep(900);
    screenshots.push(await shot(session.cdp, "10-desktop-budget-editorial.png"));

    await session.cdp.send("Page.navigate", {
      url: `${WEB_URL}/login?returnTo=${encodeURIComponent(journeyUrl)}`,
    });
    await waitForSelector(session.cdp, 'input[type="email"]');
    await setInputValue(session.cdp, 'input[type="email"]', CUST_EMAIL);
    await setInputValue(session.cdp, 'input[type="password"]', CUST_PASSWORD);
    await clickSelector(session.cdp, 'button[type="submit"]');
    await sleep(2200);
    const afterLoginUrl = await evalJs(session.cdp, "location.pathname");
    if (!afterLoginUrl.startsWith("/journey/")) {
      await session.cdp.send("Page.navigate", { url: `${WEB_URL}${journeyUrl}` });
      await sleep(1400);
    }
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
    await sleep(1500);
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/checkout` });
    await sleep(1500);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-checkout"));
    screenshots.push(await shot(session.cdp, "11-desktop-checkout.png"));

    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/admin/login` });
    await waitForSelector(session.cdp, 'input[type="email"]');
    await setInputValue(session.cdp, 'input[type="email"]', ADMIN_EMAIL);
    await setInputValue(session.cdp, 'input[type="password"]', ADMIN_PASSWORD);
    await clickSelector(session.cdp, 'button[type="submit"]');
    await sleep(1800);
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/admin/ai` });
    await waitForSelector(session.cdp, "[data-admin-operational-ai-card]", 15000);
    await sleep(1000);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "desktop-admin-ai"));
    screenshots.push(await shot(session.cdp, "12-desktop-admin-ai.png"));
    recordings.E_checkout_and_admin = await recorder.stop("05-desktop-checkout-and-documents.mp4");

    assert.equal(consoleErrors.length, 0, `Desktop console errors: ${consoleErrors.join("; ")}`);
    return { recordings, screenshots, layoutChecks, consoleErrors };
  } finally {
    session.cleanup();
  }
}

async function runMobileFlow() {
  const session = await launchChrome(9376, 390, 844);
  const consoleErrors = [];
  session.cdp.on("Runtime.exceptionThrown", (ev) =>
    consoleErrors.push(ev.exceptionDetails?.text || "exception"),
  );

  const recorder = new RealTimeRecorder(session.cdp);
  const screenshots = [];
  const layoutChecks = [];

  try {
    // ===== RECORDING D: Mobile Survey + J-02 Half-Day Verification =====
    await recorder.start("rec-d", 390, 844);
    await session.cdp.send("Page.navigate", { url: `${WEB_URL}/` });
    await sleep(1600);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "mobile-homepage"));

    await clickSelector(session.cdp, 'button[aria-controls="mobile-navigation"]');
    await sleep(700);
    await clickSelector(session.cdp, '#mobile-navigation a[href="/discover"]');
    await waitForSelector(session.cdp, '[data-survey-stage="emotional"]');
    await sleep(900);
    const stageATop = await evalJs(
      session.cdp,
      `Math.round(document.querySelector('#mood-text')?.getBoundingClientRect().top || 9999)`,
    );
    layoutChecks.push({
      ...(await checkLayoutHealth(session.cdp, "mobile-survey-stage-a")),
      firstQuestionTopPx: stageATop,
    });
    screenshots.push(await shot(session.cdp, "13-mobile-survey-stage-a.png"));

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

    await waitForSelector(session.cdp, '[data-candidate-id="cluster:hanoi"]');
    await evalJs(
      session.cdp,
      `document.querySelector('[data-candidate-id="cluster:hanoi"]')?.scrollIntoView({ block: 'start' })`,
    );
    await sleep(1000);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "mobile-recommendations"));
    screenshots.push(await shot(session.cdp, "14-mobile-recommendations.png"));
    await clickSelector(session.cdp, '[data-select-destination-btn="cluster:hanoi"]');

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
      await sleep(360);
    }
    await sleep(900);
    layoutChecks.push(await checkLayoutHealth(session.cdp, "mobile-activity-selection"));
    screenshots.push(await shot(session.cdp, "15-mobile-activity-selection.png"));
    await clickSelector(session.cdp, "[data-confirm-compose-btn]");

    let mobileJourneyPath = "/discover";
    for (let w = 0; w < 40; w++) {
      mobileJourneyPath = await evalJs(session.cdp, "location.pathname");
      if (mobileJourneyPath.startsWith("/journey/")) break;
      await sleep(300);
    }
    await waitForSelector(session.cdp, "[data-v2j-duration-label]", 15000);
    await sleep(1100);
    assert.ok(mobileJourneyPath.startsWith("/journey/"), `Expected /journey/<id>, got ${mobileJourneyPath}`);
    const mobileDurationText = await evalJs(
      session.cdp,
      `document.querySelector('[data-v2j-duration-label]')?.textContent || ""`,
    );
    assert.ok(
      mobileDurationText.includes("Nửa ngày"),
      `J-02 Mobile half-day journey MUST display 'Nửa ngày', got: ${mobileDurationText}`,
    );
    layoutChecks.push(await checkLayoutHealth(session.cdp, "mobile-half-day-journey"));
    screenshots.push(await shot(session.cdp, "16-mobile-half-day-journey.png"));

    const recording = await recorder.stop("04-mobile-survey-and-half-day.mp4");
    assert.equal(consoleErrors.length, 0, `Mobile console errors: ${consoleErrors.join("; ")}`);
    return { recording, screenshots, layoutChecks, consoleErrors, mobileDurationText };
  } finally {
    session.cleanup();
  }
}

async function main() {
  const desktop = await runDesktopFlows();
  const mobile = await runMobileFlow();

  const allChecks = [...desktop.layoutChecks, ...mobile.layoutChecks];
  const summary = {
    verified_at: new Date().toISOString(),
    web_url: WEB_URL,
    recordings: {
      ...desktop.recordings,
      D_mobile_survey_and_half_day: mobile.recording,
    },
    desktop: {
      screenshots: desktop.screenshots,
      layoutChecks: desktop.layoutChecks,
      consoleErrors: desktop.consoleErrors,
    },
    mobile: {
      screenshots: mobile.screenshots,
      layoutChecks: mobile.layoutChecks,
      consoleErrors: mobile.consoleErrors,
      verified_half_day_label: mobile.mobileDurationText,
    },
    all_viewports_zero_overflow: allChecks.every((c) => c.overflowX === false),
    total_broken_images: allChecks.reduce((acc, c) => acc + (c.brokenImages || 0), 0),
    total_console_errors: desktop.consoleErrors.length + mobile.consoleErrors.length,
  };
  fs.writeFileSync(
    path.join(verifyDir, "browser-e2e-verification.json"),
    JSON.stringify(summary, null, 2),
    "utf8",
  );
  console.log(JSON.stringify(summary, null, 2));
  assert.ok(summary.all_viewports_zero_overflow, "Detected horizontal overflow");
  assert.equal(summary.total_broken_images, 0, "Detected broken images");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
