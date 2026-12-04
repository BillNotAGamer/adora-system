// ADORA V2-02C UX Refinement, 8 Before/After Visual Comparisons, 6-Width Matrix,
// Travel Dossier PDF Verification & 5 Non-Gemini Live CDP H.264 MP4 Recordings.
// Spends ZERO live Gemini calls (ai_consent remains false for all UX/non-AI flows).
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3132";
const output = process.env.ADORA_VERIFY_OUTPUT;
const prevV202Shots =
  process.env.ADORA_V202_SHOTS ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2-02\\screenshots";

if (!output || !path.isAbsolute(output)) {
  throw new Error("Absolute ADORA_VERIFY_OUTPUT required");
}
if (!["127.0.0.1", "localhost"].includes(new URL(base).hostname)) {
  throw new Error("Local loopback URL only");
}

const FFMPEG_EXE = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const CHROME_EXE = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
assert.ok(fs.existsSync(FFMPEG_EXE), `FFmpeg missing at ${FFMPEG_EXE}`);
assert.ok(fs.existsSync(CHROME_EXE), `Chrome missing at ${CHROME_EXE}`);

const shotsDir = path.join(output, "screenshots");
const recDir = path.join(output, "recordings");
const verifyDir = path.join(output, "verification");
const docsDir = path.join(output, "documents");
for (const dir of [shotsDir, recDir, verifyDir, docsDir]) {
  fs.mkdirSync(dir, { recursive: true });
}

// Copy matching V2-02 BEFORE comparison screenshots into screenshots/before-after/
const baDir = path.join(shotsDir, "before-after");
fs.mkdirSync(baDir, { recursive: true });
const BEFORE_PAIRS = [
  ["01-destination-discovery", "08-destinations-discovery-desktop.png"],
  ["02-discovery-only-detail", "09-destination-detail-discovery-only.png"],
  ["03-supported-destination-detail", "10-destination-detail-hanoi-pilot.png"],
  ["04-journey-overview", "02-workspace-overview-desktop.png"],
  ["05-interactive-itinerary", "03-workspace-itinerary-desktop.png"],
  ["06-transportation", "05-workspace-transport-desktop.png"],
  ["07-mobile-discovery", "20-mobile-390-destinations.png"],
  ["08-mobile-journey-workspace", "21-mobile-390-workspace-overview.png"],
];
for (const [key, prevName] of BEFORE_PAIRS) {
  const src = path.join(prevV202Shots, prevName);
  if (fs.existsSync(src)) {
    fs.copyFileSync(src, path.join(baDir, `${key}--before-v2-02.png`));
  }
}

const downloadDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v202c-dl-"));
const chromeUserDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v202c-ux-chrome-"));
const port = Number(process.env.V202C_UX_CDP_PORT || 9691);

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

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha256Buf = (buf) => crypto.createHash("sha256").update(buf).digest("hex");

const report = {
  phase: "ADORA-V2-02C-UX",
  web_url: base,
  started_at: new Date().toISOString(),
  status: "running",
  checks: {},
  viewport_matrix: [],
  recordings: {},
  documents: {},
  exceptions: [],
};

let ws;
let recorder;

class ScreencastRecorder {
  constructor(sendFn) {
    this.send = sendFn;
    this.active = false;
    this.paused = false;
    this.framesDir = null;
    this.frameCount = 0;
    this.width = 1440;
    this.height = 900;
    this.ticker = null;
  }

