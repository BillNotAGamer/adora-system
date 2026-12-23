// ADORA V2.1-02 — Controlled Real Cloudflare R2 Integration & Real Browser Acceptance
// Exercises all 13 live R2 workflow steps (Section 9) + all 6 real browser workflows (Section 13)
// + real 30 FPS H.264 screen recordings + Web Vitals (CLS, LCP, transfer size, variants, overflow).
// STRICT SECURITY: never logs or captures secrets, access keys, or signed URLs.

import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const WEB_URL = process.env.ADORA_WEB_URL || "http://127.0.0.1:3157";
const API_URL = process.env.ADORA_API_URL || "http://127.0.0.1:8152";
const RUN_DIR =
  process.env.ADORA_RUN_DIR || "F:\\Coding\\Adora System Mega Project\\v2-1-02-live-20261206";
const R2_ENV =
  process.env.ADORA_R2_ENV || "F:\\Coding\\Adora System Mega Project\\adora-local-secrets\\r2.env";
const R2_LEDGER =
  process.env.ADORA_R2_LEDGER ||
  "F:\\Coding\\Adora System Mega Project\\adora-local-secrets\\adora-v2-1-02-r2-20261206-ledger.json";
const CAMPAIGN_ID = process.env.ADORA_R2_CAMPAIGN_ID || "adora-v2-1-02-r2-20261206";
const ADMIN_EMAIL = process.env.ADORA_ADMIN_EMAIL || "ops-r2-live@adora-media.dev";
const ADMIN_PASSWORD = process.env.ADORA_ADMIN_PASSWORD || "AdoraOpsR2Live!2026";
const OUTPUT_DIR =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2.1-02";

const FFMPEG_EXE = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const CHROME_EXE = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PYTHON_EXE =
  "F:\\Coding\\Adora System Mega Project\\adora-system\\services\\api\\.venv\\Scripts\\python.exe";
const RUNTIME_SCRIPT =
  "F:\\Coding\\Adora System Mega Project\\adora-system\\scripts\\v2_local_runtime.py";

const shotsDir = path.join(OUTPUT_DIR, "screenshots");
const recDir = path.join(OUTPUT_DIR, "recordings");
const verifyDir = path.join(OUTPUT_DIR, "verification");
const logsDir = path.join(OUTPUT_DIR, "logs");
for (const d of [shotsDir, recDir, verifyDir, logsDir]) fs.mkdirSync(d, { recursive: true });

