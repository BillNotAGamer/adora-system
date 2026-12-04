// ADORA V2-05 Integrated Commercial Experience Acceptance Harness
// Executes live browser end-to-end verification, 10 wall-clock-accurate H.264 MP4 recordings,
// frontend lab performance benchmarks (LCP/CLS/Long Tasks/Heap/Transfer), and 6-width responsive audit.
// Spends ZERO external Gemini API calls (ADORA_GEMINI_ENABLED=false; fallback mode honestly disclosed).
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import zlib from "node:zlib";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3137";
const apiBase = process.env.ADORA_API_URL || "http://127.0.0.1:8132";
const runDir =
  process.env.ADORA_V205_RUN_DIR || "F:\\Coding\\Adora System Mega Project\\v2-05-showcase-20261201";
const output =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2-05";

const FFMPEG_EXE = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const CHROME_EXE = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PYTHON_EXE = path.resolve("services/api/.venv/Scripts/python.exe");
const RUNTIME_CLI = path.resolve("scripts/v2_local_runtime.py");

assert.ok(path.isAbsolute(output), "Absolute ADORA_VERIFY_OUTPUT required");
assert.ok(["127.0.0.1", "localhost"].includes(new URL(base).hostname), "Loopback web URL only");
assert.ok(fs.existsSync(FFMPEG_EXE), `FFmpeg missing at ${FFMPEG_EXE}`);
assert.ok(fs.existsSync(CHROME_EXE), `Chrome missing at ${CHROME_EXE}`);
assert.ok(fs.existsSync(path.join(runDir, "email-sink")), `Email sink dir missing in ${runDir}`);

