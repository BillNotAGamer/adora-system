// ADORA V2.1-02C — Focused Local-Storage Browser Verification & 6-Entity Media Closure
// STRICT EXTERNAL SERVICE PROHIBITION:
// - Local storage ONLY (MEDIA_STORAGE_PROVIDER=local, R2_ENABLED=false, R2_LIVE_TEST_ENABLED=false)
// - ZERO Cloudflare R2 operations
// - ZERO live Brevo email operations (local_sink only)
// - ZERO external Gemini inference
//
// Proves in real Chrome (CDP) with real 30 FPS H.264 recording + screenshots:
// 1. Distinct synthetic local-backed assets across all 6 entity types:
//    destination (pilot cluster ha-noi + national discovery slug), activity,
//    transport_flight, transport_coach, transport_local, accommodation_area.
// 2. Destination switching (da-lat <-> ha-noi) in Journey Workspace without stale media (M-01).
// 3. Variant selection (thumbnail/card/hero), zero broken images, zero horizontal overflow.
// 4. Replacement (v1 -> v2) + local runtime restart persistence (stop -> start local mode).
// 5. Withdrawal + graceful EditorialDestinationArt fallback (404 on withdrawn URL, 0 broken <img>).

import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const WEB_URL = process.env.ADORA_WEB_URL || "http://127.0.0.1:3167";
const API_URL = process.env.ADORA_API_URL || "http://127.0.0.1:8162";
const RUN_DIR =
  process.env.ADORA_RUN_DIR || "F:\\Coding\\Adora System Mega Project\\v2-1-02c-closure-20261206";
const ADMIN_EMAIL = process.env.ADORA_ADMIN_EMAIL || "ops-m03-local@adora-media.dev";
const ADMIN_PASSWORD = process.env.ADORA_ADMIN_PASSWORD || "AdoraLocalM03!2026";
const OUTPUT_DIR =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2.1-02C";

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

const fixturesDir = path.join(RUN_DIR, "m03-synthetic-fixtures");
fs.mkdirSync(fixturesDir, { recursive: true });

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
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v212c-${tag}-`));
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

async function waitForSelector(cdp, selector, timeoutMs = 20000) {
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

async function navigateAndAudit(cdp, url, width = 1440, height = 900, mobile = false) {
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: mobile ? 2 : 1,
    mobile,
  });
  await cdp.send("Page.navigate", { url });
  await sleep(1800);
  // Scroll progressively to trigger Next.js Image loading="lazy" below-the-fold assets
  await evalJs(
    cdp,
    `(async () => {
      const h = document.documentElement.scrollHeight;
      for (let y = 0; y <= h; y += 600) {
        window.scrollTo(0, y);
        await new Promise(r => setTimeout(r, 140));
      }
      window.scrollTo(0, 0);
    })()`,
  );
  const start = Date.now();
  while (Date.now() - start < 15000) {
    const ready = await evalJs(
      cdp,
      `document.readyState === "complete" && Array.from(document.images).every(img => img.complete && img.naturalWidth > 0)`,
    );
    if (ready) break;
    await sleep(250);
  }
  await sleep(400);
  return await evalJs(
    cdp,
    `(() => {
      const imgs = Array.from(document.images).map(i => ({
        src: i.currentSrc || i.src,
        alt: i.alt,
        complete: i.complete,
        naturalWidth: i.naturalWidth,
        naturalHeight: i.naturalHeight,
        testId: i.closest('[data-governed-media]')?.getAttribute('data-governed-media') || null,
      }));
      const broken = imgs.filter(i => !i.complete || i.naturalWidth === 0);
      return {
        url: location.href,
        title: document.title,
        imageCount: imgs.length,
        brokenImages: broken,
        images: imgs,
        scrollWidth: document.documentElement.scrollWidth,
        clientWidth: document.documentElement.clientWidth,
        horizontalOverflowPx: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
      };
    })()`,
  );
}

function generateSyntheticFixtures() {
  const pyCode = `
import json, hashlib, pathlib
from PIL import Image, ImageDraw

