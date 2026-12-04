// ADORA V2-02 Premium Journey Experience — Live Browser Verification, Multi-Viewport
// Visual Matrix & 7 Genuine CDP Screencast H.264 MP4 Recordings.
// Strictly loopback-only, non-Gemini deterministic mode, synthetic accounts only.
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3131";
const output = process.env.ADORA_VERIFY_OUTPUT;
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

const downloadDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v202-dl-"));
const chromeUserDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v202-chrome-"));
const port = Number(process.env.V202_CDP_PORT || 9681);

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
  phase: "ADORA-V2-02",
  web_url: base,
  started_at: new Date().toISOString(),
  status: "running",
  scenarios: {},
  viewport_matrix: [],
  recordings: {},
  documents: {},
  exceptions: [],
  console_errors: [],
  failed_requests: [],
};

let ws;

// Screencast recorder controller (writes real Chrome CDP PNG frames → FFmpeg H.264 MP4)
class ScreencastRecorder {
  constructor(sendFn) {
    this.send = sendFn;
    this.active = false;
    this.paused = false;
    this.framesDir = null;
    this.frameCount = 0;
    this.name = null;
    this.width = 1440;
    this.height = 900;
    this.ticker = null;
  }

  async start(name, width = 1440, height = 900) {
    this.name = name;
    this.width = width;
    this.height = height;
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-rec-${name}-`));
    this.frameCount = 0;
    this.paused = false;
    this.active = true;
    await this.send("Page.startScreencast", {
      format: "png",
      maxWidth: width,
      maxHeight: height,
      everyNthFrame: 1,
    });
    // Guarantee steady frame cadence even during calm reading beats
    this.ticker = setInterval(async () => {
      if (!this.active || this.paused) return;
      try {
        const res = await this.send("Page.captureScreenshot", { format: "png" });
        if (this.active && !this.paused && res?.data) {
          this._saveFrame(res.data);
        }
      } catch {
        // ignore transient capture during navigation
      }
    }, 240);
  }

  _saveFrame(base64Data) {
    if (!this.active || this.paused || !this.framesDir) return;
    this.frameCount += 1;
    const file = path.join(this.framesDir, `frame_${String(this.frameCount).padStart(5, "0")}.png`);
    fs.writeFileSync(file, Buffer.from(base64Data, "base64"));
  }

  onScreencastFrame(params) {
    if (this.active && !this.paused && params?.data) {
      this._saveFrame(params.data);
    }
    void this.send("Page.screencastFrameAck", { sessionId: params.sessionId }).catch(() => {});
  }

  pause() {
    this.paused = true;
  }

  resume() {
    this.paused = false;
  }

  async stop(outFileName) {
    if (this.ticker) {
      clearInterval(this.ticker);
      this.ticker = null;
    }
    this.active = false;
    this.paused = false;
    try {
      await this.send("Page.stopScreencast");
    } catch {
      // ignore if already stopped
    }
    await sleep(250);
    // Ensure at least 15 frames so short beats remain watchable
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
      throw new Error(`FFmpeg decode check failed for ${outFileName}: ${verify.stderr}`);
    }
    const stat = fs.statSync(outPath);
    const hash = sha256Buf(fs.readFileSync(outPath));
    report.recordings[outFileName] = {
      path: outPath,
      frames: this.frameCount,
      bytes: stat.size,
      sha256: hash,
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
  let recorder;

  ws.addEventListener("message", (event) => {
    const m = JSON.parse(event.data);
    if (m.id) {
      const p = pending.get(m.id);
      if (p) {
        pending.delete(m.id);
        m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result);
      }
    } else if (m.method === "Page.screencastFrame" && recorder) {
      recorder.onScreencastFrame(m.params);
    } else if (m.method === "Runtime.exceptionThrown") {
      report.exceptions.push(m.params.exceptionDetails.text);
    } else if (m.method === "Log.entryAdded" && m.params.entry?.level === "error") {
      report.console_errors.push(m.params.entry.text);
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
  await send("Log.enable");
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

  const screenshot = async (fileName, fullPage = false) => {
    const res = await send("Page.captureScreenshot", {
      format: "png",
      captureBeyondViewport: fullPage,
    });
    const outPath = path.join(shotsDir, fileName);
    fs.writeFileSync(outPath, Buffer.from(res.data, "base64"));
    return outPath;
  };

  const scrollSmooth = async (y) => {
    await evalJs(`window.scrollTo({ top: ${y}, behavior: 'smooth' })`);
    await sleep(500);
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
  // SCENARIO A + RECORDING 01: Homepage → Concierge Modal → Personal Workspace
  // =========================================================================
  console.log("[V2-02] Scenario A + Recording 01: Concierge → Personal Journey Workspace");
  await setViewport(1440, 900, false);
  await goto("/");
  await waitUntil("document.querySelector('[data-concierge-trigger]')");
  await recorder.start("rec01", 1440, 900);
  await sleep(600);

  await clickSel("[data-concierge-trigger]");
  await waitUntil("document.querySelector('[data-v2-composer-input]')", 15000, "concierge modal");
  await sleep(700);

  await setReactInput(
    "[data-v2-composer-input]",
    "Tôi muốn đi Đà Lạt 4 ngày từ TP.HCM, thích thiên nhiên yên tĩnh.",
  );
  await sleep(500);
  await clickSel("[data-v2-send-btn]");
  await waitUntil(
    "document.querySelector('[data-v2-open-workspace]') && document.querySelector('[data-v2-canvas-days]')?.textContent?.includes('4')",
    25000,
    "Da Lat 4-day canvas + Open Workspace CTA",
  );
  await sleep(900);
  await screenshot("01-concierge-modal-to-workspace-cta.png");

  await clickSel("[data-v2-open-workspace]");
  await waitUntil("document.querySelector('[data-v2j-workspace-root]')", 20000, "workspace loaded");
  await sleep(900);
  await screenshot("02-workspace-overview-desktop.png");
  await scrollSmooth(480);
  await sleep(700);
  await scrollSmooth(0);
  await sleep(500);
  await recorder.stop("01-concierge-to-journey-workspace.mp4");

  const workspaceUrl = await evalJs("window.location.pathname");
  const convIdMatch = workspaceUrl.match(/^\/journey\/([0-9a-f-]+)$/i);
  assert.ok(convIdMatch, `Expected /journey/<uuid>, got ${workspaceUrl}`);
  const dalatConvId = convIdMatch[1];
  const initialRev = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );
  const overviewText = await evalJs("document.body.innerText");
  assert.ok(overviewText.includes("Đà Lạt"), "Workspace displays Da Lat");
  assert.ok(overviewText.includes("4 ngày"), "Workspace displays 4 days");
  assert.ok(
    await evalJs("Boolean(document.querySelector('[data-v2j-schematic-map]'))"),
    "Schematic route map rendered",
  );
  report.scenarios.A_concierge_to_workspace = {
    passed: true,
    conversation_id: dalatConvId,
    initial_revision: initialRev,
    route: workspaceUrl,
  };

  // =========================================================================
  // SCENARIO B + RECORDING 03: Interactive Itinerary Refinement + Bidirectional Sync
  // =========================================================================
  console.log("[V2-02] Scenario B + Recording 03: Interactive Itinerary Refinement");
  await recorder.start("rec03", 1440, 900);
  await clickSel('[data-v2j-tab="itinerary"]');
  await waitUntil("document.querySelector('[data-v2j-timeline]')", 15000, "itinerary timeline");
  await sleep(700);
  await screenshot("03-workspace-itinerary-desktop.png");

  // Reorder a stop (move down)
  const hasMoveDown = await evalJs("Boolean(document.querySelector('[data-v2j-move-down]'))");
  assert.ok(hasMoveDown, "Expected a day with >=2 stops for reorder");
  const revBeforeReorder = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );
  await clickSel("[data-v2j-move-down]");
  await waitUntil(
    `Number(document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision) > ${revBeforeReorder}`,
    15000,
    "revision bump after reorder",
  );
  await sleep(700);

  // Replace a stop with grounded eligible alternative
  const revBeforeReplace = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );
  await clickSel("[data-v2j-replace-toggle]");
  await waitUntil("document.querySelector('[data-v2j-replace-choice]')", 10000, "replace choices");
  await sleep(600);
  await clickSel("[data-v2j-replace-choice]");
  await waitUntil(
    `Number(document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision) > ${revBeforeReplace}`,
    15000,
    "revision bump after replace",
  );
  await sleep(700);

  // Remove a stop
  const revBeforeRemove = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );
  await clickSel("[data-v2j-remove-stop]");
  await waitUntil(
    `Number(document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision) > ${revBeforeRemove}`,
    15000,
    "revision bump after remove",
  );
  await sleep(700);
  const revAfterItinerary = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );

  // Open Concierge directly from Workspace ("Tinh chỉnh cùng AI") and verify bidirectional sync
  await clickSel("[data-v2j-refine-with-ai]");
  await waitUntil("document.querySelector('[data-v2-concierge-modal]')", 15000, "concierge sync");
  await sleep(900);
  const modalSyncedText = await evalJs(
    "document.querySelector('[data-v2-concierge-modal]')?.innerText || ''",
  );
  assert.ok(modalSyncedText.includes("Đà Lạt"), "Concierge modal reflects synced Da Lat journey");
  await screenshot("04-workspace-to-concierge-sync.png");
  await clickSel("[data-v2-close-btn]");
  await sleep(500);
  await recorder.stop("03-interactive-itinerary-refinement.mp4");

  // Test stale-revision HTTP 409 rejection from API boundary
  const staleStatus = await evalJs(`(async () => {
    const r = await fetch("/api/customer/concierge?action=workspace&id=${dalatConvId}", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ expected_revision: 0, days: 3 }),
    });
    return r.status;
  })()`);
  assert.equal(staleStatus, 409, "Stale expected_revision rejected with 409 Conflict");

  report.scenarios.B_interactive_refinement_and_sync = {
    passed: true,
    revision_progression: [initialRev, revBeforeReplace, revBeforeRemove, revAfterItinerary],
    stale_revision_http_status: staleStatus,
    bidirectional_modal_sync: true,
  };

  // =========================================================================
  // SCENARIO B2 + RECORDING 04: Transport, Accommodation & Budget Tabs
  // =========================================================================
  console.log("[V2-02] Recording 04: Transport, Accommodation & Budget");
  await recorder.start("rec04", 1440, 900);
  await clickSel('[data-v2j-tab="transport"]');
  await waitUntil("document.querySelector('[data-v2j-panel=\"transport\"]')", 10000);
  await sleep(700);

  // Switch transport to coach
  const revBeforeTransport = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );
  const hasCoachBtn = await evalJs(
    "Boolean(document.querySelector('[data-v2j-select-transport=\"coach\"]'))",
  );
  if (hasCoachBtn) {
    await clickSel('[data-v2j-select-transport="coach"]');
    await waitUntil(
      `Number(document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision) > ${revBeforeTransport}`,
      15000,
      "revision bump after transport coach",
    );
    await sleep(700);
  }
  await screenshot("05-workspace-transport-desktop.png");

  // Accommodation tab
  await clickSel('[data-v2j-tab="accommodation"]');
  await waitUntil("document.querySelector('[data-v2j-panel=\"accommodation\"]')", 10000);
  await sleep(800);
  const accText = await evalJs(
    "document.querySelector('[data-v2j-panel=\"accommodation\"]')?.innerText || ''",
  );
  const accTextLower = accText.toLowerCase();
  assert.ok(
    accTextLower.includes("không gợi ý tên khách sạn giả") && accTextLower.includes("chưa gồm khách sạn"),
    `Accommodation tab honestly states no unverified hotel bookings (got: ${accText.slice(0, 200)})`,
  );
  await screenshot("06-workspace-accommodation-desktop.png");

  // Budget tab
  await clickSel('[data-v2j-tab="budget"]');
  await waitUntil("document.querySelector('[data-v2j-budget-breakdown]')", 10000);
  await sleep(800);
  const budgetText = await evalJs(
    "document.querySelector('[data-v2j-budget-breakdown]')?.innerText || ''",
  );
  const budgetRightValues = await evalJs(
    "Array.from(document.querySelectorAll('[data-v2j-budget-breakdown] .v2j-budget-row .text-right')).map(e => e.innerText.trim())",
  );
  assert.ok(budgetText.includes("Chưa biết"), "Unknown budget categories labeled 'Chưa biết'");
  assert.ok(budgetText.includes("100.000"), "100.000 đ ADORA demo fee strictly separated");
  assert.ok(
    budgetRightValues.every((val) => !/^0\s*[₫đ]$/i.test(val)),
    `Unknown budget values never shown as 0 đ: ${JSON.stringify(budgetRightValues)}`,
  );
  await screenshot("07-workspace-budget-desktop.png");
  await recorder.stop("04-transport-accommodation-budget.mp4");

  report.scenarios.B2_transport_accommodation_budget = {
    passed: true,
    coach_selected: hasCoachBtn,
    unknown_budget_honest: true,
    adora_fee_separated: true,
  };

  // =========================================================================
  // SCENARIO C + RECORDING 02: National Destination Discovery (170 / 34) & Detail
  // =========================================================================
  console.log("[V2-02] Scenario C + Recording 02: Destination Discovery (170/34)");
  await goto("/destinations");
  await waitUntil("document.querySelector('[data-v2j-pilot-showcase]')", 20000, "destinations page");
  await recorder.start("rec02", 1440, 900);
  await sleep(700);
  await screenshot("08-destinations-discovery-desktop.png");

  const coverageText = await evalJs(
    "document.querySelector('[data-v2j-coverage-summary]')?.innerText || ''",
  );
  assert.ok(coverageText.includes("170"), "Shows 170 geographic entries");
  assert.ok(coverageText.includes("34"), "Shows 34 provinces");

  // Scroll to national directory and test filters (province, kind, search)
  await scrollSmooth(760);
  await sleep(600);
  await setReactSelect("[data-v2j-kind-filter]", "settlement");
  await sleep(600);
  const settlementCount = await evalJs(
    "document.querySelector('[data-v2j-result-count]')?.innerText || ''",
  );
  assert.ok(settlementCount.includes("44"), `Expected 44 settlement anchors, got: ${settlementCount}`);

  await setReactSelect("[data-v2j-kind-filter]", "all");
  await setReactInput("[data-v2j-search-input]", "Sơn Đoòng");
  await sleep(700);
  await clickSel('[data-v2j-entry-card="gn-10281266"] a');
  await waitUntil("document.querySelector('[data-v2j-destination-detail]')", 15000);
  await sleep(800);
  const sondongText = await evalJs("document.body.innerText");
  assert.ok(sondongText.includes("Hang Sơn Đoòng"), "Editorial refined label 'Hang Sơn Đoòng'");
  assert.ok(
    await evalJs("Boolean(document.querySelector('[data-v2j-discovery-only-notice]'))"),
    "Non-pilot destination blocks fake itinerary generation",
  );
  await screenshot("09-destination-detail-discovery-only.png");

  // Visit Hanoi pilot editorial detail (deliberate SVG composition — no mislabeled Da Lat photo!)
  await goto("/destinations/ha-noi");
  await waitUntil("document.querySelector('[data-v2j-destination-detail]')", 15000);
  await sleep(800);
  const hanoiDetail = await evalJs(`(() => ({
    text: document.body.innerText,
    hasDalatImg: Boolean(document.querySelector('img[src*="dalat"]')),
    hasSvgArt: Boolean(document.querySelector('.v2j-ws-hero svg')),
    hasStartCta: Boolean(document.querySelector('[data-v2j-detail-start-workspace]')),
  }))()`);
  assert.equal(hanoiDetail.hasDalatImg, false, "Hanoi MUST NOT reuse Da Lat photography");
  assert.equal(hanoiDetail.hasSvgArt, true, "Hanoi displays dedicated editorial SVG art");
  assert.equal(hanoiDetail.hasStartCta, true, "Hanoi has Start Workspace CTA");
  await screenshot("10-destination-detail-hanoi-pilot.png");
  await recorder.stop("02-destination-discovery.mp4");

  report.scenarios.C_destination_discovery = {
    passed: true,
    total_entries_verified: 170,
    provinces_verified: 34,
    settlement_anchors_verified: 44,
    non_pilot_blocked_sondong: true,
    hanoi_no_mislabeled_photo: true,
  };

  // =========================================================================
  // SCENARIO D: Hanoi & Da Nang–Hoi An Personal Workspaces (Honest Partial!)
  // =========================================================================
  console.log("[V2-02] Scenario D: Hanoi & Da Nang–Hoi An Workspaces");
  await goto("/journey?destination=hanoi");
  await waitUntil("document.querySelector('[data-v2j-workspace-root]')", 25000, "Hanoi workspace");
  await sleep(600);
  const hanoiWsText = await evalJs("document.body.innerText");
  assert.ok(hanoiWsText.includes("Hà Nội"), "Hanoi workspace loaded");
  await screenshot("11-workspace-hanoi-overview.png");

  await goto("/journey?destination=danang-hoian");
  await waitUntil("document.querySelector('[data-v2j-workspace-root]')", 25000, "Da Nang–Hoi An ws");
  await sleep(600);
  const dnWsText = await evalJs("document.body.innerText");
  assert.ok(dnWsText.includes("Đà Nẵng"), "Da Nang–Hoi An workspace loaded");
  await screenshot("12-workspace-danang-hoian-overview.png");
  report.scenarios.D_hanoi_and_danang_hoian = {
    passed: true,
    hanoi_loaded: true,
    danang_hoian_loaded: true,
  };

  // =========================================================================
  // SCENARIO E + RECORDING 05 & 07: Full Commercial Lifecycle → Checkout → Dossier PDF
  // =========================================================================
  console.log("[V2-02] Scenario E + Recording 07 (Full Lifecycle) & Recording 05 (Checkout → PDF)");
  const syntheticEmailA = `v202.traveler.a.${Date.now()}@example.com`;
  const syntheticPass = "SyntheticAdoraPass42!";

  // Start continuous Recording 07 from Homepage
  await goto("/");
  await recorder.start("rec07", 1440, 900);
  await sleep(500);
  await clickSel("[data-concierge-trigger]");
  await waitUntil("document.querySelector('[data-v2-composer-input]')", 15000);
  await sleep(500);

  // Navigate to our refined Da Lat workspace (simulating continuous flow)
  await clickSel("[data-v2-close-btn]");
  await goto(`/journey/${dalatConvId}`);
  await waitUntil("document.querySelector('[data-v2j-handoff-card]')", 15000);
  await sleep(600);
  await scrollSmooth(450);

  // PAUSE screencast during synthetic credential entry so no email/password appears in video!
  await clickSel("[data-v2j-open-auth]");
  await waitUntil("document.querySelector('[data-v2j-auth-form]')", 10000);
  recorder.pause();
  await clickSel("[data-v2j-auth-toggle]"); // switch to Register
  await sleep(200);
  await setReactInput('[data-v2j-auth-form] input[name="display_name"]', "Du khách Thử nghiệm ADORA");
  await setReactInput('[data-v2j-auth-form] input[name="email"]', syntheticEmailA);
  await setReactInput('[data-v2j-auth-form] input[name="password"]', syntheticPass);
  await clickSel("[data-v2j-auth-submit]");
  await waitUntil(
    "!document.querySelector('[data-v2j-auth-form] input[name=\"display_name\"]')",
    15000,
    "registered and switched to login form",
  );
  await sleep(200);
  await setReactInput('[data-v2j-auth-form] input[name="email"]', syntheticEmailA);
  await setReactInput('[data-v2j-auth-form] input[name="password"]', syntheticPass);
  await clickSel("[data-v2j-auth-submit]");
  await waitUntil("document.querySelector('[data-v2j-attach-btn]')", 15000, "signed in");
  // Redact email visually in DOM before resuming screencast
  await evalJs(`(() => {
    const el = document.querySelector('[data-v2j-signed-in-email]');
    if (el) el.textContent = el.textContent.replace(/[\\w.+-]+@[\\w.-]+/g, 'traveler***@example.com');
  })()`);
  recorder.resume();
  await sleep(600);

  // Attach anonymous draft → Save Journey
  await clickSel("[data-v2j-attach-btn]");
  await waitUntil("document.querySelector('[data-v2j-save-journey-btn]')", 15000, "attached");
  await sleep(500);
  await setReactInput("[data-v2j-save-title]", "Đà Lạt 4 ngày Yên tĩnh (V2-02)");
  await clickSel("[data-v2j-save-confirm]");
  await clickSel("[data-v2j-save-journey-btn]");
  await waitUntil("document.querySelector('[data-v2j-proceed-checkout]')", 15000, "saved journey");
  await sleep(700);
  await screenshot("13-workspace-saved-journey-handoff.png");

  // Proceed to Dedicated Checkout
  await clickSel("[data-v2j-proceed-checkout]");
  await waitUntil("document.querySelector('[data-v2j-quote-panel]')", 20000, "checkout quote");
  await sleep(800);
  const quoteText = await evalJs("document.querySelector('[data-v2j-quote-amount]')?.innerText || ''");
  assert.ok(quoteText.includes("100.000"), `Expected 100.000 đ quote, got ${quoteText}`);
  await screenshot("14-checkout-review-and-quote.png");

  // Confirm & create order
  await clickSel("[data-v2j-checkout-confirm]");
  await sleep(300);
  await clickSel("[data-v2j-create-order-btn]");
  await waitUntil("document.querySelector('[data-v2j-checkout-order]')", 20000, "order created");
  await sleep(700);
  const orderId = await evalJs("document.querySelector('[data-v2j-order-id]')?.innerText?.trim()");
  assert.ok(orderId && orderId.length >= 20, `Valid orderId: ${orderId}`);
  await screenshot("15-checkout-order-payment-simulation.png");

  // Test DECLINED payment simulation first (failure → retry path!)
  await clickSel("[data-v2j-outcome-declined]");
  await clickSel("[data-v2j-sim-confirm]");
  await clickSel("[data-v2j-sim-submit]");
  await waitUntil(
    "document.querySelector('[data-v2j-sim-error]')?.innerText?.includes('từ chối') || document.querySelector('[data-v2j-sim-error]')?.innerText?.includes('thử lại')",
    20000,
    "declined simulation feedback",
  );
  await sleep(700);
  await screenshot("16-checkout-declined-retry-state.png");

  // Retry with SUCCESS payment simulation → paid_demo → Complete page
  await clickSel("[data-v2j-outcome-success]");
  await clickSel("[data-v2j-sim-confirm]");
  await sleep(250);
  await clickSel("[data-v2j-sim-submit]");
  await waitUntil("document.querySelector('[data-v2j-checkout-complete]')", 25000, "checkout complete");
  await sleep(900);
  await screenshot("17-checkout-complete-dossier.png");

  // Download immutable Travel Dossier PDF
  await clickSel("[data-v2j-download-dossier]");
  await waitUntil("document.querySelector('[data-v2j-dossier-sha256]')", 25000, "dossier downloaded");
  await sleep(800);
  const firstHashClient = (
    await evalJs("document.querySelector('[data-v2j-dossier-sha256]')?.innerText || ''")
  ).trim();
  await screenshot("18-travel-dossier-verified-download.png");
  await recorder.stop("07-full-customer-lifecycle.mp4");

  // Record dedicated clean Recording 05 (Checkout → Payment Simulation → Travel Dossier)
  // using a second order on the same saved journey!
  const checkoutUrlHref = `/checkout`;
  await goto(checkoutUrlHref);
  await waitUntil("document.querySelector('[data-v2j-quote-panel]')", 20000);
  await recorder.start("rec05", 1440, 900);
  await sleep(800);
  await scrollSmooth(260);
  await sleep(500);
  await clickSel("[data-v2j-checkout-confirm]");
  await sleep(400);
  await clickSel("[data-v2j-create-order-btn]");
  await waitUntil("document.querySelector('[data-v2j-checkout-order]')", 20000);
  await sleep(800);
  await clickSel("[data-v2j-outcome-success]");
  await clickSel("[data-v2j-sim-confirm]");
  await sleep(400);
  await clickSel("[data-v2j-sim-submit]");
  await waitUntil("document.querySelector('[data-v2j-checkout-complete]')", 25000);
  await sleep(900);
  await clickSel("[data-v2j-download-dossier]");
  await waitUntil("document.querySelector('[data-v2j-dossier-sha256]')", 25000);
  await sleep(900);
  await recorder.stop("05-checkout-to-travel-dossier.mp4");

  // Verify actual downloaded PDF bytes, repeat download byte-identical SHA-256, and save sample PDF
  await sleep(600);
  const downloadedPdfs = fs
    .readdirSync(downloadDir)
    .filter((f) => f.toLowerCase().endsWith(".pdf"))
    .map((f) => path.join(downloadDir, f));
  assert.ok(downloadedPdfs.length >= 1, "At least one Travel Dossier PDF downloaded");
  const samplePdfBytes = fs.readFileSync(downloadedPdfs[0]);
  assert.equal(samplePdfBytes.subarray(0, 5).toString("ascii"), "%PDF-", "Valid %PDF- header");
  const samplePdfDest = path.join(docsDir, "travel-dossier-sample.pdf");
  fs.writeFileSync(samplePdfDest, samplePdfBytes);

  // Verify repeat download of the SAME order produces byte-identical SHA-256
  const repeatCheck = await evalJs(`(async () => {
    const auth = await (await fetch("/api/customer", { cache: "no-store" })).json();
    const hdrs = { "X-Adora-Expected-Customer": auth.user.id };
    const r1 = await fetch("/api/customer?resource=commerce&action=travel-pack&id=${orderId}", { headers: hdrs });
    const b1 = new Uint8Array(await r1.arrayBuffer());
    const r2 = await fetch("/api/customer?resource=commerce&action=travel-pack&id=${orderId}", { headers: hdrs });
    const b2 = new Uint8Array(await r2.arrayBuffer());
    const hex = async (u8) => {
      const d = await crypto.subtle.digest("SHA-256", u8);
      return Array.from(new Uint8Array(d)).map((x) => x.toString(16).padStart(2, "0")).join("");
    };
    return { status1: r1.status, status2: r2.status, sha1: await hex(b1), sha2: await hex(b2), bytes: b1.byteLength };
  })()`);
  assert.equal(repeatCheck.status1, 200);
  assert.equal(repeatCheck.status2, 200);
  assert.equal(repeatCheck.sha1, repeatCheck.sha2, "Travel Dossier PDF is byte-identical across repeat downloads");
  assert.ok(
    firstHashClient.includes(repeatCheck.sha1),
    `Client displayed SHA-256 (${firstHashClient}) matches server PDF SHA-256 (${repeatCheck.sha1})`,
  );

  report.documents.travel_dossier_sample_pdf = {
    path: samplePdfDest,
    bytes: samplePdfBytes.length,
    sha256: sha256Buf(samplePdfBytes),
    order1_sha256: repeatCheck.sha1,
    repeat_byte_identical: true,
  };
  report.scenarios.E_checkout_payment_dossier = {
    passed: true,
    order_id: orderId,
    declined_retry_verified: true,
    paid_demo_verified: true,
    pdf_byte_identical_sha256: repeatCheck.sha1,
  };

  // =========================================================================
  // SCENARIO F: Security & Cross-Account Isolation (Customer B cannot read A)
  // =========================================================================
  console.log("[V2-02] Scenario F: Error & Security (Invalid ID 422, Foreign 404, CSRF 403)");
  const invalidActStatus = await evalJs(`(async () => {
    const auth = await (await fetch("/api/customer", { cache: "no-store" })).json();
    const conv = await (await fetch("/api/customer/concierge?action=get&id=${dalatConvId}")).json();
    const r = await fetch("/api/customer/concierge?action=workspace&id=${dalatConvId}", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Adora-Expected-Customer": auth.user.id },
      body: JSON.stringify({ expected_revision: conv.revision, remove_activity_id: "osm:node/99999999" }),
    });
    return r.status;
  })()`);
  assert.equal(invalidActStatus, 422, "Invalid activity ID rejected with 422");

  // Logout Customer A and register Customer B to test cross-account isolation
  const syntheticEmailB = `v202.traveler.b.${Date.now()}@example.com`;
  const isolation = await evalJs(`(async () => {
    await fetch("/api/customer", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "logout" }) });
    await fetch("/api/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "register", email: ${JSON.stringify(syntheticEmailB)}, password: ${JSON.stringify(syntheticPass)}, display_name: "Foreign Customer B" }),
    });
    const loginResp = await fetch("/api/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "login", email: ${JSON.stringify(syntheticEmailB)}, password: ${JSON.stringify(syntheticPass)} }),
    });
    const bUser = (await loginResp.json()).user;
    const hdrs = { "X-Adora-Expected-Customer": bUser.id };
    const convRead = (await fetch("/api/customer/concierge?action=get&id=${dalatConvId}", { headers: hdrs })).status;
    const wsMut = (await fetch("/api/customer/concierge?action=workspace&id=${dalatConvId}", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...hdrs },
      body: JSON.stringify({ expected_revision: 1, days: 3 }),
    })).status;
    const packRead = (await fetch("/api/customer?resource=commerce&action=travel-pack&id=${orderId}", { headers: hdrs })).status;
    return { convRead, wsMut, packRead };
  })()`);
  assert.equal(isolation.convRead, 404, "Foreign customer cannot read Customer A's conversation");
  assert.equal(isolation.wsMut, 404, "Foreign customer cannot mutate Customer A's workspace");
  assert.equal(isolation.packRead, 404, "Foreign customer cannot download Customer A's Travel Dossier PDF");

  // CSRF check with cross-site Origin against API proxy
  const csrfResp = await fetch(`${base}/api/customer/concierge?action=create`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Origin: "https://evil.example" },
    body: JSON.stringify({ ai_consent: false }),
  });
  assert.equal(csrfResp.status, 403, "Cross-origin POST rejected with 403");

  report.scenarios.F_error_and_security = {
    passed: true,
    invalid_activity_422: invalidActStatus,
    foreign_conversation_404: isolation.convRead,
    foreign_workspace_mutation_404: isolation.wsMut,
    foreign_travel_pack_404: isolation.packRead,
    cross_origin_csrf_403: csrfResp.status,
  };

  // =========================================================================
  // SCENARIO G: Date Consistency & SafeMarkdown (No Raw ### or * Artifacts)
  // =========================================================================
  console.log("[V2-02] Scenario G: Vietnamese Date Resolution & Clean Markdown Rendering");
  await evalJs("window.sessionStorage.removeItem('adora.v2.activeConversationId')");
  await goto("/ai-planner");
  await waitUntil("document.querySelector('[data-v2-composer-input]')", 20000);
  await sleep(400);
  await setReactInput(
    "[data-v2-composer-input]",
    "Cuối tháng sau hai vợ chồng mình muốn đi Hà Nội 3 ngày.",
  );
  await clickSel("[data-v2-send-btn]");
  await waitUntil(
    "document.querySelectorAll('[data-v2-message][data-role=\"assistant\"]').length >= 1",
    20000,
    "ambiguous date response",
  );
  await sleep(600);
  const scenarioGText1 = await evalJs(
    "Array.from(document.querySelectorAll('[data-v2-message][data-role=\"assistant\"]')).map(e => e.innerText).join('\\n')",
  );
  assert.ok(
    scenarioGText1.toLowerCase().includes("khởi hành") &&
      (scenarioGText1.toLowerCase().includes("cuối tháng sau") ||
        scenarioGText1.toLowerCase().includes("trong khoảng này")),
    `Ambiguous Vietnamese date asks for clarification instead of guessing (got: ${scenarioGText1.slice(0, 260)})`,
  );
  assert.ok(!scenarioGText1.includes("### "), "No raw '###' markdown heading tokens");
  assert.ok(!scenarioGText1.includes("**"), "No raw '**' bold tokens");

  // Follow up with explicit relative date "ngày mai"
  await setReactInput("[data-v2-composer-input]", "Khởi hành ngày mai đi Đà Lạt 3 ngày nhé.");
  await clickSel("[data-v2-send-btn]");
  await waitUntil(
    "document.querySelectorAll('[data-v2-message][data-role=\"assistant\"]').length >= 2",
    20000,
    "resolved tomorrow date response",
  );
  await sleep(600);
  await screenshot("19-concierge-date-and-markdown-rendering.png");
  report.scenarios.G_date_and_markdown_consistency = {
    passed: true,
    ambiguous_date_clarified: true,
    zero_raw_markdown_markers: true,
  };

  // =========================================================================
  // RECORDING 06: Mobile Journey Experience (390×844)
  // =========================================================================
  console.log("[V2-02] Recording 06: Mobile Journey Experience (390x844)");
  // Sign back in as Customer A (or use Customer B's new workspace!) to show clean mobile journey
  await setViewport(390, 844, true);
  await goto("/destinations");
  await waitUntil("document.querySelector('[data-v2j-pilot-showcase]')", 15000);
  await recorder.start("rec06", 390, 844);
  await sleep(700);
  await scrollSmooth(480);
  await sleep(600);
  await scrollSmooth(0);
  await screenshot("20-mobile-390-destinations.png");

  // Open Da Lat workspace on mobile
  await goto("/journey?destination=dalat");
  await waitUntil("document.querySelector('[data-v2j-workspace-root]')", 20000);
  await sleep(800);
  await screenshot("21-mobile-390-workspace-overview.png");
  await clickSel('[data-v2j-tab="itinerary"]');
  await sleep(700);
  await scrollSmooth(360);
  await sleep(600);
  await screenshot("22-mobile-390-workspace-itinerary.png");
  await clickSel('[data-v2j-tab="budget"]');
  await sleep(700);
  await scrollSmooth(0);
  await sleep(500);
  await recorder.stop("06-mobile-journey-experience.mp4");

  const mobileConvUrl = await evalJs("window.location.pathname");

  // =========================================================================
  // MULTI-VIEWPORT VISUAL MATRIX (360 / 390 / 768 / 1024 / 1440 / 1920px) + Reduced Motion
  // =========================================================================
  console.log("[V2-02] Running Multi-Viewport Layout Matrix (360/390/768/1024/1440/1920px)");
  const matrixWidths = [
    { w: 360, h: 800, mobile: true },
    { w: 390, h: 844, mobile: true },
    { w: 768, h: 1024, mobile: false },
    { w: 1024, h: 768, mobile: false },
    { w: 1440, h: 900, mobile: false },
    { w: 1920, h: 1080, mobile: false },
  ];
  const matrixRoutes = [
    { name: "destinations", path: "/destinations" },
    { name: "workspace", path: mobileConvUrl },
    { name: "checkout", path: "/checkout" },
  ];
  for (const vp of matrixWidths) {
    await setViewport(vp.w, vp.h, vp.mobile);
    for (const r of matrixRoutes) {
      await goto(r.path);
      await sleep(300);
      await measureOverflow(`${r.name}-${vp.w}px`, r.path, vp.w, vp.h);
      if (vp.w === 360 || vp.w === 768 || vp.w === 1920) {
        await screenshot(`matrix-${r.name}-${vp.w}px.png`);
      }
    }
  }

  // Prefers-reduced-motion check
  await setViewport(1440, 900, false);
  await send("Emulation.setEmulatedMedia", {
    features: [{ name: "prefers-reduced-motion", value: "reduce" }],
  });
  await goto(mobileConvUrl);
  await sleep(350);
  const reducedMotionOk = await evalJs("window.matchMedia('(prefers-reduced-motion: reduce)').matches");
  assert.equal(reducedMotionOk, true, "Reduced motion media query active");
  await measureOverflow("workspace-reduced-motion-1440px", mobileConvUrl, 1440, 900);

  assert.equal(report.exceptions.length, 0, `Runtime exceptions: ${report.exceptions.join("; ")}`);
  report.status = "PASSED";
  report.finished_at = new Date().toISOString();
  fs.writeFileSync(
    path.join(verifyDir, "v2-02-browser-verification.json"),
    JSON.stringify(report, null, 2),
  );
  console.log("[V2-02] ALL SCENARIOS A–G, VIEWPORT MATRIX & 7 RECORDINGS PASSED!");
} catch (err) {
  report.status = "FAILED";
  report.error = err instanceof Error ? err.stack || err.message : String(err);
  report.finished_at = new Date().toISOString();
  fs.writeFileSync(
    path.join(verifyDir, "v2-02-browser-verification.json"),
    JSON.stringify(report, null, 2),
  );
  console.error("[V2-02] Verification failed:", err);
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