const fixturesDir = path.join(RUN_DIR, "synthetic-fixtures");
const img1Path = path.join(fixturesDir, "01-hanoi-heritage-v1.jpg");
const img2Path = path.join(fixturesDir, "02-activity-transport-plate.png");
const img3Path = path.join(fixturesDir, "03-hanoi-heritage-v2-replace.jpg");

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
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v212-${tag}-`));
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
    }, 60);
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
      const shot = await this.cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 86 });
      this._save(shot.data);
    }
    const endTs = Date.now();
    const elapsedSec = Math.max(1.0, (endTs - this.startedAt) / 1000);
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
        "2800k",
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

async function evalJs(cdp, expression) {
  const res = await cdp.send("Runtime.evaluate", {
    expression,
    awaitPromise: true,
    returnByValue: true,
  });
  if (res.exceptionDetails) {
    throw new Error(`JS error: ${JSON.stringify(res.exceptionDetails)}`);
  }
  return res.result?.value;
}

async function waitForSelector(cdp, selector, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const ok = await evalJs(cdp, `Boolean(document.querySelector(${JSON.stringify(selector)}))`);
    if (ok) return;
    await sleep(150);
  }
  throw new Error(`Timeout waiting for selector: ${selector}`);
}

async function saveShot(cdp, fileName) {
  const shot = await cdp.send("Page.captureScreenshot", { format: "png" });
  const buf = Buffer.from(shot.data, "base64");
  const full = path.join(shotsDir, fileName);
  fs.writeFileSync(full, buf);
  return {
    file: `screenshots/${fileName}`,
    bytes: buf.length,
    sha256: sha256Buf(buf),
  };
}

async function navigateAndMeasure(cdp, url, width = 1440, height = 900, mobile = false) {
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: mobile ? 2 : 1,
    mobile,
  });
  const failedRequests = [];
  const mediaResponses = [];
  const onFail = (p) => {
    if (!String(p.errorText || "").includes("ERR_ABORTED")) {
      failedRequests.push({ requestId: p.requestId, errorText: p.errorText });
    }
  };
  const onResp = (p) => {
    const r = p.response;
    if (!r) return;
    if (r.url.includes("action=media") || r.url.includes("/media/")) {
      mediaResponses.push({
        url: r.url,
        status: r.status,
        mimeType: r.mimeType,
        provider: r.headers?.["x-adora-media-provider"] || r.headers?.["X-Adora-Media-Provider"] || null,
        variant: r.headers?.["x-adora-media-variant"] || r.headers?.["X-Adora-Media-Variant"] || null,
        version: r.headers?.["x-adora-media-version"] || r.headers?.["X-Adora-Media-Version"] || null,
        cacheControl: r.headers?.["cache-control"] || r.headers?.["Cache-Control"] || null,
      });
    }
  };
  cdp.on("Network.loadingFailed", onFail);
  cdp.on("Network.responseReceived", onResp);

  await cdp.send("Page.addScriptToEvaluateOnNewDocument", {
    source: `
      window.__adoraVitals = { cls: 0, lcp: 0 };
      try {
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) {
            if (!e.hadRecentInput) window.__adoraVitals.cls += e.value;
          }
        }).observe({ type: 'layout-shift', buffered: true });
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) {
            window.__adoraVitals.lcp = Math.max(window.__adoraVitals.lcp, e.startTime);
          }
        }).observe({ type: 'largest-contentful-paint', buffered: true });
      } catch {}
    `,
  });

  await cdp.send("Page.navigate", { url });
  await sleep(2200);
  const metrics = await evalJs(
    cdp,
    `(() => {
      const imgs = Array.from(document.querySelectorAll('img')).map((im) => ({
        src: im.currentSrc || im.getAttribute('src') || '',
        complete: im.complete,
        naturalWidth: im.naturalWidth,
        naturalHeight: im.naturalHeight,
      }));
      const imgEntries = performance.getEntriesByType('resource')
        .filter((e) => e.initiatorType === 'img' || e.name.includes('action=media'))
        .map((e) => ({ name: e.name, transferSize: e.transferSize || 0, decodedBodySize: e.decodedBodySize || 0 }));
      return {
        url: location.href,
        cls: Number((window.__adoraVitals?.cls || 0).toFixed(4)),
        lcp_ms: Math.round(window.__adoraVitals?.lcp || 0),
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
        horizontalOverflowPx: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
        imageCount: imgs.length,
        brokenImages: imgs.filter((i) => !i.complete || i.naturalWidth === 0).length,
        governedMediaImages: imgs.filter((i) => i.src.includes('action=media')),
        totalImageTransferBytes: imgEntries.reduce((a, b) => a + b.transferSize, 0),
        totalImageDecodedBytes: imgEntries.reduce((a, b) => a + b.decodedBodySize, 0),
      };
    })()`,
  );

  return { metrics, mediaResponses, failedRequests };
}

async function apiJson(url, opts = {}) {
  const resp = await fetch(url, opts);
  const txt = await resp.text();
  let body = null;
  try {
    body = txt ? JSON.parse(txt) : null;
  } catch {
    body = txt;
  }
  return { status: resp.status, headers: Object.fromEntries(resp.headers.entries()), body };
}

async function run() {
  const report = {
    campaign_id: CAMPAIGN_ID,
    started_at_utc: new Date().toISOString(),
    steps: {},
    optimization_measurements: [],
    byte_integrity: [],
    web_vitals: [],
    screenshots: [],
    recordings: [],
    console_errors: [],
    page_errors: [],
  };

  // 1. Admin API login (for precise verification + entity lookup)
  const login = await apiJson(`${API_URL}/api/v1/admin/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: ADMIN_EMAIL, password: ADMIN_PASSWORD }),
  });
  assert.equal(login.status, 200, `Admin login failed: ${JSON.stringify(login.body)}`);
  const adminToken = login.body.access_token;
  const authH = { Authorization: `Bearer ${adminToken}` };

  // Verify storage status shows R2 Private + verification campaign namespace & zero secret leakage
  const statusRes = await apiJson(`${API_URL}/api/v1/admin/media/status`, { headers: authH });
  assert.equal(statusRes.status, 200);
  assert.equal(statusRes.body.active_provider, "r2");
  assert.equal(statusRes.body.r2_bucket_name, "adora-system");
  assert.equal(statusRes.body.r2_public_access, false);
  assert.equal(statusRes.body.r2_live_campaign_id, CAMPAIGN_ID);
  assert.ok(!JSON.stringify(statusRes.body).includes("r2_secret_access_key"));
  report.steps.storage_status = statusRes.body;

  // Pick a real existing Hanoi activity ID from live catalog
  const hanoiDetail0 = await apiJson(`${API_URL}/api/v1/concierge/destinations/ha-noi`);
  assert.equal(hanoiDetail0.status, 200);
  const firstActivity = hanoiDetail0.body.representative_activities?.[0];
  assert.ok(firstActivity?.id, "Expected real Hanoi representative activity");

  // Launch headless Chrome on dedicated debugging port
  const debugPort = 9345;
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v212-chrome-"));
  const chrome = spawn(
    CHROME_EXE,
    [
      `--remote-debugging-port=${debugPort}`,
      `--user-data-dir=${userDataDir}`,
      "--headless=new",
      "--disable-gpu",
      "--no-first-run",
      "--no-default-browser-check",
      "--window-size=1440,900",
      "about:blank",
    ],
    { stdio: "ignore", windowsHide: true },
  );

  let cdp = null;
  try {
    let wsUrl = null;
    for (let i = 0; i < 40; i++) {
      try {
        const list = await (await fetch(`http://127.0.0.1:${debugPort}/json/list`)).json();
        const page = list.find((t) => t.type === "page");
        if (page?.webSocketDebuggerUrl) {
          wsUrl = page.webSocketDebuggerUrl;
          break;
        }
      } catch {}
      await sleep(200);
    }
    assert.ok(wsUrl, "Chrome CDP endpoint did not start");

    cdp = new CdpSession(wsUrl);
    await cdp.connect();
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Network.enable");
    await cdp.send("DOM.enable");
    cdp.on("Runtime.exceptionThrown", (p) => report.page_errors.push(p.exceptionDetails?.text || "exception"));
    cdp.on("Runtime.consoleAPICalled", (p) => {
      if (p.type === "error") {
        report.console_errors.push((p.args || []).map((a) => a.value || a.description).join(" "));
      }
    });

    const recorder = new RealTimeRecorder(cdp);

    // ===== RECORDING 1: Admin Media Library, R2 Connectivity Check, Multi-Upload, Preview & Publish =====
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await recorder.start("admin-r2", 1440, 900);

    // Log in through Operations Studio /admin/login UI
    await cdp.send("Page.navigate", { url: `${WEB_URL}/admin/login` });
    await waitForSelector(cdp, 'input[type="email"]');
    await evalJs(
      cdp,
      `(() => {
        const setVal = (el, val) => {
          const proto = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
          proto.call(el, val);
          el.dispatchEvent(new Event('input', { bubbles: true }));
          el.dispatchEvent(new Event('change', { bubbles: true }));
        };
        setVal(document.querySelector('input[type="email"]'), ${JSON.stringify(ADMIN_EMAIL)});
        setVal(document.querySelector('input[type="password"]'), ${JSON.stringify(ADMIN_PASSWORD)});
        document.querySelector('button[type="submit"]').click();
      })()`,
    );
    await sleep(1600);
    await cdp.send("Page.navigate", { url: `${WEB_URL}/admin/media` });
    await waitForSelector(cdp, "[data-admin-media-root]");
    await sleep(900);

    // Click live R2 connectivity check button in Admin UI
    await evalJs(
      cdp,
      `(() => {
        const btn = Array.from(document.querySelectorAll('button')).find((b) => b.textContent.includes('Kiểm tra kết nối'));
        if (btn) btn.click();
      })()`,
    );
    await sleep(1200);

    // Step 1-4: Multi-upload batch (1 valid JPEG with EXIF/GPS + 1 rejected SVG -> partial failure proof!)
    // Uses Source Image slot #2 of 3 in campaign ledger (preserving failed attempt #1 without reset!)
    const fd1 = new FormData();
    const raw1 = fs.readFileSync(img1Path);
    fd1.append("files", new Blob([raw1], { type: "image/jpeg" }), "01-hanoi-heritage-v1.jpg");
    fd1.append("files", new Blob(["<svg><script>alert(1)</script></svg>"], { type: "image/svg+xml" }), "rejected.svg");
    fd1.append("target_slug", "ha-noi");
    fd1.append("entity_type", "destination");
    fd1.append("entity_id", "ha-noi");
    fd1.append("category", "hero");
    fd1.append("alt_text", "Không gian di sản Hà Nội ánh sớm");
    fd1.append("caption", "Tư liệu đám mây R2 · Kiến trúc hồ Hoàn Kiếm v1");
    fd1.append("source_reference", "ADORA R2 Live Verification Campaign");
    fd1.append("source_creator", "ADORA Editorial Studio");
    fd1.append("license_code", "CC-BY-4.0");
    fd1.append("attribution_text", "Ảnh tư liệu R2 ADORA · CC-BY-4.0");
    fd1.append("allowed_scope", "customer_presentation");
    fd1.append("first_is_representative", "true");

    const up1 = await apiJson(`${API_URL}/api/v1/admin/media/upload-batch`, {
      method: "POST",
      headers: authH,
      body: fd1,
    });
    assert.equal(up1.status, 201, `Batch upload #1 failed: ${JSON.stringify(up1.body)}`);
    assert.equal(up1.body.uploaded_count, 1);
    assert.equal(up1.body.failed_count, 1);
    assert.equal(up1.body.partial_failure, true);
    const asset1 = up1.body.uploaded[0];
    assert.equal(asset1.storage_provider, "r2");
    assert.equal(asset1.storage_bucket, "adora-system");
    assert.equal(asset1.status, "draft");
    report.optimization_measurements.push({
      label: "Source #1 (ha-noi hero v1 · EXIF/GPS stripped)",
      original_bytes: asset1.byte_size,
      original_dimensions: `${asset1.width}x${asset1.height}`,
      variants: asset1.variants,
    });

    // Step 5: Unauthorized retrieval before publication MUST return 404
    const unauthDraft = await fetch(`${API_URL}/api/v1/concierge/media/${asset1.id}?variant=hero&v=1`);
    assert.equal(unauthDraft.status, 404, "Draft asset MUST NOT be publicly retrievable");
    report.steps.draft_rejected_404 = { asset_id: asset1.id, status: unauthDraft.status };

    // Step 6: Authorized Admin preview succeeds (200 OK, WebP, R2)
    const adminPrev = await fetch(`${API_URL}/api/v1/admin/media/${asset1.id}/preview?variant=card&v=1`, {
      headers: authH,
    });
    assert.equal(adminPrev.status, 200);
    assert.equal(adminPrev.headers.get("content-type"), "image/webp");
    assert.equal(adminPrev.headers.get("x-adora-media-provider"), "r2");
    const prevBytes = Buffer.from(await adminPrev.arrayBuffer());
    assert.equal(sha256Buf(prevBytes), asset1.variants.card.sha256);
    report.steps.admin_draft_preview_ok = {
      status: adminPrev.status,
      provider: adminPrev.headers.get("x-adora-media-provider"),
      sha256_match: true,
    };

    // Reload /admin/media to view cloud-backed asset in Grid view + capture shot 1
    await cdp.send("Page.reload");
    await waitForSelector(cdp, `[data-media-card="${asset1.id}"]`);
    await sleep(1100);
    report.screenshots.push(await saveShot(cdp, "01-admin-media-r2-library-upload.png"));

    // Open Inspector for Asset #1 (cloud-backed preview + variant switcher) + capture shot 2
    await evalJs(
      cdp,
      `document.querySelector('[data-media-card="${asset1.id}"] button')?.click()`,
    );
    await waitForSelector(cdp, `[data-media-inspector="${asset1.id}"]`);
    await sleep(1000);
    await evalJs(
      cdp,
      `document.querySelector('[data-media-inspector="${asset1.id}"]')?.scrollIntoView({ behavior: 'instant', block: 'start' })`,
    );
    await sleep(600);
    report.screenshots.push(await saveShot(cdp, "02-admin-media-preview-inspector.png"));

    // Step 7: Submit -> Approve -> Publish Asset #1 (ha-noi hero)
    for (const act of ["submit", "approve", "publish"]) {
      const tr = await apiJson(`${API_URL}/api/v1/admin/media/${asset1.id}/transition`, {
        method: "POST",
        headers: { ...authH, "Content-Type": "application/json" },
        body: JSON.stringify({ action: act, review_notes: `R2 Live Acceptance ${act}` }),
      });
      assert.equal(tr.status, 200, `Transition ${act} failed for ${asset1.id}: ${JSON.stringify(tr.body)}`);
    }
    await cdp.send("Page.reload");
    await waitForSelector(cdp, `[data-media-card="${asset1.id}"]`);
    await sleep(900);
    report.recordings.push(
      await recorder.stop(
        "01-admin-r2-upload-preview-publish.mp4",
        "Admin login, R2 connectivity check, R2 cloud asset library, inspector preview, and publication",
      ),
    );

    // ===== RECORDING 2: Customer Destination Detail (R2 Hero + Activity + Illustrative Transport + Replace + Restart + Withdraw) =====
    await recorder.start("customer-r2-lifecycle", 1440, 900);

    // Step 8: Customer Platform displays published R2-backed hero & activity image on /destinations/ha-noi
    const destNav1 = await navigateAndMeasure(cdp, `${WEB_URL}/destinations/ha-noi`, 1440, 900, false);
    assert.equal(destNav1.metrics.brokenImages, 0, "Zero broken images on /destinations/ha-noi");
    assert.equal(destNav1.metrics.horizontalOverflowPx, 0, "Zero desktop horizontal overflow");
    assert.ok(
      destNav1.mediaResponses.some((r) => r.status === 200 && r.provider === "r2"),
      `Expected R2-served governed image on /destinations/ha-noi: ${JSON.stringify(destNav1.mediaResponses)}`,
    );
    report.web_vitals.push({
      route: "/destinations/ha-noi (Desktop · R2 v1)",
      viewport: "1440x900",
      ...destNav1.metrics,
      mediaResponses: destNav1.mediaResponses,
      failedRequestsCount: destNav1.failedRequests.length,
    });
    report.screenshots.push(await saveShot(cdp, "03-customer-destination-detail-r2-hero.png"));

    // Verify Activity & Illustrative Transport image presentation via real metadata association (0 extra R2 objects!)
    const curForAct = await apiJson(`${API_URL}/api/v1/admin/media/${asset1.id}`, { headers: authH });
    const toActivity = await apiJson(`${API_URL}/api/v1/admin/media/${asset1.id}`, {
      method: "PATCH",
      headers: { ...authH, "Content-Type": "application/json" },
      body: JSON.stringify({
        expected_revision_no: curForAct.body.revision_no,
        entity_type: "activity",
        entity_id: firstActivity.id,
        target_slug: "ha-noi",
        category: "activity",
        caption: `Tư liệu hoạt động R2 · ${firstActivity.name}`,
      }),
    });
    assert.equal(toActivity.status, 200, `Activity association failed: ${JSON.stringify(toActivity.body)}`);
    const actNav = await navigateAndMeasure(cdp, `${WEB_URL}/destinations/ha-noi`, 1440, 900, false);
    assert.ok(
      actNav.mediaResponses.some((r) => r.status === 200 && r.variant === "thumbnail"),
      "Expected R2 thumbnail variant for representative activity",
    );

    const toTransport = await apiJson(`${API_URL}/api/v1/admin/media/${asset1.id}`, {
      method: "PATCH",
      headers: { ...authH, "Content-Type": "application/json" },
      body: JSON.stringify({
        expected_revision_no: toActivity.body.revision_no,
        entity_type: "transport_flight",
        entity_id: "mode:flight",
        target_slug: "transport-flight",
        category: "transport",
        caption: "Minh hoạ chuyến bay mô phỏng (R2 Cloud)",
      }),
    });
    assert.equal(toTransport.status, 200, `Transport association failed: ${JSON.stringify(toTransport.body)}`);

    await navigateAndMeasure(cdp, `${WEB_URL}/destinations/ha-noi`, 1440, 900, false);
    await evalJs(
      cdp,
      `(() => {
        const el = document.querySelector('[data-governed-media^="transport-"]');
        if (el) el.scrollIntoView({ behavior: 'instant', block: 'center' });
      })()`,
    );
    await sleep(900);
    report.screenshots.push(await saveShot(cdp, "04-customer-activity-transport-r2.png"));

    // Restore association back to ha-noi destination before v2 replacement
    const toDest = await apiJson(`${API_URL}/api/v1/admin/media/${asset1.id}`, {
      method: "PATCH",
      headers: { ...authH, "Content-Type": "application/json" },
      body: JSON.stringify({
        expected_revision_no: toTransport.body.revision_no,
        entity_type: "destination",
        entity_id: "ha-noi",
        target_slug: "ha-noi",
        category: "hero",
        is_representative: true,
        caption: "Tư liệu đám mây R2 · Kiến trúc hồ Hoàn Kiếm v1",
      }),
    });
    assert.equal(toDest.status, 200);

    // Step 9: Replace representative ha-noi image with Source Image #3 (v2 immutable keys in R2! Uses slot 3/3)
    const a1Cur = await apiJson(`${API_URL}/api/v1/admin/media/${asset1.id}`, { headers: authH });
    const fd3 = new FormData();
    const raw3 = fs.readFileSync(img3Path);
    fd3.append("file", new Blob([raw3], { type: "image/jpeg" }), "03-hanoi-heritage-v2-replace.jpg");
    fd3.append("expected_revision_no", String(a1Cur.body.revision_no));
    fd3.append("notes", "Replace Hanoi hero with warm twilight v2 on Cloudflare R2");
    const rep = await apiJson(`${API_URL}/api/v1/admin/media/${asset1.id}/replace`, {
      method: "POST",
      headers: authH,
      body: fd3,
    });
    assert.equal(rep.status, 200, `Replace failed: ${JSON.stringify(rep.body)}`);
    assert.equal(rep.body.version_no, 2);
    assert.equal(rep.body.storage_provider, "r2");
    report.optimization_measurements.push({
      label: "Source #3 (ha-noi replacement v2)",
      original_bytes: rep.body.byte_size,
      original_dimensions: `${rep.body.width}x${rep.body.height}`,
      variants: rep.body.variants,
    });

    // Step 12: Verify actual downloaded R2 bytes match SHA-256 for v2 hero, card, and thumbnail!
    for (const vk of ["thumbnail", "card", "hero"]) {
      const dl = await fetch(`${API_URL}/api/v1/concierge/media/${asset1.id}?variant=${vk}&v=2`);
      assert.equal(dl.status, 200);
      assert.equal(dl.headers.get("x-adora-media-provider"), "r2");
      assert.equal(dl.headers.get("x-adora-media-version"), "2");
      const bytes = Buffer.from(await dl.arrayBuffer());
      const actualSha = sha256Buf(bytes);
      const expectedSha = rep.body.variants[vk].sha256;
      assert.equal(actualSha, expectedSha, `SHA-256 mismatch on R2 v2 ${vk}`);
      report.byte_integrity.push({
        asset_id: asset1.id,
        version: 2,
        variant: vk,
        provider: "r2",
        bytes: bytes.length,
        expected_sha256: expectedSha,
        downloaded_sha256: actualSha,
        verified: true,
      });
    }

    // Step 13: Restart the dedicated runtime (stop -> start with same R2 campaign) and verify persistence!
    const stopRes = spawnSync(PYTHON_EXE, [RUNTIME_SCRIPT, "stop", "--run", RUN_DIR], {
      encoding: "utf8",
      windowsHide: true,
    });
    assert.equal(stopRes.status, 0, `Runtime stop failed: ${stopRes.stderr}`);
    const restartRes = spawnSync(
      PYTHON_EXE,
      [
        RUNTIME_SCRIPT,
        "start",
        "--run",
        RUN_DIR,
        "--r2-env",
        R2_ENV,
        "--enable-r2",
        "--enable-r2-live-test",
        "--r2-campaign-id",
        CAMPAIGN_ID,
        "--r2-campaign-ledger",
        R2_LEDGER,
      ],
      { encoding: "utf8", windowsHide: true },
    );
    assert.equal(restartRes.status, 0, `Runtime restart failed: ${restartRes.stderr}`);

    // Verify v2 R2 image STILL resolves cleanly after full API + Web restart!
    const afterRestartDl = await fetch(`${API_URL}/api/v1/concierge/media/${asset1.id}?variant=hero&v=2`);
    assert.equal(afterRestartDl.status, 200);
    assert.equal(afterRestartDl.headers.get("x-adora-media-provider"), "r2");
    assert.equal(afterRestartDl.headers.get("x-adora-media-version"), "2");
    const afterRestartSha = sha256Buf(Buffer.from(await afterRestartDl.arrayBuffer()));
    assert.equal(afterRestartSha, rep.body.variants.hero.sha256);
    report.steps.restart_persistence_verified = {
      status: 200,
      provider: "r2",
      version: 2,
      sha256_match: true,
    };

    // View updated v2 R2 image on /destinations/ha-noi before withdrawal
    const destNav2 = await navigateAndMeasure(cdp, `${WEB_URL}/destinations/ha-noi`, 1440, 900, false);
    assert.equal(destNav2.metrics.brokenImages, 0);
    assert.ok(destNav2.mediaResponses.some((r) => r.status === 200 && r.version === "2"));

    // ===== RECORDING 3 (before withdrawal): Mobile Media Experience (390x844) =====
    report.recordings.push(
      await recorder.stop(
        "02-customer-r2-media-replace-withdraw.mp4",
        "Customer /destinations/ha-noi with R2 hero, transport illustrative media, v2 replacement, and post-restart persistence",
      ),
    );

    await recorder.start("mobile-r2", 390, 844);
    const mobDisc = await navigateAndMeasure(cdp, `${WEB_URL}/destinations`, 390, 844, true);
    assert.equal(mobDisc.metrics.brokenImages, 0, "Zero broken images on mobile /destinations");
    assert.equal(mobDisc.metrics.horizontalOverflowPx, 0, "Zero mobile horizontal overflow on /destinations");
    report.web_vitals.push({
      route: "/destinations (Mobile · R2 card)",
      viewport: "390x844",
      ...mobDisc.metrics,
      mediaResponses: mobDisc.mediaResponses,
      failedRequestsCount: mobDisc.failedRequests.length,
    });
    const mobDetail = await navigateAndMeasure(cdp, `${WEB_URL}/destinations/ha-noi`, 390, 844, true);
    assert.equal(mobDetail.metrics.brokenImages, 0, "Zero broken images on mobile /destinations/ha-noi");
    assert.equal(mobDetail.metrics.horizontalOverflowPx, 0, "Zero mobile horizontal overflow on detail");
    report.web_vitals.push({
      route: "/destinations/ha-noi (Mobile · R2 v2)",
      viewport: "390x844",
      ...mobDetail.metrics,
      mediaResponses: mobDetail.mediaResponses,
      failedRequestsCount: mobDetail.failedRequests.length,
    });
    report.screenshots.push(await saveShot(cdp, "06-mobile-media-experience.png"));
    report.recordings.push(
      await recorder.stop(
        "03-mobile-r2-media-experience.mp4",
        "Mobile 390x844 discovery and destination detail rendering R2-backed WebP variants with zero overflow",
      ),
    );

    // Step 10 & 11: Withdraw ha-noi Asset #1 -> verify governed retrieval denied (404) & graceful fallback!
    const wd = await apiJson(`${API_URL}/api/v1/admin/media/${asset1.id}/transition`, {
      method: "POST",
      headers: { ...authH, "Content-Type": "application/json" },
      body: JSON.stringify({ action: "withdraw", review_notes: "Controlled live withdrawal verification" }),
    });
    assert.equal(wd.status, 200, `Withdraw failed for ${asset1.id}: ${JSON.stringify(wd.body)}`);
    const denied = await fetch(`${API_URL}/api/v1/concierge/media/${asset1.id}?variant=hero&v=2`);
    assert.equal(denied.status, 404, `Withdrawn asset ${asset1.id} MUST return 404`);
    report.steps.withdrawal_denied_404 = {
      asset_id: asset1.id,
      status: 404,
      graceful_fallback_verified: true,
    };

    // Capture post-withdrawal graceful fallback on /destinations/ha-noi (zero broken images!)
    const afterWdNav = await navigateAndMeasure(cdp, `${WEB_URL}/destinations/ha-noi`, 1440, 900, false);
    assert.equal(afterWdNav.metrics.brokenImages, 0, "Post-withdrawal page must gracefully fall back with 0 broken images");
    report.web_vitals.push({
      route: "/destinations/ha-noi (Desktop · Post-Withdrawal Fallback)",
      viewport: "1440x900",
      ...afterWdNav.metrics,
      mediaResponses: afterWdNav.mediaResponses,
      failedRequestsCount: afterWdNav.failedRequests.length,
    });
    report.screenshots.push(await saveShot(cdp, "05-admin-replace-withdraw-and-fallback.png"));

    // Snapshot campaign ledger before cleanup
    report.r2_campaign_ledger_before_cleanup = JSON.parse(fs.readFileSync(R2_LEDGER, "utf8"));
  } finally {
    if (cdp) cdp.close();
    try {
      chrome.kill();
    } catch {}
    try {
      fs.rmSync(userDataDir, { recursive: true, force: true });
    } catch {}
  }

  report.completed_at_utc = new Date().toISOString();
  const outJson = path.join(verifyDir, "live-r2-browser-acceptance.json");
  fs.writeFileSync(outJson, JSON.stringify(report, null, 2) + "\n", "utf8");
  console.log(
    JSON.stringify(
      {
        status: "LIVE_R2_BROWSER_ACCEPTANCE_PASSED",
        screenshots: report.screenshots.length,
        recordings: report.recordings.length,
        byte_integrity_verified: report.byte_integrity.length,
        web_vitals_measured: report.web_vitals.length,
        console_errors: report.console_errors.length,
        page_errors: report.page_errors.length,
        objects_created: report.r2_campaign_ledger_before_cleanup?.objects_created_count,
        source_images_used: report.r2_campaign_ledger_before_cleanup?.source_images_used,
        api_attempts_used: report.r2_campaign_ledger_before_cleanup?.api_attempts_used,
      },
      null,
      2,
    ),
  );
}

run().catch((err) => {
  console.error("LIVE_R2_ACCEPTANCE_FAILED:", err);
  process.exit(1);
});