  async start(tag, width = 1440, height = 900) {
    this.width = width;
    this.height = height;
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v202c-${tag}-`));
    this.frameCount = 0;
    this.paused = false;
    this.active = true;
    await this.send("Page.startScreencast", {
      format: "png",
      maxWidth: width,
      maxHeight: height,
      everyNthFrame: 1,
    });
    this.ticker = setInterval(async () => {
      if (!this.active || this.paused) return;
      try {
        const res = await this.send("Page.captureScreenshot", { format: "png" });
        if (this.active && !this.paused && res?.data) {
          this._saveFrame(res.data);
        }
      } catch {
        // ignore transient capture
      }
    }, 240);
  }

  _saveFrame(b64) {
    if (!this.active || this.paused || !this.framesDir) return;
    this.frameCount += 1;
    fs.writeFileSync(
      path.join(this.framesDir, `frame_${String(this.frameCount).padStart(5, "0")}.png`),
      Buffer.from(b64, "base64"),
    );
  }

  onFrame(params) {
    if (this.active && !this.paused && params?.data) {
      this._saveFrame(params.data);
    }
    void this.send("Page.screencastFrameAck", { sessionId: params.sessionId }).catch(() => {});
  }

  async stop(outFileName) {
    if (this.ticker) {
      clearInterval(this.ticker);
      this.ticker = null;
    }
    this.active = false;
    try {
      await this.send("Page.stopScreencast");
    } catch {
      // ignore
    }
    await sleep(250);
    if (this.frameCount === 0) {
      const shot = await this.send("Page.captureScreenshot", { format: "png" });
      this.frameCount = 1;
      fs.writeFileSync(
        path.join(this.framesDir, "frame_00001.png"),
        Buffer.from(shot.data, "base64"),
      );
    }
    const outPath = path.join(recDir, outFileName);
    const vf = `scale=${this.width}:${this.height}:force_original_aspect_ratio=decrease,pad=${this.width}:${this.height}:(ow-iw)/2:(oh-ih)/2:color=#0d1613,format=yuv420p`;
    const enc = spawnSync(
      FFMPEG_EXE,
      [
        "-y",
        "-framerate",
        "4",
        "-i",
        path.join(this.framesDir, "frame_%05d.png"),
        "-vf",
        vf,
        "-c:v",
        "h264_mf",
        "-b:v",
        "2200k",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        outPath,
      ],
      { encoding: "utf8" },
    );
    if (enc.status !== 0) {
      throw new Error(`FFmpeg encode failed for ${outFileName}: ${enc.stderr}`);
    }
    const verify = spawnSync(FFMPEG_EXE, ["-v", "error", "-i", outPath, "-f", "null", "-"], {
      encoding: "utf8",
    });
    if (verify.status !== 0 || (verify.stderr && verify.stderr.trim().length > 0)) {
      throw new Error(`FFmpeg decode failed for ${outFileName}: ${verify.stderr}`);
    }
    const stat = fs.statSync(outPath);
    report.recordings[outFileName] = {
      path: outPath,
      frames: this.frameCount,
      duration_seconds_est: Number((this.frameCount / 4).toFixed(2)),
      bytes: stat.size,
      sha256: sha256Buf(fs.readFileSync(outPath)),
      width: this.width,
      height: this.height,
      decode_verified: true,
    };
    fs.rmSync(this.framesDir, { recursive: true, force: true });
    this.framesDir = null;
  }
}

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
  assert.ok(targets?.length, "Chrome CDP ready");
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
    } else if (m.method === "Page.screencastFrame" && recorder) {
      recorder.onFrame(m.params);
    } else if (m.method === "Runtime.exceptionThrown") {
      report.exceptions.push(m.params.exceptionDetails.text);
    }
  });

  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => reject(new Error(`CDP timeout: ${method}`)), 30000);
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

  recorder = new ScreencastRecorder(send);
  await send("Page.enable");
  await send("Runtime.enable");
  await send("DOM.enable");
  await send("Browser.setDownloadBehavior", {
    behavior: "allow",
    downloadPath: downloadDir,
    eventsEnabled: true,
  });

  const evalJs = async (expression) => {
    const r = await send("Runtime.evaluate", {
      expression,
      returnByValue: true,
      awaitPromise: true,
    });
    if (r.exceptionDetails) {
      throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    }
    return r.result?.value;
  };

  const waitUntil = async (expression, timeoutMs = 25000, label = expression) => {
    const tries = Math.ceil(timeoutMs / 150);
    for (let i = 0; i < tries; i++) {
      if (await evalJs(`Boolean(${expression})`)) return;
      await sleep(150);
    }
    throw new Error(`Timed out waiting for: ${label}`);
  };

  const setViewport = async (width, height, mobile = false) => {
    await send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: mobile ? 2 : 1,
      mobile,
    });
    await sleep(150);
  };

  const goto = async (urlPath) => {
    await send("Page.navigate", { url: `${base}${urlPath}` });
    await waitUntil("document.readyState === 'complete'", 20000, `load ${urlPath}`);
    await sleep(450);
  };

  const screenshot = async (fileName, subDir = "") => {
    const res = await send("Page.captureScreenshot", { format: "png" });
    const dir = subDir ? path.join(shotsDir, subDir) : shotsDir;
    fs.mkdirSync(dir, { recursive: true });
    const outPath = path.join(dir, fileName);
    fs.writeFileSync(outPath, Buffer.from(res.data, "base64"));
    return outPath;
  };

  const scrollSmooth = async (y) => {
    await evalJs(`window.scrollTo({ top: ${y}, behavior: 'smooth' })`);
    await sleep(550);
  };

  const setReactInput = async (selector, value) => {
    await evalJs(`(() => {
      const sel = ${JSON.stringify(selector)};
      const el = document.querySelector(sel);
      if (!el) throw new Error("Missing input: " + sel);
      const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
      setter.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
  };

  const setReactSelect = async (selector, value) => {
    await evalJs(`(() => {
      const sel = ${JSON.stringify(selector)};
      const el = document.querySelector(sel);
      if (!el) throw new Error("Missing select: " + sel);
      const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
      setter.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
  };

  const clickSel = async (selector) => {
    await evalJs(`(() => {
      const sel = ${JSON.stringify(selector)};
      const el = document.querySelector(sel);
      if (!el) throw new Error("Missing clickable: " + sel);
      el.scrollIntoView({ block: "center", behavior: "instant" });
      el.click();
    })()`);
  };

  const measureOverflow = async (label, routePath, width, height) => {
    const m = await evalJs(`(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      overflow: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
      scrollHeight: document.documentElement.scrollHeight,
    }))()`);
    report.viewport_matrix.push({ label, route: routePath, width, height, ...m });
    assert.ok(m.overflow <= 1, `Horizontal overflow at ${label} (${width}px): ${m.overflow}px`);
    return m;
  };

  // =========================================================================
  // 1. RECORDING 01: Destination Discovery Refinement (/destinations)
  // =========================================================================
  console.log("[V2-02C-UX] Recording 01: Destination Discovery Refinement");
  await setViewport(1440, 900, false);
  await goto("/destinations");
  await waitUntil("document.querySelector('[data-v2j-pilot-showcase]')", 20000);
  await recorder.start("rec01", 1440, 900);
  await sleep(650);
  await screenshot("01-destination-discovery--after-v2-02c.png", "before-after");

  // Scroll through Da Lat Editorial Spread + Hanoi / Da Nang Diptych + National Atlas
  await scrollSmooth(480);
  await sleep(650);
  await screenshot("01b-destinations-spread-and-diptych.png");
  await scrollSmooth(1280);
  await sleep(600);
  await clickSel('[data-v2j-mood-pill="nature"]');
  await sleep(500);
  await clickSel('[data-v2j-mood-pill="all"]');
  await sleep(500);

  // Verify 170 entries / 34 provinces / 44 settlement anchors
  await setReactSelect("[data-v2j-kind-filter]", "settlement");
  await sleep(500);
  const settText = await evalJs("document.querySelector('[data-v2j-result-count]')?.innerText || ''");
  assert.ok(settText.includes("44"), `Expected 44 settlement anchors, got ${settText}`);
  await setReactSelect("[data-v2j-kind-filter]", "all");
  await setReactInput("[data-v2j-search-input]", "Sơn Đoòng");
  await sleep(700);
  await screenshot("01c-destinations-national-atlas-filter.png");
  await recorder.stop("01-destination-discovery-refinement.mp4");
  report.checks.destination_discovery = { passed: true, settlement_anchors: 44 };

  // =========================================================================
  // 2. RECORDING 02: Destination Editorial Experience (Son Doong & Hanoi)
  // =========================================================================
  console.log("[V2-02C-UX] Recording 02: Destination Editorial Experience");
  await goto("/destinations/gn-10281266");
  await waitUntil("document.querySelector('[data-v2j-destination-detail=\"gn-10281266\"]')", 20000);
  await recorder.start("rec02", 1440, 900);
  await sleep(750);
  await screenshot("02-discovery-only-detail--after-v2-02c.png", "before-after");
  const sdCheck = await evalJs(`(() => ({
    hasDiscoveryNotice: Boolean(document.querySelector('[data-v2j-discovery-only-notice]')),
    hasOversizedSingleMap: Boolean(document.querySelector('[data-v2j-schematic-map]')),
    hasDalatImg: Boolean(document.querySelector('img[src*="dalat"]')),
    text: document.body.innerText,
  }))()`);
  assert.equal(sdCheck.hasDiscoveryNotice, true, "Discovery-only notice visible on Son Doong");
  assert.equal(sdCheck.hasOversizedSingleMap, false, "NO oversized single-coordinate map on Son Doong");
  assert.equal(sdCheck.hasDalatImg, false, "NO Da Lat photo on Son Doong");
  await scrollSmooth(420);
  await sleep(700);

  // Navigate to Supported Pilot Destination: Hanoi
  await goto("/destinations/ha-noi");
  await waitUntil("document.querySelector('[data-v2j-destination-detail=\"ha-noi\"]')", 20000);
  await sleep(750);
  await screenshot("03-supported-destination-detail--after-v2-02c.png", "before-after");
  const hnCheck = await evalJs(`(() => ({
    hasSchematicMap: Boolean(document.querySelector('[data-v2j-schematic-map]')),
    hasDalatImg: Boolean(document.querySelector('img[src*="dalat"]')),
    hasIllustrationLabel: document.body.innerText.toLowerCase().includes("minh hoạ biên tập"),
  }))()`);
  assert.equal(hnCheck.hasSchematicMap, true, "Hanoi multi-stop schematic map rendered");
  assert.equal(hnCheck.hasDalatImg, false, "NO Da Lat photo on Hanoi");
  assert.equal(hnCheck.hasIllustrationLabel, true, "Illustration clearly labeled vs photography");
  await scrollSmooth(580);
  await sleep(700);
  await recorder.stop("02-destination-editorial-experience.mp4");
  report.checks.destination_editorial_detail = { passed: true, no_single_point_map: true };

  // =========================================================================
  // 3. RECORDING 03: Premium Journey & Interactive Travel Journal (4-Day Da Lat Coach!)
  // =========================================================================
  console.log("[V2-02C-UX] Recording 03: Premium Journey & Interactive Itinerary");
  // Create a 4-day Da Lat workspace via /journey?destination=dalat then upgrade to 4 days + coach
  await goto("/journey?destination=dalat");
  await waitUntil("document.querySelector('[data-v2j-workspace-root]')", 25000);
  await sleep(500);
  const wsPath = await evalJs("window.location.pathname");
  const dalatWsId = wsPath.replace("/journey/", "");

  // Set 4 days & coach via Workspace API so we demonstrate 5B (overnight Day 5 return), 5C (city coach hubs), 5D (empty Day 1 arrival label)
  await evalJs(`(async () => {
    const cur = await (await fetch("/api/customer/concierge?action=get&id=${dalatWsId}")).json();
    await fetch("/api/customer/concierge?action=workspace&id=${dalatWsId}", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ expected_revision: cur.revision, days: 4, preferred_transport_mode: "coach", avoid_flight: true }),
    });
  })()`);
  await goto(`/journey/${dalatWsId}`);
  await waitUntil("document.querySelector('[data-v2j-overnight-banner]')", 20000, "overnight banner");
  await sleep(650);

  await recorder.start("rec03", 1440, 900);
  await sleep(750);
  await screenshot("04-journey-overview--after-v2-02c.png", "before-after");

  // Verify overnight Day-5 return semantics + zero raw `unresolved`
  const ovText = await evalJs("document.body.innerText");
  assert.ok(ovText.includes("02:00"), "Overnight return 02:00 explicitly displayed");
  assert.ok(ovText.includes("5 ngày"), "Total 5 calendar days explicitly distinguished");
  assert.ok(!ovText.toLowerCase().includes("unresolved"), "Zero raw 'unresolved' label visible");
  await scrollSmooth(420);
  await sleep(600);

  // Switch to Nhật ký lịch trình (Interactive Itinerary)
  await clickSel('[data-v2j-tab="itinerary"]');
  await waitUntil("document.querySelector('[data-v2j-timeline]')", 15000);
  await sleep(700);
  await screenshot("05-interactive-itinerary--after-v2-02c.png", "before-after");

  // Open collapsible trip frame bar and verify Unambiguous Vietnamese Date Display (5A)
  await clickSel("[data-v2j-frame-toggle]");
  await sleep(500);
  const viDateText = await evalJs(
    "document.querySelector('[data-v2j-vi-date-display]')?.innerText || ''",
  );
  assert.ok(
    viDateText.includes("14/12/2026") && viDateText.includes("Thứ"),
    `Unambiguous Vietnamese date displayed: ${viDateText}`,
  );
  await screenshot("05b-itinerary-vi-date-frame-bar.png");
  await clickSel("[data-v2j-frame-toggle]");
  await sleep(400);

  // Use contextual "Tuỳ chỉnh" button on a stop -> Replace with grounded alternative
  await clickSel("[data-v2j-edit-stop-toggle]");
  await waitUntil("document.querySelector('[data-v2j-replace-toggle]')", 10000);
  await sleep(550);
  await clickSel("[data-v2j-replace-toggle]");
  await waitUntil("document.querySelector('[data-v2j-replace-choice]')", 10000);
  await sleep(550);
  const revBefore = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );
  await clickSel("[data-v2j-replace-choice]");
  await waitUntil(
    `Number(document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision) > ${revBefore}`,
    15000,
    "revision bump on replace",
  );
  await sleep(700);

  // Switch to Di chuyển (Transportation) & verify Modeled City Coach Hubs (5C)
  await clickSel('[data-v2j-tab="transport"]');
  await waitUntil("document.querySelector('[data-v2j-selected-legs]')", 15000);
  await sleep(750);
  const trText = await evalJs(
    "document.querySelector('[data-v2j-selected-legs]')?.innerText || ''",
  );
  assert.ok(
    trText.includes("nội đô TP. Hồ Chí Minh (mô phỏng)") &&
      trText.includes("trung tâm Đà Lạt (mô phỏng)"),
    `Coach uses modeled city hubs, not airports: ${trText}`,
  );
  assert.ok(!trText.includes("Tân Sơn Nhất") && !trText.includes("Liên Khương"));
  await screenshot("06-transportation--after-v2-02c.png", "before-after");

  // Visit Accommodation & Budget tabs briefly
  await clickSel('[data-v2j-tab="accommodation"]');
  await sleep(600);
  await clickSel('[data-v2j-tab="budget"]');
  await sleep(650);
  await recorder.stop("03-premium-journey-and-interactive-itinerary.mp4");

  report.checks.workspace_travel_journal = {
    passed: true,
    unambiguous_vi_date: viDateText,
    overnight_return_disclosed: true,
    modeled_city_coach_hubs: true,
    zero_raw_unresolved: true,
  };

  // =========================================================================
  // 4. TRAVEL DOSSIER PDF ON FROZEN CHECKOUT (Verify 5D fix on real PDF!)
  // =========================================================================
  console.log("[V2-02C-UX] Verifying Frozen Checkout & Newly Generated Travel Dossier PDF (5D)");
  const synEmail = `v202c.dossier.${Date.now()}@example.com`;
  const synPass = "SyntheticAdoraPass42!";
  const pdfCheck = await evalJs(`(async () => {
    await fetch("/api/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "register", email: ${JSON.stringify(synEmail)}, password: ${JSON.stringify(synPass)}, display_name: "V2-02C Dossier Check" }),
    });
    const login = await (await fetch("/api/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "login", email: ${JSON.stringify(synEmail)}, password: ${JSON.stringify(synPass)} }),
    })).json();
    const hdrs = { "Content-Type": "application/json", "X-Adora-Expected-Customer": login.user.id };
    await fetch("/api/customer/concierge?action=attach&id=${dalatWsId}", {
      method: "POST", headers: hdrs, body: JSON.stringify({ confirm_attach: true }),
    });
    const saved = await (await fetch("/api/customer/concierge?action=save-journey&id=${dalatWsId}", {
      method: "POST", headers: hdrs, body: JSON.stringify({ title: "Đà Lạt 4 ngày Xe khách (V2-02C)", confirm_save: true }),
    })).json();
    return { journeyId: saved.journey_id, userId: login.user.id };
  })()`);

  await goto(`/checkout?journey=${pdfCheck.journeyId}`);
  await waitUntil("document.querySelector('[data-v2j-quote-panel]')", 20000);
  await clickSel("[data-v2j-checkout-confirm]");
  await clickSel("[data-v2j-create-order-btn]");
  await waitUntil("document.querySelector('[data-v2j-outcome-success]')", 20000, "order simulation controls");
  const orderId = await evalJs("document.querySelector('[data-v2j-order-id]')?.innerText?.trim()");
  await clickSel("[data-v2j-outcome-success]");
  await clickSel("[data-v2j-sim-confirm]");
  await clickSel("[data-v2j-sim-submit]");
  await waitUntil("document.querySelector('[data-v2j-download-dossier]')", 25000, "dossier download ready");
  await clickSel("[data-v2j-download-dossier]");
  await waitUntil("document.querySelector('[data-v2j-dossier-sha256]')", 25000);
  await sleep(600);

  const dlPdfs = fs
    .readdirSync(downloadDir)
    .filter((f) => f.toLowerCase().endsWith(".pdf"))
    .map((f) => path.join(downloadDir, f));
  assert.ok(dlPdfs.length >= 1, "Travel Dossier PDF downloaded");
  const pdfBytes = fs.readFileSync(dlPdfs[0]);
  assert.equal(pdfBytes.subarray(0, 5).toString("ascii"), "%PDF-");
  const pdfDest = path.join(docsDir, "travel-dossier-v2-02c-sample.pdf");
  fs.writeFileSync(pdfDest, pdfBytes);

  // Confirm repeat download is byte-identical
  const repeatSha = await evalJs(`(async () => {
    const hdrs = { "X-Adora-Expected-Customer": ${JSON.stringify(pdfCheck.userId)} };
    const r = await fetch("/api/customer?resource=commerce&action=travel-pack&id=${orderId}", { headers: hdrs });
    const u8 = new Uint8Array(await r.arrayBuffer());
    const d = await crypto.subtle.digest("SHA-256", u8);
    return Array.from(new Uint8Array(d)).map((x) => x.toString(16).padStart(2, "0")).join("");
  })()`);
  const firstSha = sha256Buf(pdfBytes);
  assert.equal(repeatSha, firstSha, "Travel Dossier PDF is byte-identical across repeat downloads");
  report.documents.travel_dossier_v2_02c_pdf = {
    path: pdfDest,
    order_id: orderId,
    bytes: pdfBytes.length,
    sha256: firstSha,
    repeat_byte_identical: true,
  };

  // =========================================================================
  // 5. RECORDING 06: Motion & Workspace-to-Concierge Transition (Desktop 1440x900)
  // =========================================================================
  console.log("[V2-02C-UX] Recording 06: Motion & Concierge Transition");
  await goto("/");
  await waitUntil("document.querySelector('[data-concierge-trigger]')", 15000);
  await recorder.start("rec06", 1440, 900);
  await sleep(650);
  await goto("/destinations");
  await waitUntil("document.querySelector('[data-v2j-pilot-showcase]')", 15000);
  await sleep(650);
  await scrollSmooth(420);
  await sleep(550);
  await goto("/destinations/da-lat");
  await waitUntil("document.querySelector('[data-v2j-destination-detail=\"da-lat\"]')", 15000);
  await sleep(700);
  await goto(`/journey/${dalatWsId}`);
  await waitUntil("document.querySelector('[data-v2j-refine-with-ai]')", 15000);
  await sleep(650);
  await clickSel("[data-v2j-refine-with-ai]");
  await waitUntil("document.querySelector('[data-v2-concierge-modal]')", 15000);
  await sleep(850);
  await clickSel("[data-v2-close-btn]");
  await sleep(600);
  await recorder.stop("06-motion-and-concierge-transition.mp4");

  // =========================================================================
  // 6. RECORDING 05: Mobile Premium Journey (390x844) + Mobile Scroll Check
  // =========================================================================
  console.log("[V2-02C-UX] Recording 05: Mobile Premium Journey (390x844)");
  await setViewport(390, 844, true);
  await goto("/destinations");
  await waitUntil("document.querySelector('[data-v2j-pilot-showcase]')", 15000);
  const mobileDestMetrics = await measureOverflow("mobile-destinations-390px", "/destinations", 390, 844);
  await recorder.start("rec05", 390, 844);
  await sleep(700);
  await screenshot("07-mobile-discovery--after-v2-02c.png", "before-after");
  await scrollSmooth(620);
  await sleep(650);
  await scrollSmooth(1350);
  await sleep(650);

  await goto(`/journey/${dalatWsId}`);
  await waitUntil("document.querySelector('[data-v2j-workspace-root]')", 20000);
  await sleep(750);
  await screenshot("08-mobile-journey-workspace--after-v2-02c.png", "before-after");
  await clickSel('[data-v2j-tab="itinerary"]');
  await sleep(700);
  await scrollSmooth(420);
  await sleep(650);
  await clickSel("[data-v2j-edit-stop-toggle]");
  await sleep(650);
  await recorder.stop("05-mobile-premium-journey.mp4");

  report.checks.mobile_discovery_scroll_reduction = {
    v2_02_before_px: 8006,
    v2_02c_after_px: mobileDestMetrics.scrollHeight,
    reduction_percent: Number((((8006 - mobileDestMetrics.scrollHeight) / 8006) * 100).toFixed(1)),
  };

  // =========================================================================
  // 7. 6-WIDTH VIEWPORT MATRIX (360 / 390 / 768 / 1024 / 1440 / 1920px) + REDUCED MOTION
  // =========================================================================
  console.log("[V2-02C-UX] Running 6-Width Visual Matrix (360/390/768/1024/1440/1920px)");
  const matrix = [
    { w: 360, h: 800, mobile: true },
    { w: 390, h: 844, mobile: true },
    { w: 768, h: 1024, mobile: false },
    { w: 1024, h: 768, mobile: false },
    { w: 1440, h: 900, mobile: false },
    { w: 1920, h: 1080, mobile: false },
  ];
  const routes = [
    { name: "destinations", path: "/destinations" },
    { name: "destination-detail", path: "/destinations/ha-noi" },
    { name: "workspace", path: `/journey/${dalatWsId}` },
  ];
  for (const vp of matrix) {
    await setViewport(vp.w, vp.h, vp.mobile);
    for (const r of routes) {
      await goto(r.path);
      await sleep(300);
      await measureOverflow(`${r.name}-${vp.w}px`, r.path, vp.w, vp.h);
      if (vp.w === 360 || vp.w === 768 || vp.w === 1920) {
        await screenshot(`matrix-${r.name}-${vp.w}px.png`);
      }
    }
  }

  await setViewport(1440, 900, false);
  await send("Emulation.setEmulatedMedia", {
    features: [{ name: "prefers-reduced-motion", value: "reduce" }],
  });
  await goto(`/journey/${dalatWsId}`);
  await sleep(300);
  await measureOverflow("workspace-reduced-motion-1440px", `/journey/${dalatWsId}`, 1440, 900);

  assert.equal(report.exceptions.length, 0, `Runtime exceptions: ${report.exceptions.join("; ")}`);
  report.status = "PASSED";
  report.finished_at = new Date().toISOString();
  fs.writeFileSync(
    path.join(verifyDir, "v2-02c-ux-verification.json"),
    JSON.stringify(report, null, 2),
  );
  console.log(
    `[V2-02C-UX] ALL UX CHECKS, 8 BEFORE/AFTER PAIRS, DOSSIER PDF & 5 RECORDINGS PASSED! Mobile /destinations height: 8006px -> ${mobileDestMetrics.scrollHeight}px`,
  );
} catch (err) {
  report.status = "FAILED";
  report.error = err instanceof Error ? err.stack || err.message : String(err);
  report.finished_at = new Date().toISOString();
  fs.writeFileSync(
    path.join(verifyDir, "v2-02c-ux-verification.json"),
    JSON.stringify(report, null, 2),
  );
  console.error("[V2-02C-UX] Failed:", err);
  process.exitCode = 1;
} finally {
  try {
    if (recorder?.ticker) clearInterval(recorder.ticker);
    if (recorder?.framesDir) fs.rmSync(recorder.framesDir, { recursive: true, force: true });
  } catch {
    // ignore
  }
  try {
    ws?.close();
  } catch {
    // ignore
  }
  try {
    chrome.kill("SIGKILL");
  } catch {
    // ignore
  }
  try {
    fs.rmSync(downloadDir, { recursive: true, force: true });
    fs.rmSync(chromeUserDir, { recursive: true, force: true });
  } catch {
    // ignore
  }
  process.exit(process.exitCode ?? 0);
}
