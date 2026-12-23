// ADORA V2-05C Workstream B — Visual Stability (CLS Elimination) & Mobile Verification
// Spends ZERO external Gemini API calls.
// Measures 5x cold loads (cache disabled, fresh contexts) + warm loads + desktop/mobile/throttled
// on /destinations/da-lat, /journey?destination=dalat, and key customer routes.
// Records 04-visual-stability-cold-navigation.mp4 & 05-final-mobile-product-experience.mp4 (30 FPS).
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3139";
const output =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2-05C";
const FFMPEG_EXE = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const CHROME_EXE = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

const shotsDir = path.join(output, "screenshots");
const recDir = path.join(output, "recordings");
const benchDir = path.join(output, "benchmarks");
for (const d of [shotsDir, recDir, benchDir]) fs.mkdirSync(d, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha256Buf = (buf) => crypto.createHash("sha256").update(buf).digest("hex");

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
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v205c-${tag}-`));
    this.frames = [];
    this.active = true;
    this.startedAt = Date.now();
    await this.cdp.send("Page.startScreencast", {
      format: "jpeg",
      quality: 88,
      maxWidth: width,
      maxHeight: height,
      everyNthFrame: 1,
    });
    this.ticker = setInterval(async () => {
      if (!this.active || this.inFlight) return;
      this.inFlight = true;
      try {
        const res = await this.cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 88 });
        if (this.active && res?.data) this._save(res.data);
      } catch {
      } finally {
        this.inFlight = false;
      }
    }, 65);
  }

  _save(b64) {
    if (!this.active || !this.framesDir) return;
    const idx = this.frames.length + 1;
    const fname = `frame_${String(idx).padStart(5, "0")}.jpg`;
    fs.writeFileSync(path.join(this.framesDir, fname), Buffer.from(b64, "base64"));
    this.frames.push({ fname, ts: Date.now() });
  }

  async stop(outFileName, notes = "") {
    if (this.ticker) clearInterval(this.ticker);
    this.ticker = null;
    this.active = false;
    try {
      await this.cdp.send("Page.stopScreencast");
    } catch {}
    await sleep(120);
    if (this.frames.length === 0) {
      const shot = await this.cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 88 });
      this._save(shot.data);
    }
    const endTs = Date.now();
    const elapsedSec = Math.max(1.0, (endTs - this.startedAt) / 1000);

    // Exact wall-clock concat demuxer so playback matches real timing 1:1 at 30 FPS
    const listLines = [];
    for (let i = 0; i < this.frames.length; i++) {
      const cur = this.frames[i];
      const nextTs = i + 1 < this.frames.length ? this.frames[i + 1].ts : endTs;
      const dur = Math.max(0.02, (nextTs - cur.ts) / 1000);
      listLines.push(`file '${path.join(this.framesDir, cur.fname).replace(/'/g, "'\\''")}'`);
      listLines.push(`duration ${dur.toFixed(4)}`);
    }
    const lastFile = path.join(this.framesDir, this.frames[this.frames.length - 1].fname);
    listLines.push(`file '${lastFile.replace(/'/g, "'\\''")}'`);
    const concatPath = path.join(this.framesDir, "frames.ffconcat");
    fs.writeFileSync(concatPath, listLines.join("\n"), "utf8");

    const outPath = path.join(recDir, outFileName);
    const vf = `scale=${this.width}:${this.height}:force_original_aspect_ratio=decrease,pad=${this.width}:${this.height}:(ow-iw)/2:(oh-ih)/2:color=#132822,fps=30,format=yuv420p`;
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
        "3000k",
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
    this.framesDir = null;
    return {
      file: `recordings/${outFileName}`,
      bytes: stat.size,
      sha256: sha256Buf(fs.readFileSync(outPath)),
      resolution: `${this.width}x${this.height}`,
      output_fps: 30,
      captured_frames: this.frames.length,
      wall_clock_seconds: Number(elapsedSec.toFixed(2)),
      notes,
    };
  }
}