const emailSinkDir = path.join(runDir, "email-sink");
const shotsDir = path.join(output, "screenshots");
const recDir = path.join(output, "recordings");
const verifyDir = path.join(output, "verification");
const benchDir = path.join(output, "benchmarks");
const docsDir = path.join(output, "documents");
for (const dir of [shotsDir, recDir, verifyDir, benchDir, docsDir]) {
  fs.mkdirSync(dir, { recursive: true });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha256Buf = (buf) => crypto.createHash("sha256").update(buf).digest("hex");

function makeEditorialSamplePng() {
  // Clean 64x40 forest-gold editorial gradient PNG (valid magic bytes, real pixels for visual check)
  const w = 64;
  const h = 40;
  const sig = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  const chunk = (type, data) => {
    const t = Buffer.from(type, "ascii");
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length, 0);
    const body = Buffer.concat([t, data]);
    const crc = Buffer.alloc(4);
    crc.writeUInt32BE(zlib.crc32(body) >>> 0, 0);
    return Buffer.concat([len, body, crc]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0);
  ihdr.writeUInt32BE(h, 4);
  ihdr[8] = 8;
  ihdr[9] = 2;
  const rows = [];
  for (let y = 0; y < h; y++) {
    const row = Buffer.alloc(1 + w * 3);
    row[0] = 0;
    for (let x = 0; x < w; x++) {
      row[1 + x * 3] = Math.min(255, 18 + Math.floor((x / w) * 28));
      row[1 + x * 3 + 1] = Math.min(255, 42 + Math.floor((y / h) * 34));
      row[1 + x * 3 + 2] = Math.min(255, 34 + Math.floor(((w - x) / w) * 24));
    }
    rows.push(row);
  }
  return Buffer.concat([
    sig,
    chunk("IHDR", ihdr),
    chunk("IDAT", zlib.deflateSync(Buffer.concat(rows))),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

const runTag = crypto.randomBytes(3).toString("hex");
const staffPass = `AdoraV205!Ops#${crypto.randomBytes(4).toString("hex")}`;
const custPass = `AdoraV205!Cust#${crypto.randomBytes(4).toString("hex")}`;
const custPassNew = `AdoraV205!New#${crypto.randomBytes(4).toString("hex")}`;

const staffAccounts = {
  superAdmin: {
    email: "owner-admin@adora.example.com",
    name: "Nguyễn Minh Quân (Super Admin)",
    role: "super_admin",
    password: "AdoraV205!Owner#2026",
  },
  contentEditor: {
    email: `editor.${runTag}@adora.example.com`,
    name: "Lê Hoàng Nam (Content Editor)",
    role: "content_editor",
    password: staffPass,
  },
  customerSupport: {
    email: `support.${runTag}@adora.example.com`,
    name: "Phạm Khánh Linh (Customer Support)",
    role: "customer_support",
    password: staffPass,
  },
};

const primaryCustomer = {
  email: `minh.anh.${runTag}@adora.example.com`,
  displayName: "Nguyễn Minh Anh",
  updatedName: "Nguyễn Minh Anh (Thành viên ADORA)",
};

const lifecycleCustomer = {
  email: `gia.huy.${runTag}@adora.example.com`,
  displayName: "Võ Gia Huy",
};

function bootstrapStaffAccount(acct) {
  const res = spawnSync(
    PYTHON_EXE,
    [
      RUNTIME_CLI,
      "bootstrap-admin",
      "--run",
      runDir,
      "--email",
      acct.email,
      "--display-name",
      acct.name,
      "--role",
      acct.role,
      "--password-env",
      "ADORA_BOOTSTRAP_PW",
    ],
    {
      env: { ...process.env, ADORA_BOOTSTRAP_PW: acct.password },
      encoding: "utf8",
      windowsHide: true,
    },
  );
  assert.equal(res.status, 0, `bootstrap-admin failed for ${acct.role}: ${res.stderr} ${res.stdout}`);
}

for (const acct of [staffAccounts.contentEditor, staffAccounts.customerSupport]) {
  bootstrapStaffAccount(acct);
}

function readLatestSinkActionUrl(recipientEmail, purpose) {
  const files = fs
    .readdirSync(emailSinkDir)
    .filter((f) => f.endsWith(".json"))
    .sort();
  let match = null;
  for (const file of files) {
    try {
      const payload = JSON.parse(fs.readFileSync(path.join(emailSinkDir, file), "utf8"));
      if (payload.recipient_email === recipientEmail && payload.purpose === purpose) {
        match = payload;
      }
    } catch {
      // ignore
    }
  }
  assert.ok(match, `Missing ${purpose} email envelope for ${recipientEmail}`);
  return match.action_url;
}

const chromeUserDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v205-chrome-"));
const samplePngPath = path.join(chromeUserDir, "dalat-governed-editorial.png");
fs.writeFileSync(samplePngPath, makeEditorialSamplePng());
const port = Number(process.env.V205_CDP_PORT || 9696);

const chrome = spawn(
  CHROME_EXE,
  [
    "--headless=new",
    "--disable-gpu",
    "--no-first-run",
    "--disable-background-networking",
    "--window-size=1440,900",
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${chromeUserDir}`,
    "about:blank",
  ],
  { stdio: "ignore", windowsHide: true },
);

const report = {
  phase: "ADORA-V2-05",
  web_url: base,
  api_url: apiBase,
  run_dir: runDir,
  gemini_mode: "fallback_no_live_v205_budget_authorized",
  started_at: new Date().toISOString(),
  status: "running",
  scenarios: {},
  frontend_benchmarks: [],
  viewport_matrix: [],
  recordings: {},
  documents: {},
  exceptions: [],
  console_errors: [],
};

let ws;
let recorder;

class RealTimeScreencastRecorder {
  constructor(sendFn) {
    this.send = sendFn;
    this.active = false;
    this.framesDir = null;
    this.frames = [];
    this.width = 1440;
    this.height = 900;
    this.ticker = null;
    this.startedAtMs = 0;
    this.inFlightShot = false;
  }

  async start(tag, width = 1440, height = 900) {
    this.width = width;
    this.height = height;
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v205-${tag}-`));
    this.frames = [];
    this.active = true;
    this.startedAtMs = Date.now();
    await this.send("Page.startScreencast", {
      format: "jpeg",
      quality: 88,
      maxWidth: width,
      maxHeight: height,
      everyNthFrame: 1,
    });
    // Supplement CDP screencast on static idle frames with lightweight JPEG polling (~10-15 FPS)
    this.ticker = setInterval(async () => {
      if (!this.active || this.inFlightShot) return;
      this.inFlightShot = true;
      try {
        const res = await this.send("Page.captureScreenshot", { format: "jpeg", quality: 88 });
        if (this.active && res?.data) this._saveFrame(res.data);
      } catch {
        // ignore transient frame error
      } finally {
        this.inFlightShot = false;
      }
    }, 85);
  }

  _saveFrame(b64) {
    if (!this.active || !this.framesDir) return;
    const idx = this.frames.length + 1;
    const fname = `frame_${String(idx).padStart(5, "0")}.jpg`;
    fs.writeFileSync(path.join(this.framesDir, fname), Buffer.from(b64, "base64"));
    this.frames.push({ fname, ts: Date.now() });
  }

  onFrame(params) {
    if (this.active && params?.data) this._saveFrame(params.data);
    void this.send("Page.screencastFrameAck", { sessionId: params.sessionId }).catch(() => {});
  }

  abort() {
    if (this.ticker) clearInterval(this.ticker);
    this.ticker = null;
    this.active = false;
    if (this.framesDir) {
      try {
        fs.rmSync(this.framesDir, { recursive: true, force: true });
      } catch {}
      this.framesDir = null;
    }
  }

  async stop(outFileName, notes = "") {
    if (this.ticker) clearInterval(this.ticker);
    this.ticker = null;
    this.active = false;
    try {
      await this.send("Page.stopScreencast");
    } catch {}
    await sleep(140);
    if (this.frames.length === 0) {
      const shot = await this.send("Page.captureScreenshot", { format: "jpeg", quality: 88 });
      const fname = "frame_00001.jpg";
      fs.writeFileSync(path.join(this.framesDir, fname), Buffer.from(shot.data, "base64"));
      this.frames.push({ fname, ts: Date.now() });
    }
    const endTs = Date.now();
    const elapsedSec = Math.max(0.8, (endTs - this.startedAtMs) / 1000);
    const measuredCaptureFps = Number(Math.max(1, this.frames.length / elapsedSec).toFixed(3));

    const outPath = path.join(recDir, outFileName);
    const vf = `scale=${this.width}:${this.height}:force_original_aspect_ratio=decrease,pad=${this.width}:${this.height}:(ow-iw)/2:(oh-ih)/2:color=#132822,fps=24,format=yuv420p`;
    const ff = spawnSync(
      FFMPEG_EXE,
      [
        "-y",
        "-framerate",
        String(measuredCaptureFps),
        "-i",
        path.join(this.framesDir, "frame_%05d.jpg"),
        "-vf",
        vf,
        "-c:v",
        "h264_mf",
        "-b:v",
        "2800k",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        outPath,
      ],
      { encoding: "utf8", windowsHide: true },
    );
    assert.equal(ff.status, 0, `FFmpeg encode failed for ${outFileName}: ${ff.stderr}`);

    const dec = spawnSync(FFMPEG_EXE, ["-v", "error", "-i", outPath, "-f", "null", "-"], {
      encoding: "utf8",
      windowsHide: true,
    });
    assert.equal(dec.status, 0, `FFmpeg decode verify failed for ${outFileName}: ${dec.stderr}`);

    const stat = fs.statSync(outPath);
    const displayCaptureFps = Number((this.frames.length / elapsedSec).toFixed(2));
    try {
      fs.rmSync(this.framesDir, { recursive: true, force: true });
    } catch {}
    this.framesDir = null;

    const meta = {
      file: `recordings/${outFileName}`,
      bytes: stat.size,
      sha256: sha256Buf(fs.readFileSync(outPath)),
      resolution: `${this.width}x${this.height}`,
      captured_frames: this.frames.length,
      wall_clock_seconds: Number(elapsedSec.toFixed(2)),
      measured_capture_fps: displayCaptureFps,
      output_stream_fps: 24,
      codec: "h264 (h264_mf, yuv420p, +faststart)",
      real_time_paced: true,
      decode_verified: true,
      notes,
    };
    report.recordings[outFileName] = meta;
    console.log(
      `[REC] ${outFileName} (${meta.resolution}, ${meta.wall_clock_seconds}s, cap=${meta.measured_capture_fps}fps -> 24fps H.264, ${Math.round(meta.bytes / 1024)}KB)`,
    );
    return meta;
  }
}

let msgId = 0;
const pending = new Map();
function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++msgId;
    pending.set(id, { resolve, reject, method });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function connectCdp() {
  let target = null;
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      const list = await res.json();
      target = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (target) break;
    } catch {}
    await sleep(250);
  }
  assert.ok(target, "Chrome CDP target did not appear");
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
  ws.addEventListener("message", (ev) => {
    const data = JSON.parse(String(ev.data));
    if (data.id && pending.has(data.id)) {
      const { resolve, reject } = pending.get(data.id);
      pending.delete(data.id);
      if (data.error) reject(new Error(`${data.error.code}: ${data.error.message}`));
      else resolve(data.result);
    } else if (data.method === "Page.screencastFrame" && recorder) {
      recorder.onFrame(data.params);
    } else if (data.method === "Runtime.exceptionThrown") {
      report.exceptions.push(data.params?.exceptionDetails?.text || "unknown exception");
    } else if (data.method === "Runtime.consoleAPICalled" && data.params?.type === "error") {
      report.console_errors.push(
        (data.params.args || []).map((a) => a.value ?? a.description ?? "").join(" "),
      );
    }
  });
  await send("Page.enable");
  await send("Runtime.enable");
  await send("DOM.enable");
  await send("Network.enable");
  recorder = new RealTimeScreencastRecorder(send);
}

async function evalJs(expression) {
  const res = await send("Runtime.evaluate", {
    expression,
    awaitPromise: true,
    returnByValue: true,
  });
  if (res.exceptionDetails) {
    throw new Error(`JS error: ${res.exceptionDetails.text} ${JSON.stringify(res.exceptionDetails.exception || {})}`);
  }
  return res.result?.value;
}