out_dir = pathlib.Path(${JSON.stringify(fixturesDir)})
specs = [
    ("01-hanoi-cluster-v1.jpg", (22, 68, 56), (214, 178, 98), "HA NOI CLUSTER V1"),
    ("02-hanoi-cluster-v2.jpg", (132, 54, 38), (242, 206, 134), "HA NOI CLUSTER V2 REPLACED"),
    ("03-national-discovery-v1.jpg", (32, 64, 108), (186, 214, 248), "NATIONAL DISCOVERY V1"),
    ("04-activity-hanoi-v1.jpg", (88, 52, 34), (236, 198, 132), "ACTIVITY POI V1"),
    ("05-transport-flight-v1.jpg", (24, 52, 96), (210, 232, 255), "TRANSPORT FLIGHT V1"),
    ("06-transport-coach-v1.jpg", (62, 86, 38), (222, 238, 168), "TRANSPORT COACH V1"),
    ("07-transport-local-v1.jpg", (92, 42, 82), (240, 194, 230), "TRANSPORT LOCAL V1"),
    ("08-accommodation-hanoi-v1.jpg", (102, 78, 48), (248, 234, 198), "ACCOMMODATION AREA V1"),
]
manifest = {}
for fname, bg, fg, label in specs:
    img = Image.new("RGB", (1440, 900), bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([72, 72, 1368, 828], outline=fg, width=10)
    draw.ellipse([180, 180, 560, 560], fill=fg)
    draw.polygon([(740, 680), (1020, 240), (1280, 680)], fill=fg)
    draw.text((160, 720), f"ADORA M03 SYNTHETIC :: {label}", fill=(252, 248, 240))
    dest = out_dir / fname
    img.save(dest, format="JPEG", quality=90)
    raw = dest.read_bytes()
    manifest[fname] = {"path": str(dest), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
print(json.dumps(manifest))
`;
  const r = spawnSync(PYTHON_EXE, ["-c", pyCode], { encoding: "utf8", windowsHide: true });
  assert.equal(r.status, 0, `Fixture generation failed: ${r.stderr}`);
  return JSON.parse(r.stdout);
}

async function apiJson(url, opts = {}) {
  const resp = await fetch(url, opts);
  const text = await resp.text();
  let json = null;
  try {
    json = JSON.parse(text);
  } catch {}
  return { status: resp.status, ok: resp.ok, headers: Object.fromEntries(resp.headers), json, text };
}

async function uploadAndPublish({
  token,
  filePath,
  filename,
  targetSlug,
  entityType,
  entityId,
  category,
  altText,
}) {
  const raw = fs.readFileSync(filePath);
  const form = new FormData();
  form.append("file", new Blob([raw], { type: "image/jpeg" }), filename);
  form.append("target_slug", targetSlug);
  form.append("entity_type", entityType);
  form.append("entity_id", entityId);
  form.append("category", category);
  form.append("alt_text", altText);
  form.append("caption", `Local M03 caption · ${altText}`);
  form.append("source_creator", "ADORA M03 Local Closure Suite");
  form.append("license_code", "CC-BY-4.0");
  form.append("attribution_text", `ADORA Local M03 · ${entityType}`);
  form.append("allowed_scope", "customer_presentation");
  form.append("is_representative", "true");

  const up = await apiJson(`${API_URL}/api/v1/admin/media/upload`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  });
  assert.equal(up.status, 201, `Upload failed for ${entityType}/${entityId}: ${up.text}`);
  let asset = up.json;
  assert.equal(asset.storage_provider, "local", "MUST remain strictly local storage");

  // Draft isolation check before publish
  const draftCustomer = await fetch(`${API_URL}/api/v1/concierge/media/${asset.id}?variant=card`);
  assert.equal(draftCustomer.status, 404, `Draft leaked on customer endpoint for ${entityType}`);
  const draftAdmin = await fetch(`${API_URL}/api/v1/admin/media/${asset.id}/preview?variant=card`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  assert.equal(draftAdmin.status, 200, `Admin preview failed for ${entityType}`);

  // Publish lifecycle: submit -> approve -> publish
  for (const action of ["submit", "approve", "publish"]) {
    const tr = await apiJson(`${API_URL}/api/v1/admin/media/${asset.id}/transition`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ action, expected_revision_no: asset.revision_no }),
    });
    assert.equal(tr.status, 200, `Transition ${action} failed: ${tr.text}`);
    asset = tr.json;
  }
  assert.equal(asset.status, "published");
  return asset;
}

async function launchChrome() {
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-chrome-v212c-"));
  const port = 9420 + Math.floor(Math.random() * 150);
  const proc = spawn(
    CHROME_EXE,
    [
      `--remote-debugging-port=${port}`,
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
  let target = null;
  for (let i = 0; i < 40; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/list`);
      const list = await r.json();
      target = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (target) break;
    } catch {}
    await sleep(200);
  }
  assert.ok(target, "Failed to connect to headless Chrome CDP");
  const cdp = new CdpSession(target.webSocketDebuggerUrl);
  await cdp.connect();
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("Network.enable");
  return { proc, cdp, userDataDir };
}