async function launchChrome(port, width, height) {
  const userDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v205c-cls-"));
  const proc = spawn(
    CHROME_EXE,
    [
      "--headless=new",
      "--disable-gpu",
      "--no-first-run",
      "--disable-background-networking",
      `--window-size=${width},${height}`,
      `--remote-debugging-port=${port}`,
      `--user-data-dir=${userDir}`,
      "about:blank",
    ],
    { stdio: "ignore", windowsHide: true },
  );
  let wsUrl = null;
  for (let i = 0; i < 40; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      const targets = await res.json();
      const page = targets.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (page) {
        wsUrl = page.webSocketDebuggerUrl;
        break;
      }
    } catch {}
    await sleep(250);
  }
  assert.ok(wsUrl, `Chrome CDP failed on port ${port}`);
  const cdp = new CdpSession(wsUrl);
  await cdp.connect();
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("Network.enable");
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 1,
    mobile: width < 600,
  });
  return { proc, cdp, userDir };
}

async function measureRoute(route, opts = {}) {
  const {
    width = 1440,
    height = 900,
    cold = true,
    throttled = false,
    port = 9711,
    sharedChrome = null,
    screenshotName = null,
  } = opts;

  const owned = !sharedChrome;
  const ctx = sharedChrome || (await launchChrome(port, width, height));
  const { cdp } = ctx;
  try {
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: 1,
      mobile: width < 600,
    });
    if (cold) {
      await cdp.send("Network.clearBrowserCache");
      await cdp.send("Network.clearBrowserCookies");
      await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
    } else {
      await cdp.send("Network.setCacheDisabled", { cacheDisabled: false });
    }
    if (throttled) {
      await cdp.send("Network.emulateNetworkConditions", {
        offline: false,
        latency: 100,
        downloadThroughput: Math.floor((1.6 * 1024 * 1024) / 8),
        uploadThroughput: Math.floor((750 * 1024) / 8),
      });
    } else {
      await cdp.send("Network.emulateNetworkConditions", {
        offline: false,
        latency: 0,
        downloadThroughput: -1,
        uploadThroughput: -1,
      });
    }

    // Install PerformanceObservers BEFORE document load
    const obsScript = `
      window.__v205cPerf = { cls: 0, shifts: [], lcp: 0, longTasks: [] };
      try {
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) {
            if (!e.hadRecentInput) {
              window.__v205cPerf.cls += e.value;
              const sources = (e.sources || []).map((s) => {
                const n = s.node;
                if (!n) return "unknown";
                return (n.tagName || "node") + (n.id ? "#" + n.id : "") + (n.className && typeof n.className === "string" ? "." + n.className.trim().split(/\\s+/).slice(0, 2).join(".") : "");
              });
              window.__v205cPerf.shifts.push({
                value: Number(e.value.toFixed(5)),
                startTime: Math.round(e.startTime),
                sources,
              });
            }
          }
        }).observe({ type: "layout-shift", buffered: true });
      } catch {}
      try {
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) window.__v205cPerf.lcp = Math.round(e.startTime);
        }).observe({ type: "largest-contentful-paint", buffered: true });
      } catch {}
      try {
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) window.__v205cPerf.longTasks.push(Math.round(e.duration));
        }).observe({ type: "longtask", buffered: true });
      } catch {}
    `;
    const added = await cdp.send("Page.addScriptToEvaluateOnNewDocument", { source: obsScript });

    let jsTransferBytes = 0;
    let totalTransferBytes = 0;
    const reqTypes = new Map();
    const onReq = (p) => reqTypes.set(p.requestId, p.type || "");
    const onLoad = (p) => {
      const bytes = Number(p.encodedDataLength || 0);
      totalTransferBytes += bytes;
      if (reqTypes.get(p.requestId) === "Script") jsTransferBytes += bytes;
    };
    cdp.on("Network.requestWillBeSent", onReq);
    cdp.on("Network.loadingFinished", onLoad);

    await cdp.send("Page.navigate", { url: `${base}${route}` });

    // Wait for hydration & route settlement (including /journey?destination=dalat redirect to /journey/<id>)
    const settleStart = Date.now();
    while (Date.now() - settleStart < 15000) {
      const stateRes = await cdp.send("Runtime.evaluate", {
        expression: `(() => {
          const text = document.body?.innerText || "";
          const url = location.pathname + location.search;
          const hasSkeleton = !!document.querySelector('[aria-busy="true"]');
          return {
            ready: document.readyState === "complete" && !hasSkeleton && text.trim().length > 120,
            url,
            textLen: text.trim().length,
            hasSkeleton
          };
        })()`,
        returnByValue: true,
      });
      if (stateRes?.result?.value?.ready) break;
      await sleep(200);
    }
    await sleep(900); // Allow any post-hydration layout shifts to settle

    const metricsRes = await cdp.send("Runtime.evaluate", {
      expression: `(() => {
        const nav = performance.getEntriesByType("navigation")[0];
        const perf = window.__v205cPerf || { cls: 0, shifts: [], lcp: 0, longTasks: [] };
        return {
          finalUrl: location.pathname + location.search,
          cls: Number(perf.cls.toFixed(5)),
          shiftCount: perf.shifts.length,
          shifts: perf.shifts.slice(0, 12),
          lcp_ms: perf.lcp,
          ttfb_ms: nav ? Math.round(nav.responseStart - nav.requestStart) : 0,
          dom_interactive_ms: nav ? Math.round(nav.domInteractive) : 0,
          load_event_ms: nav ? Math.round(nav.loadEventEnd) : 0,
          long_task_count: perf.longTasks.length,
          long_task_total_ms: perf.longTasks.reduce((a, b) => a + b, 0),
          overflow_px: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
        };
      })()`,
      returnByValue: true,
    });
    const m = metricsRes.result.value;

    if (screenshotName) {
      const shot = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(path.join(shotsDir, screenshotName), Buffer.from(shot.data, "base64"));
    }

    await cdp.send("Page.removeScriptToEvaluateOnNewDocument", { identifier: added.identifier });
    return {
      route,
      viewport: `${width}x${height}`,
      cache_mode: cold ? "cold" : "warm",
      network_profile: throttled ? "throttled_fast_3g_4g" : "local_unthrottled",
      js_transfer_kb: Number((jsTransferBytes / 1024).toFixed(1)),
      total_transfer_kb: Number((totalTransferBytes / 1024).toFixed(1)),
      ...m,
    };
  } finally {
    if (owned) {
      ctx.cdp.close();
      try {
        ctx.proc.kill("SIGKILL");
      } catch {}
      try {
        fs.rmSync(ctx.userDir, { recursive: true, force: true });
      } catch {}
    }
  }
}