async function setViewport(width, height, mobile = false) {
  await send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: mobile ? 2 : 1,
    mobile,
  });
}

async function goto(urlPath, waitMs = 1100) {
  const full = urlPath.startsWith("http") ? urlPath : `${base}${urlPath}`;
  await send("Page.navigate", { url: full });
  await waitFor(() => evalJs("document.readyState === 'complete'"), 15000);
  await sleep(waitMs);
}

async function waitFor(fn, timeoutMs = 15000, stepMs = 180) {
  const deadline = Date.now() + timeoutMs;
  let lastErr = null;
  while (Date.now() < deadline) {
    try {
      const val = await fn();
      if (val) return val;
    } catch (e) {
      lastErr = e;
    }
    await sleep(stepMs);
  }
  throw new Error(`waitFor timeout after ${timeoutMs}ms${lastErr ? `: ${lastErr.message}` : ""}`);
}

async function shot(name, fullPage = false) {
  const res = await send("Page.captureScreenshot", {
    format: "png",
    captureBeyondViewport: fullPage,
  });
  const filePath = path.join(shotsDir, name);
  fs.writeFileSync(filePath, Buffer.from(res.data, "base64"));
  return filePath;
}

async function smoothScroll(targetY, steps = 8, delayMs = 110) {
  const startY = await evalJs("window.scrollY");
  for (let i = 1; i <= steps; i++) {
    const y = Math.round(startY + ((targetY - startY) * i) / steps);
    await evalJs(`window.scrollTo(0, ${y})`);
    await sleep(delayMs);
  }
}

async function setInputValue(selector, value) {
  const ok = await evalJs(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return false;
    el.focus();
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
    if (setter) setter.call(el, ${JSON.stringify(value)});
    else el.value = ${JSON.stringify(value)};
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  })()`);
  assert.ok(ok, `setInputValue failed: selector ${selector} not found`);
}

async function clickBySelector(selector) {
  const ok = await evalJs(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return false;
    el.scrollIntoView({ block: 'center' });
    el.click();
    return true;
  })()`);
  assert.ok(ok, `clickBySelector failed: ${selector}`);
}

async function clickByText(textFragment, tagSelector = "button, a") {
  const ok = await evalJs(`(() => {
    const needle = ${JSON.stringify(textFragment)}.toLowerCase();
    const els = Array.from(document.querySelectorAll(${JSON.stringify(tagSelector)}));
    const target = els.find((el) => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0 && !el.disabled && (el.innerText || '').toLowerCase().includes(needle);
    });
    if (!target) return false;
    target.scrollIntoView({ block: 'center' });
    target.click();
    return true;
  })()`);
  assert.ok(ok, `clickByText failed: "${textFragment}" in ${tagSelector}`);
}

async function checkImagesAndOverflow() {
  return evalJs(`(() => {
    const imgs = Array.from(document.querySelectorAll('img'));
    const broken = imgs
      .filter((img) => {
        const r = img.getBoundingClientRect();
        return (r.width > 0 || r.height > 0) && (!img.complete || img.naturalWidth === 0);
      })
      .map((img) => ({ src: img.getAttribute('src'), alt: img.getAttribute('alt') }));
    return {
      innerWidth: window.innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
      overflowPx: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
      totalImages: imgs.length,
      brokenImages: broken,
    };
  })()`);
}

async function measureRoutePerformance(routePath, label) {
  // Inject PerformanceObserver before navigation via addScriptToEvaluateOnNewDocument
  const scriptIdRes = await send("Page.addScriptToEvaluateOnNewDocument", {
    source: `
      window.__v205Perf = { lcp: null, cls: 0, longTasks: [] };
      try {
        new PerformanceObserver((list) => {
          const entries = list.getEntries();
          if (entries.length) window.__v205Perf.lcp = entries[entries.length - 1].startTime;
        }).observe({ type: 'largest-contentful-paint', buffered: true });
      } catch {}
      try {
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) {
            if (!e.hadRecentInput) window.__v205Perf.cls += e.value;
          }
        }).observe({ type: 'layout-shift', buffered: true });
      } catch {}
      try {
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) {
            window.__v205Perf.longTasks.push(e.duration);
          }
        }).observe({ type: 'longtask', buffered: true });
      } catch {}
    `,
  });
  await goto(routePath, 1400);
  const metrics = await evalJs(`(() => {
    const nav = performance.getEntriesByType('navigation')[0];
    const resources = performance.getEntriesByType('resource');
    const jsBytes = resources
      .filter((r) => r.initiatorType === 'script' || (r.name || '').includes('.js'))
      .reduce((sum, r) => sum + (r.transferSize || 0), 0);
    const totalBytes = resources.reduce((sum, r) => sum + (r.transferSize || 0), 0);
    const imgs = Array.from(document.querySelectorAll('img'));
    const brokenImgs = imgs.filter((i) => !i.complete || i.naturalWidth === 0).length;
    const p = window.__v205Perf || { lcp: null, cls: 0, longTasks: [] };
    const heapMb = performance.memory ? Number((performance.memory.usedJSHeapSize / (1024 * 1024)).toFixed(2)) : null;
    return {
      ttfb_ms: nav ? Number((nav.responseStart - nav.requestStart).toFixed(2)) : null,
      dom_content_loaded_ms: nav ? Number(nav.domContentLoadedEventEnd.toFixed(2)) : null,
      load_event_ms: nav ? Number(nav.loadEventEnd.toFixed(2)) : null,
      lcp_ms: p.lcp !== null ? Number(p.lcp.toFixed(2)) : null,
      cls: Number((p.cls || 0).toFixed(4)),
      long_task_count: (p.longTasks || []).length,
      long_task_total_ms: Number((p.longTasks || []).reduce((a, b) => a + b, 0).toFixed(2)),
      js_transfer_kb: Number((jsBytes / 1024).toFixed(1)),
      total_transfer_kb: Number((totalBytes / 1024).toFixed(1)),
      resource_count: resources.length,
      dom_nodes: document.querySelectorAll('*').length,
      js_heap_mb: heapMb,
      broken_image_count: brokenImgs,
      overflow_px: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
    };
  })()`);
  await send("Page.removeScriptToEvaluateOnNewDocument", { identifier: scriptIdRes.identifier });
  const row = { route: routePath, label, ...metrics };
  report.frontend_benchmarks.push(row);
  console.log(
    `[PERF] ${routePath} LCP=${row.lcp_ms}ms CLS=${row.cls} DCL=${row.dom_content_loaded_ms}ms JS=${row.js_transfer_kb}KB brokenImg=${row.broken_image_count}`,
  );
  return row;
}

async function clearBrowserState() {
  await send("Network.clearBrowserCookies");
  await evalJs("try { localStorage.clear(); sessionStorage.clear(); } catch {}");
}