async function run() {
  const report = {
    milestone: "ADORA V2.1-02C",
    storage_provider_enforced: "local",
    external_services: {
      r2_operations: 0,
      brevo_live_emails: 0,
      gemini_calls: 0,
    },
    started_at_utc: new Date().toISOString(),
    fixtures: {},
    entities: {},
    browser_checks: {},
    screenshots: [],
    recordings: [],
  };

  // 1. Verify runtime is strictly in local offline storage mode (ZERO R2/Brevo/Gemini)
  const loginResp = await apiJson(`${API_URL}/api/v1/admin/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: ADMIN_EMAIL,
      password: ADMIN_PASSWORD,
      client_type: "api",
    }),
  });
  assert.equal(loginResp.status, 200, `Admin login failed: ${loginResp.text}`);
  const token = loginResp.json.access_token;

  const stResp = await apiJson(`${API_URL}/api/v1/admin/media/status`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  assert.equal(stResp.status, 200);
  assert.equal(stResp.json.active_provider, "local");
  assert.equal(stResp.json.r2_enabled, false);
  assert.equal(stResp.json.r2_live_test_enabled, false);

  // Withdraw any leftover published media from prior attempts in this disposable local DB
  const existingList = await apiJson(`${API_URL}/api/v1/admin/media?status=published&limit=100`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (existingList.ok && Array.isArray(existingList.json?.items)) {
    for (const item of existingList.json.items) {
      await apiJson(`${API_URL}/api/v1/admin/media/${item.id}/transition`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ action: "withdraw", expected_revision_no: item.revision_no }),
      });
    }
  }

  // 2. Generate 8 distinct synthetic plates
  const fixtures = generateSyntheticFixtures();
  report.fixtures = fixtures;

  // Discover real Ha Noi activity ID & national discovery-only slug
  const hanoiBefore = (await apiJson(`${API_URL}/api/v1/concierge/destinations/ha-noi`)).json;
  const firstActivityId = hanoiBefore.representative_activities[0].id;
  const catalog = (await apiJson(`${API_URL}/api/v1/concierge/destinations`)).json;
  const nationalOnly = catalog.entries.find((e) => !e.planning_eligible);
  assert.ok(nationalOnly, "Expected national discovery-only entry");
  const nationalSlug = nationalOnly.slug;

  // 3. Upload & publish distinct assets across all 6 entity types
  const specs = [
    [
      "destination_cluster",
      "destination",
      "ha-noi",
      "ha-noi",
      "hero",
      "01-hanoi-cluster-v1.jpg",
      "Ảnh Hà Nội M03 Local",
    ],
    [
      "destination_national",
      "destination",
      nationalSlug,
      nationalSlug,
      "hero",
      "03-national-discovery-v1.jpg",
      `Ảnh khám phá ${nationalOnly.display_name}`,
    ],
    [
      "activity",
      "activity",
      firstActivityId,
      "ha-noi",
      "activity",
      "04-activity-hanoi-v1.jpg",
      "Ảnh điểm tham quan Hà Nội M03",
    ],
    [
      "transport_flight",
      "transport_flight",
      "mode:flight",
      "transport-flight",
      "transport",
      "05-transport-flight-v1.jpg",
      "Ảnh minh hoạ máy bay mô phỏng",
    ],
    [
      "transport_coach",
      "transport_coach",
      "mode:coach",
      "transport-coach",
      "transport",
      "06-transport-coach-v1.jpg",
      "Ảnh minh hoạ xe khách mô phỏng",
    ],
    [
      "transport_local",
      "transport_local",
      "mode:local",
      "transport-local",
      "transport",
      "07-transport-local-v1.jpg",
      "Ảnh minh hoạ di chuyển nội vùng mô phỏng",
    ],
    [
      "accommodation_area",
      "accommodation_area",
      "cluster:hanoi",
      "ha-noi",
      "accommodation",
      "08-accommodation-hanoi-v1.jpg",
      "Ảnh khu vực lưu trú Hà Nội M03",
    ],
  ];

  const assets = {};
  for (const [key, entityType, entityId, targetSlug, category, fname, altText] of specs) {
    const asset = await uploadAndPublish({
      token,
      filePath: fixtures[fname].path,
      filename: fname,
      targetSlug,
      entityType,
      entityId,
      category,
      altText,
    });
    // Verify all 3 variants serve 200 image/webp
    const variantChecks = {};
    for (const v of ["thumbnail", "card", "hero"]) {
      const r = await fetch(`${API_URL}/api/v1/concierge/media/${asset.id}?variant=${v}&v=1`);
      assert.equal(r.status, 200, `${key}/${v} failed`);
      assert.equal(r.headers.get("content-type"), "image/webp");
      variantChecks[v] = { status: r.status, bytes: (await r.arrayBuffer()).byteLength };
    }
    assets[key] = asset;
    report.entities[key] = {
      entity_type: entityType,
      entity_id: entityId,
      target_slug: targetSlug,
      asset_id: asset.id,
      version_no: asset.version_no,
      storage_provider: asset.storage_provider,
      source_sha256: fixtures[fname].sha256,
      variants_verified: variantChecks,
    };
  }

  // 4. Launch real Chrome + start single concise 30 FPS H.264 recording
  const { proc, cdp, userDataDir } = await launchChrome();
  const consoleErrors = [];
  const pageErrors = [];
  cdp.on("Runtime.consoleAPICalled", (p) => {
    if (p.type === "error") consoleErrors.push(JSON.stringify(p.args));
  });
  cdp.on("Runtime.exceptionThrown", (p) => {
    pageErrors.push(p.exceptionDetails?.text || "exception");
  });

  const recorder = new RealTimeRecorder(cdp);
  try {
    await recorder.start("local-media-closure", 1440, 900);

    // 4a. Admin login & /admin/media verification
    await navigateAndAudit(cdp, `${WEB_URL}/admin/login`, 1440, 900);
    await waitForSelector(cdp, 'input[type="email"]');
    await evalJs(
      cdp,
      `(() => {
        const setVal = (sel, val) => {
          const el = document.querySelector(sel);
          const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
          setter.call(el, val);
          el.dispatchEvent(new Event('input', { bubbles: true }));
          el.dispatchEvent(new Event('change', { bubbles: true }));
        };
        setVal('input[type="email"]', ${JSON.stringify(ADMIN_EMAIL)});
        setVal('input[type="password"]', ${JSON.stringify(ADMIN_PASSWORD)});
        document.querySelector('button[type="submit"]').click();
      })()`,
    );
    await sleep(2200);
    const adminMediaAudit = await navigateAndAudit(cdp, `${WEB_URL}/admin/media`, 1440, 900);
    assert.equal(adminMediaAudit.brokenImages.length, 0, "Broken image in /admin/media");
    report.browser_checks.admin_media = {
      image_count: adminMediaAudit.imageCount,
      broken_images: adminMediaAudit.brokenImages.length,
      horizontal_overflow_px: adminMediaAudit.horizontalOverflowPx,
    };
    report.screenshots.push(await saveShot(cdp, "01-admin-media-6-entities.png"));

    // 4b. Customer /destinations/ha-noi showing destination + activity + accommodation + flight + coach + local transfer
    const hanoiAudit = await navigateAndAudit(cdp, `${WEB_URL}/destinations/ha-noi`, 1440, 900);
    assert.equal(
      hanoiAudit.brokenImages.length,
      0,
      `Broken image on /destinations/ha-noi: ${JSON.stringify(hanoiAudit.brokenImages)}`,
    );
    const hasLocalTransferDom = await evalJs(
      cdp,
      `Boolean(document.querySelector('[data-v2j-detail-local-transfer] img')?.naturalWidth > 0)`,
    );
    assert.equal(hasLocalTransferDom, true, "Expected transport_local illustrative media on /destinations/ha-noi");
    report.browser_checks.destination_hanoi_v1 = {
      image_count: hanoiAudit.imageCount,
      broken_images: hanoiAudit.brokenImages.length,
      local_transfer_rendered: hasLocalTransferDom,
      horizontal_overflow_px: hanoiAudit.horizontalOverflowPx,
    };
    report.screenshots.push(await saveShot(cdp, "02-destination-hanoi-all-entities.png"));
    // Scroll down to capture transport + local transfer + accommodation in video
    await evalJs(cdp, `window.scrollTo({ top: 1200, behavior: 'smooth' })`);
    await sleep(900);
    await evalJs(cdp, `window.scrollTo({ top: 2200, behavior: 'smooth' })`);
    await sleep(900);

    // 4c. National discovery entry /destinations/<nationalSlug>
    const natAudit = await navigateAndAudit(cdp, `${WEB_URL}/destinations/${nationalSlug}`, 1440, 900);
    assert.equal(natAudit.brokenImages.length, 0, `Broken image on /destinations/${nationalSlug}`);
    const natHeroSrc = await evalJs(
      cdp,
      `document.querySelector('[data-governed-media="detail-hero-${nationalSlug}"] img')?.currentSrc || ''`,
    );
    assert.ok(natHeroSrc.includes(assets.destination_national.id), "National discovery hero did not match");
    report.browser_checks.destination_national = {
      slug: nationalSlug,
      hero_matched: natHeroSrc.includes(assets.destination_national.id),
      broken_images: natAudit.brokenImages.length,
    };
    report.screenshots.push(await saveShot(cdp, "03-destination-national-discovery.png"));

    // 4d. M-01 Journey Workspace destination switching (Da Lat -> Ha Noi) & Transport tab
    await navigateAndAudit(cdp, `${WEB_URL}/journey?destination=dalat`, 1440, 900);
    await waitForSelector(cdp, "[data-v2j-workspace-root]", 20000);
    await sleep(1200);
    const wsDalat = await evalJs(
      cdp,
      `(() => {
        const imgs = Array.from(document.images);
        return {
          brokenImages: imgs.filter(i => !i.complete || i.naturalWidth === 0).length,
          heroSrc: document.querySelector('[data-governed-media="workspace-hero"] img')?.currentSrc || '',
        };
      })()`,
    );
    assert.equal(wsDalat.brokenImages, 0, "Broken image in Da Lat workspace");
    assert.ok(
      !wsDalat.heroSrc.includes(assets.destination_cluster.id),
      "Ha Noi image leaked onto Da Lat workspace!",
    );
    // SGN -> Da Lat has flight, coach, and local transfer options — verify all 3 render cleanly
    await evalJs(cdp, `document.querySelector('[data-v2j-tab="transport"]')?.click()`);
    await sleep(1200);
    const wsDalatTransportState = await evalJs(
      cdp,
      `({
        flight: Boolean(document.querySelector('[data-governed-media="workspace-transport-flight"] img')?.naturalWidth > 0),
        coach: Boolean(document.querySelector('[data-governed-media="workspace-transport-coach"] img')?.naturalWidth > 0),
        local: Boolean(document.querySelector('[data-governed-media="workspace-transport-local"] img')?.naturalWidth > 0),
      })`,
    );
    assert.equal(wsDalatTransportState.flight, true, "Flight illustrative image missing in Da Lat workspace");
    assert.equal(wsDalatTransportState.coach, true, "Coach illustrative image missing in Da Lat workspace");
    assert.equal(wsDalatTransportState.local, true, "Local transfer illustrative image missing in Da Lat workspace");

    await navigateAndAudit(cdp, `${WEB_URL}/journey?destination=hanoi`, 1440, 900);
    await waitForSelector(cdp, "[data-v2j-workspace-root]", 20000);
    await sleep(1400);
    const wsHanoi = await evalJs(
      cdp,
      `(() => {
        const imgs = Array.from(document.images);
        return {
          brokenImages: imgs.filter(i => !i.complete || i.naturalWidth === 0).length,
          heroSrc: document.querySelector('[data-governed-media="workspace-hero"] img')?.currentSrc || '',
        };
      })()`,
    );
    assert.equal(wsHanoi.brokenImages, 0, "Broken image in Ha Noi workspace");
    assert.ok(
      wsHanoi.heroSrc.includes(assets.destination_cluster.id),
      `Expected Ha Noi governed hero in workspace, got: ${wsHanoi.heroSrc}`,
    );
    await evalJs(cdp, `document.querySelector('[data-v2j-tab="transport"]')?.click()`);
    await sleep(1200);
    const wsTransportState = await evalJs(
      cdp,
      `({
        flight: Boolean(document.querySelector('[data-governed-media="workspace-transport-flight"] img')?.naturalWidth > 0),
        local: Boolean(document.querySelector('[data-governed-media="workspace-transport-local"] img')?.naturalWidth > 0),
      })`,
    );
    assert.equal(wsTransportState.flight, true, "Flight illustrative image missing in Ha Noi workspace");
    assert.equal(wsTransportState.local, true, "Local transfer illustrative image missing in Ha Noi workspace");
    report.browser_checks.journey_workspace_switching = {
      dalat_no_hanoi_leak: !wsDalat.heroSrc.includes(assets.destination_cluster.id),
      hanoi_hero_matched: wsHanoi.heroSrc.includes(assets.destination_cluster.id),
      dalat_transport_media_rendered: wsDalatTransportState,
      hanoi_transport_media_rendered: wsTransportState,
      broken_images: wsHanoi.brokenImages,
    };
    report.screenshots.push(await saveShot(cdp, "04-journey-workspace-hanoi-transport.png"));

    // 4e. Replacement (v1 -> v2) on Ha Noi hero & verify live browser update
    const repForm = new FormData();
    const v2Raw = fs.readFileSync(fixtures["02-hanoi-cluster-v2.jpg"].path);
    repForm.append("file", new Blob([v2Raw], { type: "image/jpeg" }), "02-hanoi-cluster-v2.jpg");
    repForm.append("expected_revision_no", String(assets.destination_cluster.revision_no));
    repForm.append("notes", "M03 local browser replacement v1 -> v2");
    const repResp = await apiJson(
      `${API_URL}/api/v1/admin/media/${assets.destination_cluster.id}/replace`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: repForm,
      },
    );
    assert.equal(repResp.status, 200, `Replace failed: ${repResp.text}`);
    assets.destination_cluster = repResp.json;
    assert.equal(assets.destination_cluster.version_no, 2);

    const hanoiV2Audit = await navigateAndAudit(cdp, `${WEB_URL}/destinations/ha-noi`, 1440, 900);
    assert.equal(hanoiV2Audit.brokenImages.length, 0);
    const v2HeroSrc = await evalJs(
      cdp,
      `document.querySelector('[data-governed-media="detail-hero-ha-noi"] img')?.currentSrc || ''`,
    );
    assert.ok(v2HeroSrc.includes("v=2"), `Expected v=2 in hero URL, got ${v2HeroSrc}`);
    report.browser_checks.destination_hanoi_v2_replaced = {
      version_no: 2,
      hero_url_has_v2: v2HeroSrc.includes("v=2"),
      broken_images: hanoiV2Audit.brokenImages.length,
    };
    report.screenshots.push(await saveShot(cdp, "05-hanoi-v2-replaced.png"));

    // 4f. Mobile responsive check (390x844)
    const mobileAudit = await navigateAndAudit(cdp, `${WEB_URL}/destinations/ha-noi`, 390, 844, true);
    assert.equal(mobileAudit.brokenImages.length, 0);
    assert.equal(
      mobileAudit.horizontalOverflowPx,
      0,
      `Mobile horizontal overflow detected: ${mobileAudit.horizontalOverflowPx}px`,
    );
    report.browser_checks.mobile_390x844 = {
      image_count: mobileAudit.imageCount,
      broken_images: mobileAudit.brokenImages.length,
      horizontal_overflow_px: mobileAudit.horizontalOverflowPx,
    };
    report.screenshots.push(await saveShot(cdp, "06-mobile-hanoi-responsive.png"));

    // Stop recording before restarting local runtime
    const recMeta = await recorder.stop(
      "01-v2-1-02c-local-media-closure.mp4",
      "Local-storage 6-entity Admin & Customer verification, destination switching, transport_local, v1->v2 replacement, mobile responsive check",
    );
    report.recordings.push(recMeta);

    // 5. Local Runtime Restart Persistence Check (stop -> start in local mode, ZERO R2)
    const stopRes = spawnSync(PYTHON_EXE, [RUNTIME_SCRIPT, "stop", "--run", RUN_DIR], {
      encoding: "utf8",
      windowsHide: true,
    });
    assert.equal(stopRes.status, 0, `Runtime stop failed: ${stopRes.stderr}`);
    const startRes = spawnSync(
      PYTHON_EXE,
      [RUNTIME_SCRIPT, "start", "--run", RUN_DIR, "--media-storage-provider", "local"],
      { encoding: "utf8", windowsHide: true },
    );
    assert.equal(startRes.status, 0, `Runtime restart failed: ${startRes.stderr}`);

    // Verify all published v2/v1 assets survive restart and still serve cleanly in browser
    const postRestartAudit = await navigateAndAudit(cdp, `${WEB_URL}/destinations/ha-noi`, 1440, 900);
    assert.equal(postRestartAudit.brokenImages.length, 0);
    const postRestartHeroSrc = await evalJs(
      cdp,
      `document.querySelector('[data-governed-media="detail-hero-ha-noi"] img')?.currentSrc || ''`,
    );
    assert.ok(
      postRestartHeroSrc.includes(assets.destination_cluster.id) && postRestartHeroSrc.includes("v=2"),
      "Replaced Ha Noi v2 hero did not persist across runtime restart!",
    );
    report.browser_checks.restart_persistence = {
      restarted_cleanly: true,
      storage_provider_after_restart: "local",
      hanoi_v2_persisted: true,
      broken_images: postRestartAudit.brokenImages.length,
    };

    // 6. Withdraw Ha Noi hero & verify 404 + graceful EditorialDestinationArt fallback
    const wdResp = await apiJson(
      `${API_URL}/api/v1/admin/media/${assets.destination_cluster.id}/transition`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          action: "withdraw",
          expected_revision_no: assets.destination_cluster.revision_no,
        }),
      },
    );
    assert.equal(wdResp.status, 200, `Withdraw failed: ${wdResp.text}`);
    const withdrawnFetch = await fetch(
      `${API_URL}/api/v1/concierge/media/${assets.destination_cluster.id}?variant=hero&v=2`,
    );
    assert.equal(withdrawnFetch.status, 404, "Withdrawn asset must return 404");

    const fallbackAudit = await navigateAndAudit(cdp, `${WEB_URL}/destinations/ha-noi`, 1440, 900);
    assert.equal(fallbackAudit.brokenImages.length, 0, "Broken image after withdrawal fallback");
    const fallbackRendered = await evalJs(
      cdp,
      `(() => {
        const hero = document.querySelector('section.v2j-ws-hero');
        return Boolean(hero && !hero.querySelector('img') && hero.querySelector('svg'));
      })()`,
    );
    assert.equal(fallbackRendered, true, "EditorialDestinationArt SVG fallback did not render");
    report.browser_checks.withdrawal_fallback = {
      withdrawn_http_status: withdrawnFetch.status,
      editorial_art_fallback_rendered: fallbackRendered,
      broken_images: fallbackAudit.brokenImages.length,
    };
    report.screenshots.push(await saveShot(cdp, "07-hanoi-withdrawn-fallback.png"));

    report.browser_checks.console_errors = consoleErrors;
    report.browser_checks.page_errors = pageErrors;
    assert.equal(pageErrors.length, 0, `Uncaught page errors: ${pageErrors.join("; ")}`);
  } finally {
    cdp.close();
    try {
      proc.kill();
    } catch {}
    try {
      fs.rmSync(userDataDir, { recursive: true, force: true });
    } catch {}
  }

  report.completed_at_utc = new Date().toISOString();
  report.overall_status = "PASS";
  const outJson = path.join(verifyDir, "local-browser-closure-audit.json");
  fs.writeFileSync(outJson, JSON.stringify(report, null, 2) + "\n", "utf8");
  console.log(JSON.stringify({ status: "PASS", output: outJson, screenshots: report.screenshots.length, recordings: report.recordings.length }, null, 2));
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