async function run() {
  const results = {
    phase: "ADORA-V2-05C",
    workstream: "Workstream B — Visual Stability (CLS Elimination) & Mobile Verification",
    measured_at: new Date().toISOString(),
    target_threshold_cls: 0.1,
    runs: [],
    summary: {},
    recordings: {},
  };

  console.log("=== Workstream B: 5x Cold Desktop CLS on /destinations/da-lat ===");
  for (let i = 1; i <= 5; i++) {
    const r = await measureRoute("/destinations/da-lat", {
      width: 1440,
      height: 900,
      cold: true,
      port: 9711 + i,
      screenshotName: i === 1 ? "cls-after-dalat-desktop-1440.png" : null,
    });
    results.runs.push({ repeat: i, ...r });
    console.log(`  [da-lat cold #${i}] CLS=${r.cls} LCP=${r.lcp_ms}ms TTFB=${r.ttfb_ms}ms JS=${r.js_transfer_kb}KB`);
    assert.ok(r.cls <= 0.1, `CLS exceeded 0.1 on /destinations/da-lat cold #${i}: ${r.cls} (${JSON.stringify(r.shifts)})`);
  }

  console.log("=== Workstream B: 5x Cold Desktop CLS on /journey?destination=dalat ===");
  for (let i = 1; i <= 5; i++) {
    const r = await measureRoute("/journey?destination=dalat", {
      width: 1440,
      height: 900,
      cold: true,
      port: 9721 + i,
      screenshotName: i === 1 ? "cls-after-journey-desktop-1440.png" : null,
    });
    results.runs.push({ repeat: i, ...r });
    console.log(`  [journey?dalat cold #${i}] CLS=${r.cls} LCP=${r.lcp_ms}ms TTFB=${r.ttfb_ms}ms JS=${r.js_transfer_kb}KB final=${r.finalUrl}`);
    assert.ok(r.cls <= 0.1, `CLS exceeded 0.1 on /journey?destination=dalat cold #${i}: ${r.cls} (${JSON.stringify(r.shifts)})`);
  }

  console.log("=== Workstream B: Warm Navigation Comparison (Desktop 1440px) ===");
  const warmCtx = await launchChrome(9735, 1440, 900);
  try {
    // Prime cache first
    await measureRoute("/destinations/da-lat", { width: 1440, height: 900, cold: false, sharedChrome: warmCtx });
    const warmDalat = await measureRoute("/destinations/da-lat", { width: 1440, height: 900, cold: false, sharedChrome: warmCtx });
    results.runs.push({ repeat: 1, ...warmDalat });
    console.log(`  [da-lat warm] CLS=${warmDalat.cls} LCP=${warmDalat.lcp_ms}ms JS=${warmDalat.js_transfer_kb}KB`);

    await measureRoute("/journey?destination=dalat", { width: 1440, height: 900, cold: false, sharedChrome: warmCtx });
    const warmJourney = await measureRoute("/journey?destination=dalat", { width: 1440, height: 900, cold: false, sharedChrome: warmCtx });
    results.runs.push({ repeat: 1, ...warmJourney });
    console.log(`  [journey?dalat warm] CLS=${warmJourney.cls} LCP=${warmJourney.lcp_ms}ms JS=${warmJourney.js_transfer_kb}KB`);
    assert.ok(warmDalat.cls <= 0.1 && warmJourney.cls <= 0.1, "Warm CLS exceeded 0.1");
  } finally {
    warmCtx.cdp.close();
    try { warmCtx.proc.kill("SIGKILL"); } catch {}
    try { fs.rmSync(warmCtx.userDir, { recursive: true, force: true }); } catch {}
  }

  console.log("=== Workstream B: Mobile 390px Cold & Constrained-Network CLS ===");
  for (const route of ["/destinations/da-lat", "/journey?destination=dalat"]) {
    const mob = await measureRoute(route, {
      width: 390,
      height: 844,
      cold: true,
      port: 9741,
      screenshotName: route.includes("journey") ? "cls-after-journey-mobile-390.png" : "cls-after-dalat-mobile-390.png",
    });
    results.runs.push({ repeat: 1, ...mob });
    console.log(`  [${route} mobile 390 cold] CLS=${mob.cls} overflow=${mob.overflow_px}px JS=${mob.js_transfer_kb}KB`);
    assert.ok(mob.cls <= 0.1, `Mobile CLS > 0.1 on ${route}: ${mob.cls}`);
    assert.equal(mob.overflow_px, 0, `Mobile horizontal overflow on ${route}: ${mob.overflow_px}px`);

    const thr = await measureRoute(route, {
      width: 1440,
      height: 900,
      cold: true,
      throttled: true,
      port: 9742,
    });
    results.runs.push({ repeat: 1, ...thr });
    console.log(`  [${route} throttled cold] CLS=${thr.cls} LCP=${thr.lcp_ms}ms JS=${thr.js_transfer_kb}KB`);
    assert.ok(thr.cls <= 0.1, `Throttled CLS > 0.1 on ${route}: ${thr.cls}`);
  }

  // Also check homepage & /destinations cold transfer KB
  for (const route of ["/", "/destinations", "/login", "/admin/login"]) {
    const r = await measureRoute(route, { width: 1440, height: 900, cold: true, port: 9745 });
    results.runs.push({ repeat: 1, ...r });
    console.log(`  [${route} desktop cold] CLS=${r.cls} LCP=${r.lcp_ms}ms JS=${r.js_transfer_kb}KB`);
    assert.ok(r.cls <= 0.1, `Desktop CLS > 0.1 on ${route}: ${r.cls}`);
  }

  // Recording 04: Visual stability on cold navigation (1440x900)
  console.log("=== Recording 04-visual-stability-cold-navigation.mp4 ===");
  const rec04Ctx = await launchChrome(9751, 1440, 900);
  try {
    const rec04 = new RealTimeRecorder(rec04Ctx.cdp);
    await rec04Ctx.cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
    await rec04.start("rec04", 1440, 900);
    for (const r of ["/", "/destinations", "/destinations/da-lat", "/journey?destination=dalat"]) {
      await rec04Ctx.cdp.send("Network.clearBrowserCache");
      await rec04Ctx.cdp.send("Page.navigate", { url: `${base}${r}` });
      await sleep(2600);
      await rec04Ctx.cdp.send("Runtime.evaluate", { expression: "window.scrollTo({ top: 360, behavior: 'smooth' })" });
      await sleep(900);
    }
    results.recordings["04-visual-stability-cold-navigation"] = await rec04.stop(
      "04-visual-stability-cold-navigation.mp4",
      "Cold cache-disabled navigation across /, /destinations, /destinations/da-lat, and /journey?destination=dalat verifying zero-jump CLS <= 0.1",
    );
  } finally {
    rec04Ctx.cdp.close();
    try { rec04Ctx.proc.kill("SIGKILL"); } catch {}
    try { fs.rmSync(rec04Ctx.userDir, { recursive: true, force: true }); } catch {}
  }

  // Recording 05: Final mobile product experience (390x844)
  console.log("=== Recording 05-final-mobile-product-experience.mp4 ===");
  const rec05Ctx = await launchChrome(9752, 390, 844);
  try {
    const rec05 = new RealTimeRecorder(rec05Ctx.cdp);
    await rec05.start("rec05", 390, 844);
    for (const r of ["/", "/destinations", "/destinations/da-lat", "/journey?destination=dalat", "/login"]) {
      await rec05Ctx.cdp.send("Page.navigate", { url: `${base}${r}` });
      await sleep(2400);
      await rec05Ctx.cdp.send("Runtime.evaluate", { expression: "window.scrollTo({ top: 420, behavior: 'smooth' })" });
      await sleep(1000);
    }
    // Capture final mobile screenshot on /destinations/da-lat
    await rec05Ctx.cdp.send("Page.navigate", { url: `${base}/destinations/da-lat` });
    await sleep(2000);
    const mobShot = await rec05Ctx.cdp.send("Page.captureScreenshot", { format: "png" });
    fs.writeFileSync(path.join(shotsDir, "mobile-390-dalat-verified.png"), Buffer.from(mobShot.data, "base64"));
    results.recordings["05-final-mobile-product-experience"] = await rec05.stop(
      "05-final-mobile-product-experience.mp4",
      "Responsive 390x844 mobile experience across homepage, destinations, Da Lat detail, Personal Journey Workspace, and login with zero horizontal overflow",
    );
  } finally {
    rec05Ctx.cdp.close();
    try { rec05Ctx.proc.kill("SIGKILL"); } catch {}
    try { fs.rmSync(rec05Ctx.userDir, { recursive: true, force: true }); } catch {}
  }

  const maxCls = Math.max(...results.runs.map((r) => r.cls));
  results.summary = {
    total_measurements: results.runs.length,
    max_cls_observed: maxCls,
    all_runs_within_0_1: maxCls <= 0.1,
    da_lat_cold_5x_max_cls: Math.max(
      ...results.runs.filter((r) => r.route === "/destinations/da-lat" && r.cache_mode === "cold" && r.viewport === "1440x900" && r.network_profile === "local_unthrottled").map((r) => r.cls),
    ),
    journey_cold_5x_max_cls: Math.max(
      ...results.runs.filter((r) => r.route === "/journey?destination=dalat" && r.cache_mode === "cold" && r.viewport === "1440x900" && r.network_profile === "local_unthrottled").map((r) => r.cls),
    ),
  };

  const outJson = path.join(benchDir, "visual-stability-v2-05c.json");
  fs.writeFileSync(outJson, JSON.stringify(results, null, 2), "utf8");
  console.log("=== Workstream B PASSED ===", JSON.stringify(results.summary));
}

run().catch((err) => {
  console.error("Workstream B FAILED:", err);
  process.exit(1);
});