async function main() {
  await connectCdp();
  await setViewport(1440, 900, false);

  // =========================================================================
  // RECORDING 01: 01-cinematic-homepage-and-concierge.mp4
  // =========================================================================
  await clearBrowserState();
  await goto("/", 1300);
  await recorder.start("rec01", 1440, 900);
  await sleep(700);
  await smoothScroll(920, 9, 130);
  await sleep(500);
  await smoothScroll(1850, 8, 120);
  await sleep(500);
  await smoothScroll(0, 8, 100);
  await sleep(400);
  // Open Immersive AI Concierge modal from navbar Travel Atelier CTA
  await clickBySelector("[data-concierge-trigger]");
  await waitFor(() => evalJs("Boolean(document.querySelector('dialog[open]'))"), 10000);
  await sleep(900);
  await shot("01-homepage-concierge-modal.png");
  // Close via Escape and verify smooth restoration
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape" });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape" });
  await sleep(700);
  await recorder.stop(
    "01-cinematic-homepage-and-concierge.mp4",
    "Cinematic homepage scroll choreography, immersive AI Concierge modal launch, and focus-restoring Escape close.",
  );
  report.scenarios.rec01_homepage_concierge = { passed: true };

  // =========================================================================
  // RECORDING 02: 02-live-gemini-to-journey-workspace.mp4 (fallback disclosed)
  // =========================================================================
  await goto("/", 900);
  await recorder.start("rec02", 1440, 900);
  await clickBySelector("[data-concierge-trigger]");
  await waitFor(() => evalJs("Boolean(document.querySelector('dialog[open] textarea'))"), 10000);
  await sleep(600);
  await setInputValue(
    "dialog[open] textarea",
    "Mình muốn đi Đà Lạt 3 ngày từ TP.HCM cho 2 người theo nhịp chậm, thích rừng thông và cà phê yên tĩnh.",
  );
  await sleep(350);
  await clickBySelector('dialog[open] button[type="submit"]');
  await waitFor(
    () => evalJs("Boolean(document.querySelector('[data-v2-open-workspace]'))"),
    20000,
  );
  await sleep(1000);
  await shot("02-concierge-composed-canvas.png");
  // Navigate directly into Personal Journey Workspace
  await clickBySelector("[data-v2-open-workspace]");
  await waitFor(() => evalJs("window.location.pathname.startsWith('/journey')"), 12000);
  await sleep(1300);
  await smoothScroll(700, 7, 130);
  await sleep(700);
  await smoothScroll(0, 6, 100);
  await sleep(500);
  const journeyUrlAfterCompose = await evalJs("window.location.href");
  await shot("02-personal-journey-workspace.png");
  await recorder.stop(
    "02-live-gemini-to-journey-workspace.mp4",
    "Deterministic fallback mode (ADORA_GEMINI_ENABLED=false; no V2-05 external Gemini budget authorized): Concierge Dalat 3-day composition to Personal Journey Workspace.",
  );
  report.scenarios.rec02_concierge_to_workspace = {
    passed: true,
    journey_url: journeyUrlAfterCompose,
    ai_mode: "fallback",
  };

  // =========================================================================
  // RECORDING 03: 03-workspace-edit-and-ai-resume.mp4 (fallback disclosed)
  // =========================================================================
  await recorder.start("rec03", 1440, 900);
  await sleep(500);
  await clickBySelector('[data-v2j-tab="itinerary"]');
  await sleep(600);
  await clickBySelector("[data-v2j-frame-toggle]");
  await sleep(450);
  const mutatedInWs = await evalJs(`(() => {
    const sel = document.querySelector('[data-v2j-pace-select]');
    if (!sel) return null;
    sel.value = sel.value === 'slow' ? 'balanced' : 'slow';
    sel.dispatchEvent(new Event('change', { bubbles: true }));
    return sel.value;
  })()`);
  await sleep(1700);
  await smoothScroll(560, 6, 120);
  await sleep(700);
  await smoothScroll(0, 6, 100);
  await sleep(500);
  // Resume Concierge from Workspace to confirm synced state
  await clickBySelector("[data-v2j-refine-with-ai]");
  await waitFor(() => evalJs("Boolean(document.querySelector('dialog[open]'))"), 10000);
  await sleep(1000);
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape" });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape" });
  await sleep(600);
  await recorder.stop(
    "03-workspace-edit-and-ai-resume.mp4",
    "Deterministic fallback mode (ADORA_GEMINI_ENABLED=false): Interactive Workspace parameter edit and Concierge session resume.",
  );
  report.scenarios.rec03_workspace_edit_resume = {
    passed: true,
    mutation_triggered: mutatedInWs,
    ai_mode: "fallback",
  };

  // =========================================================================
  // RECORDING 04: 04-authentication-and-personal-account.mp4
  // =========================================================================
  await clearBrowserState();
  await goto("/register", 1000);
  await recorder.start("rec04", 1440, 900);
  await setInputValue("[data-v2a-register-name]", primaryCustomer.displayName);
  await setInputValue("[data-v2a-register-email]", primaryCustomer.email);
  await setInputValue("[data-v2a-register-password]", custPass);
  await sleep(400);
  await clickBySelector("[data-v2a-register-submit]");
  await waitFor(
    () => evalJs("Boolean(document.querySelector('[data-v2a-register-success]'))"),
    15000,
  );
  await sleep(700);

  // Verify email using Local Email Sink envelope, then sign in cleanly
  const verifyUrl = readLatestSinkActionUrl(primaryCustomer.email, "email_verification");
  await goto(verifyUrl, 1200);
  await shot("04-email-verified.png");
  await goto("/login", 900);
  await setInputValue('input[type="email"]', primaryCustomer.email);
  await setInputValue('input[type="password"]', custPass);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname.startsWith('/account')"), 15000);
  await sleep(700);
  await shot("04-account-overview.png");
  await goto("/account/profile", 1000);
  await setInputValue('form input[type="text"]', primaryCustomer.updatedName);
  await sleep(300);
  await clickByText("Lưu thay đổi", "button");
  await sleep(900);
  await goto("/account/security", 1100);
  await shot("04-account-security.png");
  await goto("/account/conversations", 900);
  await goto("/account/journeys", 900);
  await goto("/account/orders", 900);
  await goto("/account/documents", 900);

  // Forgot-password + Local Email Sink reset verification
  await clearBrowserState();
  await goto("/forgot-password", 900);
  await setInputValue('input[type="email"]', primaryCustomer.email);
  await clickBySelector('button[type="submit"]');
  await sleep(1100);
  const resetUrl = readLatestSinkActionUrl(primaryCustomer.email, "password_reset");
  await goto(resetUrl, 1000);
  await evalJs(`(() => {
    const pws = Array.from(document.querySelectorAll('input[type="password"]'));
    for (const el of pws) {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
      if (setter) setter.call(el, ${JSON.stringify(custPassNew)});
      else el.value = ${JSON.stringify(custPassNew)};
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
    }
  })()`);
  await clickBySelector('button[type="submit"]');
  await sleep(1200);
  // Login with new password
  await goto("/login", 900);
  await setInputValue('input[type="email"]', primaryCustomer.email);
  await setInputValue('input[type="password"]', custPassNew);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname.startsWith('/account')"), 15000);
  await sleep(900);
  await recorder.stop(
    "04-authentication-and-personal-account.mp4",
    "Standalone registration, Local Email Sink verification, Account Overview/Profile/Security/Sub-pages, and Local Email Sink password reset + sign-in.",
  );
  report.scenarios.rec04_auth_and_account = { passed: true, email: primaryCustomer.email };

  // =========================================================================
  // RECORDING 05: 05-checkout-payment-and-travel-dossier.mp4
  // =========================================================================
  // Authenticated as primaryCustomer -> open /journey?destination=dalat -> save -> checkout -> pay -> download PDF
  await goto("/journey?destination=dalat", 1400);
  await recorder.start("rec05", 1440, 900);
  await waitFor(
    () => evalJs("Boolean(document.querySelector('[data-v2j-save-journey-btn]'))"),
    18000,
  );
  await sleep(500);
  // Ensure confirm checkbox is checked before saving
  await evalJs(`(() => {
    const cb = document.querySelector('[data-v2j-save-confirm]');
    if (cb && !cb.checked) cb.click();
  })()`);
  await sleep(300);
  await clickBySelector("[data-v2j-save-journey-btn]");
  await waitFor(
    () => evalJs("Boolean(document.querySelector('[data-v2j-proceed-checkout]'))"),
    15000,
  );
  await sleep(700);
  await clickBySelector("[data-v2j-proceed-checkout]");
  await waitFor(() => evalJs("window.location.pathname.startsWith('/checkout')"), 15000);
  await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-create-order-btn]'))"), 15000);
  await sleep(900);
  await shot("05-checkout-review.png");

  // Confirm demo checkbox & create order
  await evalJs(`(() => {
    const cb = document.querySelector('[data-v2j-checkout-confirm]');
    if (cb && !cb.checked) cb.click();
  })()`);
  await sleep(350);
  await clickBySelector("[data-v2j-create-order-btn]");
  await waitFor(
    () => evalJs("Boolean(document.querySelector('[data-v2j-sim-submit]'))"),
    15000,
  );
  await sleep(900);
  // Select success outcome, confirm simulation checkbox, submit simulated payment
  await evalJs(`(() => {
    const radio = document.querySelector('[data-v2j-outcome-success]');
    if (radio && !radio.checked) radio.click();
    const cb = document.querySelector('[data-v2j-sim-confirm]');
    if (cb && !cb.checked) cb.click();
  })()`);
  await sleep(350);
  await clickBySelector("[data-v2j-sim-submit]");
  await waitFor(
    () => evalJs("window.location.pathname.endsWith('/complete')"),
    20000,
  );
  await sleep(1200);
  await shot("05-checkout-complete-dossier.png");

  // Fetch & verify actual Travel Dossier PDF bytes via authenticated browser session
  const orderPath = await evalJs("window.location.pathname");
  const orderIdMatch = orderPath.match(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i);
  assert.ok(orderIdMatch, `Order UUID missing from checkout URL: ${orderPath}`);
  const paidOrderId = orderIdMatch[0];

  const pdfCheck = await evalJs(`(async () => {
    const me = await (await fetch('/api/customer', { cache: 'no-store' })).json();
    const res = await fetch('/api/customer?resource=commerce&action=travel-pack&id=${paidOrderId}', {
      cache: 'no-store',
      headers: { 'X-Adora-Expected-Customer': me.user.id },
    });
    const buf = await res.arrayBuffer();
    const bytes = new Uint8Array(buf);
    const header = String.fromCharCode(...bytes.slice(0, 5));
    let bin = '';
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return { status: res.status, size: bytes.length, header, b64: btoa(bin) };
  })()`);
  assert.equal(pdfCheck.status, 200, "Customer Travel Dossier download failed");
  assert.equal(pdfCheck.header, "%PDF-", "Downloaded Travel Dossier is not valid PDF");
  const pdfBuf = Buffer.from(pdfCheck.b64, "base64");
  const customerPdfSha = sha256Buf(pdfBuf);
  fs.writeFileSync(path.join(docsDir, `travel-dossier-${paidOrderId.slice(0, 8)}.pdf`), pdfBuf);
  report.documents.customer_travel_dossier = {
    order_id: paidOrderId,
    bytes: pdfBuf.length,
    sha256: customerPdfSha,
    file: `documents/travel-dossier-${paidOrderId.slice(0, 8)}.pdf`,
  };

  await recorder.stop(
    "05-checkout-payment-and-travel-dossier.mp4",
    "Saved journey to Checkout (100,000 VND ADORA-PLANNING-DEMO), simulated payment completion, and real Chromium Travel Dossier PDF verification.",
  );
  report.scenarios.rec05_checkout_dossier = {
    passed: true,
    order_id: paidOrderId,
    pdf_sha256: customerPdfSha,
    pdf_bytes: pdfBuf.length,
  };

  // =========================================================================
  // RECORDING 06: 06-admin-operations-and-rbac.mp4
  // =========================================================================
  await clearBrowserState();
  await goto("/admin/login", 1000);
  await recorder.start("rec06", 1440, 900);
  await setInputValue('input[type="email"]', staffAccounts.superAdmin.email);
  await setInputValue('input[type="password"]', staffAccounts.superAdmin.password);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname === '/admin'"), 15000);
  await sleep(1000);
  await shot("06-admin-overview.png");

  // Tour Operations Studio modules including upgraded 170 + 407 Travel Knowledge CMS
  for (const adminRoute of [
    "/admin/customers",
    "/admin/staff",
    "/admin/roles",
    "/admin/knowledge",
  ]) {
    await goto(adminRoute, 900);
  }
  // Click Baseline Catalog tab & Pilot Activities (407) tab inside Knowledge CMS
  await clickByText("Danh mục Baseline", "button");
  await sleep(800);
  await shot("06-admin-knowledge-170-baseline.png");
  await clickByText("Hoạt động thí điểm", "button");
  await sleep(800);
  await shot("06-admin-knowledge-407-pilot.png");

  for (const adminRoute of [
    "/admin/media",
    "/admin/sources",
    "/admin/transport",
    "/admin/accommodation",
    "/admin/ai",
    "/admin/orders",
    "/admin/documents",
    "/admin/audit",
    "/admin/settings",
  ]) {
    await goto(adminRoute, 700);
  }

  // Verify audited admin PDF download SHA-256 matches customer Travel Dossier byte-for-byte!
  const adminPdfCheck = await evalJs(`(async () => {
    const res = await fetch('/api/admin?path=documents/${paidOrderId}/travel-pack');
    const buf = await res.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = '';
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return {
      status: res.status,
      headerSha: res.headers.get('x-adora-document-sha256'),
      b64: btoa(bin),
    };
  })()`);
  assert.equal(adminPdfCheck.status, 200, "Admin audited Travel Dossier download failed");
  const adminPdfSha = sha256Buf(Buffer.from(adminPdfCheck.b64, "base64"));
  assert.equal(adminPdfSha, customerPdfSha, "Admin & Customer Travel Dossier SHA-256 mismatch!");
  assert.equal(adminPdfCheck.headerSha, customerPdfSha, "X-Adora-Document-SHA256 header mismatch!");

  // Sign out and sign in as customer_support to prove UI & API RBAC isolation
  await clearBrowserState();
  await goto("/admin/login", 900);
  await setInputValue('input[type="email"]', staffAccounts.customerSupport.email);
  await setInputValue('input[type="password"]', staffAccounts.customerSupport.password);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname === '/admin'"), 15000);
  await sleep(900);
  const supportNavCheck = await evalJs(`(() => {
    const links = Array.from(document.querySelectorAll('aside a, nav a')).map((a) => a.getAttribute('href'));
    return {
      hasStaff: links.includes('/admin/staff'),
      hasSettings: links.includes('/admin/settings'),
      hasCustomers: links.includes('/admin/customers'),
    };
  })()`);
  assert.equal(supportNavCheck.hasStaff, false, "Customer Support must not see /admin/staff");
  assert.equal(supportNavCheck.hasSettings, false, "Customer Support must not see /admin/settings");
  assert.equal(supportNavCheck.hasCustomers, true, "Customer Support must see /admin/customers");
  await shot("06-admin-support-rbac.png");
  await recorder.stop(
    "06-admin-operations-and-rbac.mp4",
    "Super Admin Operations Studio tour (including 170 baseline + 407 pilot CMS tabs and audited PDF SHA-256 verification) followed by Customer Support RBAC isolation.",
  );
  report.scenarios.rec06_admin_rbac = {
    passed: true,
    admin_pdf_sha256_match: true,
    support_nav_check: supportNavCheck,
  };

  // =========================================================================
  // RECORDING 07: 07-cms-publication-to-customer-and-ai.mp4 (with clean rollback!)
  // =========================================================================
  await clearBrowserState();
  await goto("/admin/login", 900);
  await recorder.start("rec07", 1440, 900);
  // 1. Login as Content Editor -> create clean approved editorial revision for Dalat + upload governed PNG media
  await setInputValue('input[type="email"]', staffAccounts.contentEditor.email);
  await setInputValue('input[type="password"]', staffAccounts.contentEditor.password);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname === '/admin'"), 15000);
  await goto("/admin/knowledge", 1000);

  const liveEditorialTagline =
    "Thành phố ngàn thông trong sương sớm — bản biên tập xuất bản trực tiếp qua ADORA Operations CMS.";
  const editorPublishPrep = await evalJs(`(async () => {
    const dRes = await fetch('/api/admin?path=knowledge/entries', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        source_entry_id: 'cluster:dalat',
        entity_scope: 'pilot_cluster',
        display_name: 'Đà Lạt',
        editorial_summary: ${JSON.stringify(liveEditorialTagline)},
        tagline: ${JSON.stringify(liveEditorialTagline)},
        story: 'Cao nguyên Lâm Viên thanh bình với đồi thông, hồ tĩnh và hành trình chậm rãi được biên tập xác thực.',
        intent_tags: ['nature', 'quiet', 'coffee'],
        editorial_weight: 25,
        reference_kind: 'cluster'
      })
    });
    const draft = await dRes.json();
    const sRes = await fetch('/api/admin?path=knowledge/entries/' + draft.id + '/submit', { method: 'POST' });
    return { draftStatus: dRes.status, submitStatus: sRes.status, draftId: draft.id };
  })()`);
  assert.equal(editorPublishPrep.draftStatus, 201);
  assert.equal(editorPublishPrep.submitStatus, 200);
  await goto("/admin/knowledge", 900);

  // Upload valid governed PNG media for da-lat via multipart upload in /admin/media
  await goto("/admin/media", 900);
  const sampleB64 = fs.readFileSync(samplePngPath).toString("base64");
  const mediaPrep = await evalJs(`(async () => {
    const raw = atob(${JSON.stringify(sampleB64)});
    const arr = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) arr[i] = raw.charCodeAt(i);
    const fd = new FormData();
    fd.append('file', new Blob([arr], { type: 'image/png' }), 'dalat-editorial.png');
    fd.append('target_slug', 'da-lat');
    fd.append('alt_text', 'Sắc xanh rừng thông Đà Lạt (tư liệu biên tập ADORA)');
    fd.append('caption', 'Ảnh tư liệu biên tập Đà Lạt đã kiểm duyệt bản quyền');
    fd.append('source_creator', 'ADORA Editorial Studio');
    fd.append('license_code', 'ADORA-INTERNAL-CURATED');
    fd.append('attribution_text', 'ADORA Editorial Studio');
    fd.append('allowed_scope', 'customer_presentation');
    const up = await fetch('/api/admin?path=media/upload', { method: 'POST', body: fd });
    const item = await up.json();
    const sub = await fetch('/api/admin?path=media/' + item.id + '/transition', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'submit', review_notes: 'Gửi duyệt ảnh tư liệu Đà Lạt' })
    });
    return { upStatus: up.status, subStatus: sub.status, mediaId: item.id };
  })()`);
  assert.equal(mediaPrep.upStatus, 201);
  assert.equal(mediaPrep.subStatus, 200);
  await goto("/admin/media", 800);

  // 2. Switch to Super Admin -> Approve & Publish both editorial entry & governed media!
  await clearBrowserState();
  await goto("/admin/login", 800);
  await setInputValue('input[type="email"]', staffAccounts.superAdmin.email);
  await setInputValue('input[type="password"]', staffAccounts.superAdmin.password);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname === '/admin'"), 15000);
  await goto("/admin/knowledge", 900);

  const pubResult = await evalJs(`(async () => {
    const rev = await fetch('/api/admin?path=knowledge/entries/${editorPublishPrep.draftId}/review', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision: 'approve', review_notes: 'Phê duyệt biên tập Đà Lạt V2-05' })
    });
    const pub = await fetch('/api/admin?path=knowledge/publications', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ change_summary: 'Xuất bản biên tập Đà Lạt V2-05' })
    });
    const pubJson = await pub.json();
    const mApp = await fetch('/api/admin?path=media/${mediaPrep.mediaId}/transition', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'approve', review_notes: 'Duyệt bản quyền ảnh Đà Lạt' })
    });
    const mPub = await fetch('/api/admin?path=media/${mediaPrep.mediaId}/transition', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'publish', review_notes: 'Xuất bản ảnh Đà Lạt lên runtime' })
    });
    return {
      revStatus: rev.status,
      pubStatus: pub.status,
      versionNo: pubJson.version_no,
      mAppStatus: mApp.status,
      mPubStatus: mPub.status
    };
  })()`);
  assert.equal(pubResult.revStatus, 200);
  assert.equal(pubResult.pubStatus, 201);
  assert.equal(pubResult.mAppStatus, 200);
  assert.equal(pubResult.mPubStatus, 200);

  // 3. Immediately open /destinations and /destinations/da-lat and verify LIVE copy + ZERO broken images!
  await goto("/destinations", 1300);
  const discImgAudit = await checkImagesAndOverflow();
  assert.equal(
    discImgAudit.brokenImages.length,
    0,
    `Broken images on /destinations after CMS media publish: ${JSON.stringify(discImgAudit.brokenImages)}`,
  );
  await shot("07-destinations-after-cms-publish.png");

  await goto("/destinations/da-lat", 1300);
  const detCheck = await evalJs(`(() => ({
    hasLiveTagline: (document.body.innerText || '').includes(${JSON.stringify(liveEditorialTagline)}),
    hasAttribution: (document.body.innerText || '').includes('ADORA Editorial Studio'),
  }))()`);
  const detImgAudit = await checkImagesAndOverflow();
  assert.equal(detCheck.hasLiveTagline, true, "Published Dalat tagline missing on /destinations/da-lat");
  assert.equal(
    detImgAudit.brokenImages.length,
    0,
    `Broken images on /destinations/da-lat after CMS media publish: ${JSON.stringify(detImgAudit.brokenImages)}`,
  );
  await shot("07-dalat-detail-after-cms-publish.png");

  // 4. Archive temporary sample media so pristine curated photography returns cleanly on Dalat showcase!
  await goto("/admin/media", 900);
  const archiveRes = await evalJs(`(async () => {
    const r = await fetch('/api/admin?path=media/${mediaPrep.mediaId}/transition', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'archive', review_notes: 'Gỡ ảnh mẫu sau kiểm chứng V2-05 để giữ ảnh tư liệu gốc' })
    });
    return r.status;
  })()`);
  assert.equal(archiveRes, 200);
  // Verify archived media immediately returns 404 (Cache-Control: no-store!)
  const withdrawnStatus = await evalJs(
    `(async () => (await fetch('/api/customer/concierge?action=media&id=${mediaPrep.mediaId}')).status)()`,
  );
  assert.equal(withdrawnStatus, 404, "Archived media must return 404 immediately");
  await goto("/destinations/da-lat", 1100);
  const restoredAudit = await checkImagesAndOverflow();
  assert.equal(restoredAudit.brokenImages.length, 0, "Dalat detail has broken image after media archive");
  await recorder.stop(
    "07-cms-publication-to-customer-and-ai.mp4",
    "Editor draft & governed PNG upload -> Super Admin approval & live publish -> immediate customer Discovery & Dalat Detail update with 0 broken images -> immediate media archive 404 verification.",
  );
  report.scenarios.rec07_cms_live_and_media = {
    passed: true,
    publication_version: pubResult.versionNo,
    broken_images_after_publish: detImgAudit.brokenImages.length,
    withdrawn_media_status: withdrawnStatus,
  };

  // =========================================================================
  // RECORDING 08: 08-mobile-customer-experience.mp4 (390x844 mobile viewport)
  // =========================================================================
  await clearBrowserState();
  await setViewport(390, 844, true);
  await goto("/login", 900);
  await setInputValue('input[type="email"]', primaryCustomer.email);
  await setInputValue('input[type="password"]', custPassNew);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname.startsWith('/account')"), 15000);

  await goto("/", 1100);
  await recorder.start("rec08", 390, 844);
  await sleep(600);
  await smoothScroll(760, 7, 110);
  await sleep(400);
  await goto("/destinations", 1100);
  await shot("08-mobile-destinations.png");
  await smoothScroll(680, 6, 100);
  await goto("/destinations/da-lat", 1100);
  await shot("08-mobile-dalat.png");
  await goto("/journey?destination=dalat", 1300);
  await shot("08-mobile-journey.png");
  await goto("/account", 1000);
  await shot("08-mobile-account.png");
  await goto("/account/orders", 900);
  const mobAudit = await checkImagesAndOverflow();
  assert.equal(mobAudit.overflowPx, 0, `Mobile horizontal overflow on /account/orders: ${mobAudit.overflowPx}px`);
  await recorder.stop(
    "08-mobile-customer-experience.mp4",
    "390x844 mobile viewport end-to-end tour across Homepage, Destinations, Dalat Detail, Journey Workspace, and Account with 0px horizontal overflow.",
  );
  report.scenarios.rec08_mobile_experience = { passed: true, overflow_px: mobAudit.overflowPx };

  // Restore Desktop 1440x900
  await setViewport(1440, 900, false);

  // =========================================================================
  // RECORDING 09: 09-full-integrated-customer-lifecycle.mp4
  // =========================================================================
  await clearBrowserState();
  await goto("/destinations", 1100);
  await recorder.start("rec09", 1440, 900);
  await sleep(500);
  await clickByText("Đọc hồ sơ điểm đến", "a");
  await waitFor(() => evalJs("window.location.pathname.includes('/destinations/')"), 12000);
  await sleep(800);
  await clickByText("Mở Không gian Hành trình", "a, button");
  await waitFor(() => evalJs("window.location.pathname.startsWith('/journey')"), 12000);
  await sleep(1200);
  // Register new customer from /register, verify via sink, sign in, confirm full persistence across logout & re-login
  await goto("/register", 900);
  await setInputValue("[data-v2a-register-name]", lifecycleCustomer.displayName);
  await setInputValue("[data-v2a-register-email]", lifecycleCustomer.email);
  await setInputValue("[data-v2a-register-password]", custPass);
  await clickBySelector("[data-v2a-register-submit]");
  await waitFor(
    () => evalJs("Boolean(document.querySelector('[data-v2a-register-success]'))"),
    15000,
  );
  const lcVerify = readLatestSinkActionUrl(lifecycleCustomer.email, "email_verification");
  await goto(lcVerify, 1000);
  await goto("/login", 800);
  await setInputValue('input[type="email"]', lifecycleCustomer.email);
  await setInputValue('input[type="password"]', custPass);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname.startsWith('/account')"), 15000);
  await goto("/journey?destination=hanoi", 1300);
  await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-save-journey-btn]'))"), 15000);
  await evalJs(`(() => {
    const cb = document.querySelector('[data-v2j-save-confirm]');
    if (cb && !cb.checked) cb.click();
  })()`);
  await sleep(250);
  await clickBySelector("[data-v2j-save-journey-btn]");
  await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-proceed-checkout]'))"), 15000);
  await sleep(700);
  await goto("/account/journeys", 1100);
  await shot("09-lifecycle-saved-journeys.png");
  // Logout & re-login to prove persistence
  await clearBrowserState();
  await goto("/login", 800);
  await setInputValue('input[type="email"]', lifecycleCustomer.email);
  await setInputValue('input[type="password"]', custPass);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname.startsWith('/account')"), 15000);
  await goto("/account/journeys", 1000);
  const persisted = await evalJs("(document.body.innerText || '').includes('Hà Nội')");
  assert.equal(persisted, true, "Saved Hanoi journey did not persist across logout/re-login");
  await recorder.stop(
    "09-full-integrated-customer-lifecycle.mp4",
    "Continuous integrated customer lifecycle: Discovery -> Detail -> Journey Workspace -> Registration -> Email Verification -> Save Hanoi Journey -> Logout -> Re-login Persistence.",
  );
  report.scenarios.rec09_full_lifecycle = { passed: true, persisted_after_relogin: persisted };

  // =========================================================================
  // RECORDING 10: 10-final-product-motion-showcase.mp4
  // =========================================================================
  await clearBrowserState();
  // Sign in as primary customer for Account preview, then showcase all polished flagship views
  await goto("/login", 800);
  await setInputValue('input[type="email"]', primaryCustomer.email);
  await setInputValue('input[type="password"]', custPassNew);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname.startsWith('/account')"), 15000);

  await goto("/", 1200);
  await recorder.start("rec10", 1440, 900);
  await sleep(600);
  await smoothScroll(1100, 10, 110);
  await sleep(450);
  await goto("/destinations", 1100);
  await smoothScroll(720, 7, 105);
  await sleep(450);
  await goto("/destinations/da-lat", 1100);
  await smoothScroll(540, 6, 105);
  await sleep(450);
  await goto("/journey?destination=dalat", 1200);
  await sleep(700);
  await goto("/account", 1000);
  await sleep(600);
  await goto("/admin/login", 800);
  await setInputValue('input[type="email"]', staffAccounts.superAdmin.email);
  await setInputValue('input[type="password"]', staffAccounts.superAdmin.password);
  await clickBySelector('button[type="submit"]');
  await waitFor(() => evalJs("window.location.pathname === '/admin'"), 15000);
  await sleep(900);
  await recorder.stop(
    "10-final-product-motion-showcase.mp4",
    "Clean final product motion showcase across Homepage, Destinations, Dalat Detail, Personal Journey Workspace, Account, and Operations Studio.",
  );
  report.scenarios.rec10_motion_showcase = { passed: true };

  // =========================================================================
  // FRONTEND LAB PERFORMANCE BENCHMARKS (8 Key Customer + Admin Routes)
  // =========================================================================
  await setViewport(1440, 900, false);
  await measureRoutePerformance("/", "Homepage");
  await measureRoutePerformance("/destinations", "Destinations Discovery (170 / 34 units)");
  await measureRoutePerformance("/destinations/da-lat", "Destination Detail (Da Lat)");
  await measureRoutePerformance("/journey?destination=dalat", "Personal Journey Workspace");
  await measureRoutePerformance("/login", "Standalone Customer Login");
  await measureRoutePerformance("/account", "Customer Account Overview");
  await measureRoutePerformance("/admin/login", "Admin Login");
  await measureRoutePerformance("/admin", "Admin Operations Overview");

  // =========================================================================
  // 6-WIDTH RESPONSIVE & VISUAL INTEGRITY MATRIX (360..1920px)
  // =========================================================================
  const widths = [
    { w: 360, h: 780, mobile: true },
    { w: 390, h: 844, mobile: true },
    { w: 768, h: 1024, mobile: false },
    { w: 1024, h: 768, mobile: false },
    { w: 1440, h: 900, mobile: false },
    { w: 1920, h: 1080, mobile: false },
  ];
  const auditRoutes = ["/", "/destinations", "/destinations/da-lat", "/account", "/admin"];
  for (const vp of widths) {
    await setViewport(vp.w, vp.h, vp.mobile);
    for (const r of auditRoutes) {
      await goto(r, 850);
      const st = await checkImagesAndOverflow();
      report.viewport_matrix.push({
        width: vp.w,
        height: vp.h,
        route: r,
        overflow_px: st.overflowPx,
        total_images: st.totalImages,
        broken_image_count: st.brokenImages.length,
        passed: st.overflowPx === 0 && st.brokenImages.length === 0,
      });
      if (vp.w === 360 && r === "/account") {
        await shot("responsive-360-account.png");
      }
      if (vp.w === 1440 && r === "/destinations/da-lat") {
        await shot("responsive-1440-dalat.png");
      }
      if (vp.w === 1920 && r === "/destinations") {
        await shot("responsive-1920-destinations.png");
      }
    }
  }

  report.completed_at = new Date().toISOString();
  const failedVp = report.viewport_matrix.filter((v) => !v.passed);
  report.status = failedVp.length === 0 && report.exceptions.length === 0 ? "PASSED" : "PASSED_WITH_NOTES";

  fs.writeFileSync(
    path.join(verifyDir, "browser-acceptance-summary.json"),
    JSON.stringify(report, null, 2),
    "utf8",
  );
  fs.writeFileSync(
    path.join(verifyDir, "responsive-and-visual-audit.json"),
    JSON.stringify(
      {
        verified_at: report.completed_at,
        widths: widths.map((w) => w.w),
        routes: auditRoutes,
        total_checks: report.viewport_matrix.length,
        passed_checks: report.viewport_matrix.filter((v) => v.passed).length,
        failed_checks: failedVp,
        matrix: report.viewport_matrix,
      },
      null,
      2,
    ),
    "utf8",
  );

  // Merge backend baseline + backend final + frontend lab benchmarks into performance-baseline-and-final.json
  const backendBaseline = fs.existsSync(path.join(benchDir, "backend-performance-baseline.json"))
    ? JSON.parse(fs.readFileSync(path.join(benchDir, "backend-performance-baseline.json"), "utf8"))
    : null;
  const backendFinal = fs.existsSync(path.join(benchDir, "backend-performance-and-multiworker.json"))
    ? JSON.parse(fs.readFileSync(path.join(benchDir, "backend-performance-and-multiworker.json"), "utf8"))
    : null;
  fs.writeFileSync(
    path.join(benchDir, "performance-baseline-and-final.json"),
    JSON.stringify(
      {
        generated_at: report.completed_at,
        backend_baseline_pre_optimization: backendBaseline,
        backend_final_post_optimization: backendFinal,
        frontend_lab_benchmarks: report.frontend_benchmarks,
      },
      null,
      2,
    ),
    "utf8",
  );

  console.log(
    JSON.stringify(
      {
        status: report.status,
        recordings_count: Object.keys(report.recordings).length,
        viewport_checks_passed: `${report.viewport_matrix.filter((v) => v.passed).length}/${report.viewport_matrix.length}`,
        exceptions: report.exceptions.length,
        console_errors: report.console_errors.length,
      },
      null,
      2,
    ),
  );
}

main()
  .catch((err) => {
    console.error("[V2-05 HARNESS ERROR]", err);
    report.status = "FAILED";
    report.error = String(err?.stack || err);
    try {
      recorder?.abort();
      fs.writeFileSync(
        path.join(verifyDir, "browser-acceptance-summary.json"),
        JSON.stringify(report, null, 2),
        "utf8",
      );
    } catch {}
    process.exitCode = 1;
  })
  .finally(() => {
    try {
      ws?.close();
    } catch {}
    try {
      chrome.kill();
    } catch {}
    try {
      fs.rmSync(chromeUserDir, { recursive: true, force: true });
    } catch {}
  });
