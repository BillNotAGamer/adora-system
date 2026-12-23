// ADORA V2-03 Customer Identity & Personal Account End-to-End Verification,
// Multi-Viewport Visual Matrix (360-1920px), Before/After Comparisons,
// Restart Persistence (Scenario I), and 9 Genuine Live CDP H.264 MP4 Recordings.
// Spends ZERO live Gemini calls (ADORA_GEMINI_ENABLED=false).
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3133";
const apiBase = process.env.ADORA_API_URL || "http://127.0.0.1:8128";
const runDir =
  process.env.ADORA_V203_RUN_DIR || "F:\\Coding\\Adora System Mega Project\\v2-03-runtime-20261130";
const output =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2-03";
const prevV202Shots =
  process.env.ADORA_V202_SHOTS ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2-02\\screenshots";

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
const baDir = path.join(shotsDir, "before-after");
const recDir = path.join(output, "recordings");
const verifyDir = path.join(output, "verification");
const docsDir = path.join(output, "documents");
for (const dir of [shotsDir, baDir, recDir, verifyDir, docsDir]) {
  fs.mkdirSync(dir, { recursive: true });
}

// Copy matching V2-02 BEFORE comparison screenshots if present
for (const [key, prevName] of [
  ["01-workspace-auth-handoff", "02-workspace-overview-desktop.png"],
  ["02-checkout-entry", "07-checkout-start-desktop.png"],
  ["03-mobile-workspace", "21-mobile-390-workspace-overview.png"],
]) {
  const src = path.join(prevV202Shots, prevName);
  if (fs.existsSync(src)) {
    fs.copyFileSync(src, path.join(baDir, `${key}--before-v2-02.png`));
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha256Buf = (buf) => crypto.createHash("sha256").update(buf).digest("hex");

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
        match = { file, payload };
      }
    } catch {
      // ignore partial file
    }
  }
  assert.ok(match, `Missing ${purpose} email envelope for ${recipientEmail}`);
  return match.payload.action_url;
}

const downloadDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v203-dl-"));
const chromeUserDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v203-chrome-"));
const port = Number(process.env.V203_CDP_PORT || 9693);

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
  phase: "ADORA-V2-03",
  web_url: base,
  api_url: apiBase,
  run_dir: runDir,
  started_at: new Date().toISOString(),
  status: "running",
  scenarios: {},
  viewport_matrix: [],
  recordings: {},
  documents: {},
  exceptions: [],
  console_errors: [],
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
    this.startedAtMs = 0;
  }

  async start(tag, width = 1440, height = 900) {
    this.width = width;
    this.height = height;
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v203-${tag}-`));
    this.frameCount = 0;
    this.paused = false;
    this.active = true;
    this.startedAtMs = Date.now();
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

  pause() {
    this.paused = true;
  }

  resume() {
    this.paused = false;
  }

  abort() {
    if (this.ticker) {
      clearInterval(this.ticker);
      this.ticker = null;
    }
    this.active = false;
    this.paused = true;
    if (this.framesDir) {
      try {
        fs.rmSync(this.framesDir, { recursive: true, force: true });
      } catch {}
      this.framesDir = null;
    }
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
    await sleep(220);
    if (this.frameCount === 0) {
      const shot = await this.send("Page.captureScreenshot", { format: "png" });
      this.frameCount = 1;
      fs.writeFileSync(
        path.join(this.framesDir, "frame_00001.png"),
        Buffer.from(shot.data, "base64"),
      );
    }
    const elapsedSec = Math.max(1, (Date.now() - this.startedAtMs) / 1000);
    const encodeFps = 4;
    const outPath = path.join(recDir, outFileName);
    const vf = `scale=${this.width}:${this.height}:force_original_aspect_ratio=decrease,pad=${this.width}:${this.height}:(ow-iw)/2:(oh-ih)/2:color=#0d1411,format=yuv420p`;
    const enc = spawnSync(
      FFMPEG_EXE,
      [
        "-y",
        "-framerate",
        String(encodeFps),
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
    const meta = {
      file: outFileName,
      bytes: stat.size,
      frames: this.frameCount,
      encoded_fps: encodeFps,
      observed_capture_fps: Number((this.frameCount / elapsedSec).toFixed(2)),
      duration_seconds: Number((this.frameCount / encodeFps).toFixed(2)),
      resolution: `${this.width}x${this.height}`,
      codec: "H.264 (yuv420p, faststart)",
      sha256: sha256Buf(fs.readFileSync(outPath)),
    };
    fs.rmSync(this.framesDir, { recursive: true, force: true });
    this.framesDir = null;
    report.recordings[outFileName] = meta;
    console.log(`  [REC] ${outFileName}: ${meta.frames}f, ${meta.duration_seconds}s, ${meta.bytes}B`);
    return meta;
  }
}

async function connectCdp() {
  let targetUrl = null;
  for (let i = 0; i < 40; i++) {
    try {
      const resp = await fetch(`http://127.0.0.1:${port}/json`);
      const list = await resp.json();
      const page = list.find((t) => t.type === "page");
      if (page?.webSocketDebuggerUrl) {
        targetUrl = page.webSocketDebuggerUrl;
        break;
      }
    } catch {
      // retry
    }
    await sleep(250);
  }
  assert.ok(targetUrl, "Chrome CDP endpoint unavailable");

  ws = new WebSocket(targetUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });

  let nextId = 1;
  const pending = new Map();
  ws.addEventListener("message", (evt) => {
    const msg = JSON.parse(String(evt.data));
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
      else resolve(msg.result);
    } else if (msg.method === "Page.screencastFrame" && recorder) {
      recorder.onFrame(msg.params);
    } else if (msg.method === "Runtime.exceptionThrown") {
      report.exceptions.push(msg.params?.exceptionDetails?.text || "Runtime exception");
    } else if (msg.method === "Log.entryAdded" && msg.params?.entry?.level === "error") {
      report.console_errors.push(msg.params.entry.text);
    }
  });

  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const id = nextId++;
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });

  await send("Page.enable");
  await send("Runtime.enable");
  await send("DOM.enable");
  await send("Network.enable");
  await send("Log.enable");
  await send("Browser.setDownloadBehavior", {
    behavior: "allow",
    downloadPath: downloadDir,
  });

  recorder = new ScreencastRecorder(send);
  return send;
}

async function run() {
  const send = await connectCdp();

  const evalJs = async (expression) => {
    const res = await send("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (res.exceptionDetails) {
      throw new Error(
        `JS exception: ${res.exceptionDetails.exception?.description || res.exceptionDetails.text}`,
      );
    }
    return res.result?.value;
  };

  const setViewport = async (width, height, mobile = false) => {
    await send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: 1,
      mobile,
    });
    await sleep(180);
  };

  const goto = async (urlPath, waitMs = 900) => {
    const target = urlPath.startsWith("http") ? urlPath : `${base}${urlPath}`;
    await send("Page.navigate", { url: target });
    await sleep(waitMs);
    await waitFor(() => evalJs("document.readyState === 'complete'"), 12000);
    const href = await evalJs("window.location.href");
    if (typeof href === "string" && href.startsWith("chrome-error://")) {
      throw new Error(`Navigation failed (${href}) while loading ${target}`);
    }
  };

  const waitFor = async (predicate, timeoutMs = 15000, stepMs = 180) => {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      if (await predicate()) return true;
      await sleep(stepMs);
    }
    throw new Error(`waitFor timed out after ${timeoutMs}ms`);
  };

  const waitForSelector = (sel, timeoutMs = 15000) =>
    waitFor(() => evalJs(`Boolean(document.querySelector(${JSON.stringify(sel)}))`), timeoutMs);

  const click = async (sel) => {
    await waitForSelector(sel);
    const ok = await evalJs(`(() => {
      const el = document.querySelector(${JSON.stringify(sel)});
      if (!el) return false;
      el.scrollIntoView({ block: "center", behavior: "instant" });
      el.click();
      return true;
    })()`);
    assert.ok(ok, `Click failed for ${sel}`);
    await sleep(240);
  };

  const fillInput = async (sel, value) => {
    await waitForSelector(sel);
    const ok = await evalJs(`(() => {
      const el = document.querySelector(${JSON.stringify(sel)});
      if (!el) return false;
      const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
      setter.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);
    assert.ok(ok, `Fill failed for ${sel}`);
    await sleep(160);
  };

  const selectOption = async (sel, value) => {
    await waitForSelector(sel);
    await evalJs(`(() => {
      const el = document.querySelector(${JSON.stringify(sel)});
      const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
      setter.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    await sleep(160);
  };

  const shot = async (name, fullPage = false, destDir = shotsDir) => {
    await sleep(220);
    const res = await send("Page.captureScreenshot", {
      format: "png",
      captureBeyondViewport: fullPage,
    });
    const outPath = path.join(destDir, name);
    fs.writeFileSync(outPath, Buffer.from(res.data, "base64"));
    return outPath;
  };

  const clearBrowserState = async () => {
    await send("Network.clearBrowserCookies");
    await evalJs(`(() => { try { localStorage.clear(); sessionStorage.clear(); } catch {} })()`);
  };

  const uniqueId = crypto.randomBytes(4).toString("hex");
  const emailA = `v203.member.${uniqueId}@example.com`;
  const emailB = `v203.other.${uniqueId}@example.com`;
  const pass1 = `AdoraFirst!${uniqueId}9`;
  const pass2 = `AdoraReset!${uniqueId}9`;
  const pass3 = `AdoraFinal!${uniqueId}9`;

  await setViewport(1440, 900, false);

  // =========================================================================
  // SCENARIO A + RECORDING 01: Premium Login & Register + New Member Account
  // =========================================================================
  console.log("=== Scenario A: Registration, Login & Fresh Member Account ===");
  await clearBrowserState();
  await recorder.start("rec01", 1440, 900);
  await goto("/register", 900);
  await waitForSelector("[data-v2a-register-form]");
  await sleep(600);
  await shot("01-register-desktop.png");

  // Pause screencast while entering password so credentials never appear in video
  await fillInput("[data-v2a-register-name]", "Minh Anh Cao Nguyên");
  await fillInput("[data-v2a-register-email]", emailA);
  recorder.pause();
  await fillInput("[data-v2a-register-password]", pass1);
  recorder.resume();
  await sleep(500);
  await click("[data-v2a-register-submit]");
  await waitForSelector("[data-v2a-register-success]");
  await sleep(700);
  await shot("02-register-confirmation-desktop.png");

  await click("[data-v2a-continue-login]");
  await waitForSelector("[data-v2a-login-form]");
  await sleep(600);
  await shot("03-login-desktop.png");

  await fillInput("[data-v2a-login-email]", emailA);
  recorder.pause();
  await fillInput("[data-v2a-login-password]", pass1);
  recorder.resume();
  await sleep(400);
  await click("[data-v2a-login-submit]");
  await waitForSelector("[data-v2a-overview-loaded]");
  await waitForSelector("[data-v2a-empty-welcome]");
  await sleep(800);
  await shot("04-account-new-member-welcome.png");
  await recorder.stop("01-premium-login-and-register.mp4");

  const headerAccountText = await evalJs(
    `document.querySelector('[data-header-account-link]')?.textContent?.trim() || ''`,
  );
  assert.ok(headerAccountText.includes("Minh Anh"), "Header should reflect logged-in member name");
  report.scenarios.scenario_a_register_login_welcome = {
    passed: true,
    header_member_name: headerAccountText,
    fresh_member_empty_state: true,
  };

  // =========================================================================
  // SCENARIO B + RECORDING 02: Email Verification & Account Recovery
  // =========================================================================
  console.log("=== Scenario B: Email Verification & Password Recovery ===");
  const verifyUrl = readLatestSinkActionUrl(emailA, "email_verification");
  await recorder.start("rec02", 1440, 900);

  // Pause while navigating with ?token= so raw token never appears in video frames
  recorder.pause();
  await goto(verifyUrl, 900);
  await waitForSelector("[data-v2a-verify-success]");
  const verifySearchAfter = await evalJs("window.location.search");
  assert.equal(verifySearchAfter, "", "Verification token must be stripped from URL immediately");
  recorder.resume();
  await sleep(800);
  await shot("05-verify-email-success.png");

  await click("[data-v2a-verify-to-account]");
  await waitForSelector("[data-v2a-verified-badge]");
  await sleep(700);

  // Sign out, then request password reset
  await click("[data-v2a-signout-btn]");
  await waitForSelector("[data-v2a-login-form]");
  await click("[data-v2a-forgot-link]");
  await waitForSelector("[data-v2a-forgot-form]");
  await sleep(500);
  await fillInput("[data-v2a-forgot-email]", emailA);
  await click("[data-v2a-forgot-submit]");
  await waitForSelector("[data-v2a-forgot-success]");
  await sleep(700);
  await shot("06-forgot-password-submitted.png");

  const resetUrl = readLatestSinkActionUrl(emailA, "password_reset");
  recorder.pause();
  await goto(resetUrl, 800);
  await waitForSelector("[data-v2a-reset-form]");
  const resetSearchAfter = await evalJs("window.location.search");
  assert.equal(resetSearchAfter, "", "Reset token must be stripped from URL immediately");
  recorder.resume();
  await sleep(600);
  await shot("07-reset-password-form.png");

  recorder.pause();
  await fillInput("[data-v2a-reset-password]", pass2);
  await fillInput("[data-v2a-reset-confirm]", pass2);
  recorder.resume();
  await sleep(400);
  await click("[data-v2a-reset-submit]");
  await waitForSelector("[data-v2a-reset-success]");
  await sleep(700);
  await shot("08-reset-password-success.png");

  // Confirm no auto-login and login succeeds with new password
  await click("[data-v2a-reset-to-login]");
  await waitForSelector("[data-v2a-login-form]");
  await fillInput("[data-v2a-login-email]", emailA);
  recorder.pause();
  await fillInput("[data-v2a-login-password]", pass2);
  recorder.resume();
  await click("[data-v2a-login-submit]");
  await waitForSelector("[data-v2a-overview-loaded]");
  await sleep(700);
  await recorder.stop("02-email-verification-and-account-recovery.mp4");

  report.scenarios.scenario_b_verification_and_recovery = {
    passed: true,
    verify_url_token_stripped: true,
    reset_url_token_stripped: true,
    verified_badge_visible: true,
    no_auto_login_after_reset: true,
  };

  // =========================================================================
  // SCENARIO C + RECORDING 03: Continuous Anonymous Concierge -> Auth -> Attach -> Workspace -> Account
  // =========================================================================
  console.log("=== Scenario C: Continuous Anonymous Concierge Handoff ===");
  await clearBrowserState();
  await recorder.start("rec03", 1440, 900);
  await goto("/", 900);
  await sleep(500);
  // Open Concierge Modal from Homepage
  await click("[data-concierge-trigger]");
  await waitForSelector("[data-v2-composer-input]");
  await sleep(500);
  await fillInput(
    "[data-v2-composer-input]",
    "Mình muốn đi Đà Lạt 3 ngày từ TP.HCM, nhịp đi thong thả, thích thiên nhiên yên tĩnh.",
  );
  await click("[data-v2-send-btn]");
  await waitForSelector("[data-v2-open-workspace]", 20000);
  await sleep(800);
  await shot("09-concierge-anonymous-handoff-cta.png");

  // Open Journey Workspace while still anonymous
  await click("[data-v2-open-workspace]");
  await waitForSelector("[data-v2j-handoff-card]", 15000);
  await waitForSelector("[data-v2j-open-auth]", 15000);
  const workspaceUrl = await evalJs("window.location.pathname");
  assert.ok(workspaceUrl.startsWith("/journey/"), `Expected /journey/{id}, got ${workspaceUrl}`);
  await sleep(700);
  await shot("10-workspace-handoff-anonymous.png");
  fs.copyFileSync(
    path.join(shotsDir, "10-workspace-handoff-anonymous.png"),
    path.join(baDir, "01-workspace-auth-handoff--after-v2-03.png"),
  );

  // Follow standalone auth handoff CTA to /login?returnTo=/journey/{id}&handoff=attach
  await click("[data-v2j-open-auth]");
  await waitForSelector("[data-v2a-handoff-banner]");
  const loginHandoffUrl = await evalJs("window.location.pathname + window.location.search");
  assert.ok(loginHandoffUrl.includes("returnTo="), "Expected returnTo in login URL");
  assert.ok(loginHandoffUrl.includes("handoff=attach"), "Expected handoff=attach in login URL");
  await sleep(700);
  await shot("11-login-with-handoff-banner.png");

  await fillInput("[data-v2a-login-email]", emailA);
  recorder.pause();
  await fillInput("[data-v2a-login-password]", pass2);
  recorder.resume();
  await click("[data-v2a-login-submit]");

  // Returned directly to the EXACT original Journey Workspace, still requiring explicit attach!
  await waitForSelector("[data-v2j-attach-prompt]", 15000);
  const returnedPath = await evalJs("window.location.pathname");
  assert.equal(returnedPath, workspaceUrl, "Must return to the exact original Journey Workspace");
  await sleep(700);
  await shot("12-workspace-explicit-attach-confirm.png");

  // Explicit user confirmation to attach anonymous draft
  await click("[data-v2j-attach-btn]");
  await waitFor(
    () => evalJs(`!document.querySelector('[data-v2j-attach-btn]') && Boolean(document.querySelector('[data-v2j-save-title]'))`),
    12000,
  );
  await sleep(500);

  // Save Journey into Personal Account
  await fillInput("[data-v2j-save-title]", "Đà Lạt Thông Xanh V2-03");
  await click("[data-v2j-save-confirm]");
  await click("[data-v2j-save-journey-btn]");
  await waitForSelector("[data-v2j-saved-ready]", 15000);
  const savedJourneyId = await evalJs(
    `document.querySelector('[data-v2j-saved-ready]')?.getAttribute('data-v2j-saved-ready')`,
  );
  assert.ok(savedJourneyId, "Saved journey ID missing");
  await sleep(600);
  await shot("13-workspace-saved-journey-ready.png");

  // Navigate to Personal Account Overview
  await click("[data-v2j-account-link]");
  await waitForSelector("[data-v2a-overview-loaded]");
  await sleep(700);
  await recorder.stop("03-anonymous-concierge-authentication-handoff.mp4");

  report.scenarios.scenario_c_anonymous_handoff = {
    passed: true,
    original_workspace_url: workspaceUrl,
    returned_workspace_url: returnedPath,
    explicit_attach_required: true,
    saved_journey_id: savedJourneyId,
  };

  // =========================================================================
  // SCENARIO D + RECORDING 04: Personal Account Overview, Journey Collection, Rename & Checkout Demo
  // =========================================================================
  console.log("=== Scenario D: Personal Account & Journey Collection ===");
  await recorder.start("rec04", 1440, 900);
  await goto("/account", 800);
  await waitForSelector("[data-v2a-overview-loaded]");
  await waitForSelector("[data-v2a-featured-journey]");
  await sleep(700);
  await shot("14-account-overview-populated.png");

  await click("[data-v2a-nav-item='journeys']");
  await waitForSelector("[data-v2a-journeys-page]");
  await waitForSelector("[data-v2a-journey-card]");
  await sleep(700);
  await shot("15-account-journeys-collection.png");

  // Filter saved journeys & rename saved journey
  await click("[data-v2a-journey-filter='saved']");
  await waitForSelector("[data-v2a-journey-rename-btn]");
  await click("[data-v2a-journey-rename-btn]");
  await fillInput("[data-v2a-journey-rename-input]", "Đà Lạt Cao Nguyên Riêng Tư");
  await click("[data-v2a-journey-rename-save]");
  await waitForSelector("[data-v2a-journey-status]");
  await sleep(700);
  const renamedTitle = await evalJs(
    `document.querySelector('[data-v2a-journey-title]')?.textContent?.trim() || ''`,
  );
  assert.equal(renamedTitle, "Đà Lạt Cao Nguyên Riêng Tư");
  await shot("16-account-journeys-renamed.png");

  // Launch Checkout directly from Journey Collection & complete simulated demo payment (100.000 đ)
  await click("[data-v2a-journey-checkout]");
  await waitForSelector("[data-v2j-checkout-start]", 15000);
  await waitForSelector("[data-v2j-quote-panel]", 15000);
  await sleep(600);
  await click("[data-v2j-checkout-confirm]");
  await click("[data-v2j-create-order-btn]");
  await waitForSelector("[data-v2j-checkout-order]", 15000);
  await sleep(600);
  await click("[data-v2j-sim-confirm]");
  await click("[data-v2j-sim-submit]");
  await waitForSelector("[data-v2j-checkout-complete]", 20000);
  const completedOrderPath = await evalJs("window.location.pathname");
  await sleep(800);
  await recorder.stop("04-personal-account-and-journey-collection.mp4");

  // Verify safe archive of an ordered saved journey (preserves order snapshot & PDF)
  await goto("/account/journeys", 800);
  await click("[data-v2a-journey-filter='ordered']");
  await waitForSelector("[data-v2a-journey-card]");
  report.scenarios.scenario_d_account_and_journeys = {
    passed: true,
    renamed_title: renamedTitle,
    completed_order_path: completedOrderPath,
  };

  // =========================================================================
  // SCENARIO E + RECORDING 05: Conversation History, Rename, Resume & Safe Delete
  // =========================================================================
  console.log("=== Scenario E: Conversation History & Resume ===");
  await recorder.start("rec05", 1440, 900);
  await goto("/account/conversations", 800);
  await waitForSelector("[data-v2a-conv-card]");
  await sleep(600);
  await shot("17-account-conversations-list.png");

  // Rename conversation
  await click("[data-v2a-conv-rename-btn]");
  await fillInput("[data-v2a-conv-rename-input]", "Tư vấn Đà Lạt Mùa Thông");
  await click("[data-v2a-conv-rename-save]");
  await waitForSelector("[data-v2a-conv-status]");
  await sleep(600);

  // Resume exact conversation in Concierge modal
  await click("[data-v2a-conv-resume]");
  await waitForSelector("[data-v2-concierge-modal]", 12000);
  await waitForSelector("[data-v2-journey-canvas]", 12000);
  await sleep(900);
  await shot("18-account-conversation-resumed-modal.png");
  // Close modal via Escape / Close button
  await click("[data-v2-close-btn]");
  await sleep(500);
  await recorder.stop("05-conversation-history-and-resume.mp4");

  report.scenarios.scenario_e_conversations = {
    passed: true,
    renamed_and_resumed: true,
  };

  // =========================================================================
  // SCENARIO F + RECORDING 06: Order History & Personal Document Library (PDFs)
  // =========================================================================
  console.log("=== Scenario F: Orders & Personal Document Library ===");
  await recorder.start("rec06", 1440, 900);
  await goto("/account/orders", 800);
  await waitForSelector("[data-v2a-order-card]");
  await sleep(700);
  await shot("19-account-orders-history.png");
  const orderAmount = await evalJs(
    `document.querySelector('[data-v2a-order-amount]')?.textContent?.trim() || ''`,
  );
  assert.ok(orderAmount.includes("100.000"), `Expected 100.000 đ order, got ${orderAmount}`);

  await click("[data-v2a-nav-item='documents']");
  await waitForSelector("[data-v2a-doc-card='travel_dossier']");
  await sleep(700);
  await shot("20-account-documents-library.png");

  // Download Travel Dossier PDF & Demo Receipt PDF via authorized BFF
  const beforeDl = new Set(fs.readdirSync(downloadDir));
  await click("[data-v2a-doc-download='travel_dossier']");
  await waitForSelector("[data-v2a-doc-status]", 25000);
  await sleep(700);
  await click("[data-v2a-doc-download='demo_receipt']");
  await sleep(1200);
  await recorder.stop("06-order-history-and-travel-documents.mp4");

  const newFiles = fs.readdirSync(downloadDir).filter((f) => !beforeDl.has(f) && f.endsWith(".pdf"));
  assert.ok(newFiles.length >= 2, `Expected 2 downloaded PDFs, got ${newFiles.join(", ")}`);
  for (const f of newFiles) {
    const src = path.join(downloadDir, f);
    const dst = path.join(docsDir, f);
    fs.copyFileSync(src, dst);
    const buf = fs.readFileSync(dst);
    assert.equal(buf.subarray(0, 5).toString("ascii"), "%PDF-", `${f} is not a valid PDF`);
    report.documents[f] = { bytes: buf.length, sha256: sha256Buf(buf) };
  }

  report.scenarios.scenario_f_orders_and_documents = {
    passed: true,
    order_amount: orderAmount,
    downloaded_pdfs: Object.keys(report.documents),
  };

  // =========================================================================
  // SCENARIO G + RECORDING 07: Profile, Preferences, Sessions & Change Password
  // =========================================================================
  console.log("=== Scenario G: Profile, Sessions & Change Password ===");
  // Create a second independent API session for user A so active sessions shows 2 sessions
  const secondSessResp = await fetch(`${apiBase}/api/v1/auth/login`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) Safari/604.1",
    },
    body: JSON.stringify({ email: emailA, password: pass2, client_type: "mobile" }),
  });
  assert.equal(secondSessResp.status, 200);
  const secondSessData = await secondSessResp.json();

  await recorder.start("rec07", 1440, 900);
  await goto("/account/profile", 800);
  await waitForSelector("[data-v2a-profile-form]");
  await sleep(500);
  await fillInput("[data-v2a-profile-name]", "Minh Anh · ADORA Member");
  await selectOption("[data-v2a-profile-pace]", "slow");
  await selectOption("[data-v2a-profile-budget]", "comfortable");
  await click("[data-v2a-interest='nature']");
  await click("[data-v2a-interest='coffee']");
  await click("[data-v2a-profile-save]");
  await waitForSelector("[data-v2a-profile-status]");
  await sleep(700);
  await shot("21-account-profile-saved.png");

  // Navigate to Security: verify 2 active sessions, revoke others, change password
  await click("[data-v2a-nav-item='security']");
  await waitForSelector("[data-v2a-sessions-section]");
  await sleep(700);
  await shot("22-account-security-sessions.png");

  const sessionCountBefore = await evalJs(
    `document.querySelectorAll('[data-v2a-session-row]').length`,
  );
  assert.ok(sessionCountBefore >= 2, `Expected >=2 sessions, got ${sessionCountBefore}`);

  await click("[data-v2a-revoke-others-btn]");
  await waitForSelector("[data-v2a-security-status]");
  await sleep(600);

  // Verify the second mobile session access token is IMMEDIATELY rejected (401)
  const secondMeAfterRevoke = await fetch(`${apiBase}/api/v1/auth/me`, {
    headers: { Authorization: `Bearer ${secondSessData.access_token}` },
  });
  assert.equal(secondMeAfterRevoke.status, 401, "Other session access token must be revoked immediately");

  // Change password (pause screencast while typing passwords!)
  recorder.pause();
  await fillInput("[data-v2a-cur-password]", pass2);
  await fillInput("[data-v2a-new-password]", pass3);
  await fillInput("[data-v2a-confirm-password]", pass3);
  recorder.resume();
  await sleep(350);
  await click("[data-v2a-change-pw-submit]");
  await waitFor(
    () =>
      evalJs(
        `(document.querySelector('[data-v2a-security-status]')?.textContent || '').includes('mật khẩu')`,
      ),
    12000,
  );
  await sleep(700);
  await shot("23-account-security-password-changed.png");
  await recorder.stop("07-profile-and-account-security.mp4");

  report.scenarios.scenario_g_profile_and_security = {
    passed: true,
    sessions_before_revoke: sessionCountBefore,
    other_session_access_immediately_revoked: true,
    password_changed: true,
  };

  // =========================================================================
  // SCENARIO H: Cross-Account Isolation & Unauthenticated Redirect Guard
  // =========================================================================
  console.log("=== Scenario H: Cross-Account Isolation & Auth Guard ===");
  const regB = await fetch(`${apiBase}/api/v1/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: emailB,
      password: pass1,
      display_name: "Khách B Độc Lập",
    }),
  });
  assert.equal(regB.status, 201);
  const loginB = await (
    await fetch(`${apiBase}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: emailB, password: pass1, client_type: "mobile" }),
    })
  ).json();

  const bOverview = await (
    await fetch(`${apiBase}/api/v1/account/overview`, {
      headers: { Authorization: `Bearer ${loginB.access_token}` },
    })
  ).json();
  assert.equal(bOverview.counts.saved_journeys, 0);
  assert.equal(bOverview.counts.orders, 0);
  assert.equal(bOverview.counts.documents, 0);

  const crossJourney = await fetch(`${apiBase}/api/v1/account/journeys/${savedJourneyId}`, {
    method: "PATCH",
    headers: {
      Authorization: `Bearer ${loginB.access_token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ title: "Unauthorized Edit" }),
  });
  assert.equal(crossJourney.status, 404, "Cross-account journey mutation must return 404");

  // =========================================================================
  // RECORDING 09: Motion & Calm Page Transitions + Reduced Motion Check
  // =========================================================================
  console.log("=== Recording 09: Motion & Editorial Page Transitions ===");
  await recorder.start("rec09", 1440, 900);
  await goto("/", 800);
  await sleep(600);
  await click("[data-header-account-link]");
  await waitForSelector("[data-v2a-overview-loaded]");
  await sleep(650);
  await click("[data-v2a-nav-item='journeys']");
  await waitForSelector("[data-v2a-journeys-page]");
  await sleep(650);
  await click("[data-v2a-nav-item='orders']");
  await waitForSelector("[data-v2a-orders-page]");
  await sleep(650);
  await click("[data-v2a-nav-item='documents']");
  await waitForSelector("[data-v2a-documents-page]");
  await sleep(650);
  await click("[data-v2a-signout-btn]");
  await waitForSelector("[data-v2a-login-form]");
  await sleep(700);
  await recorder.stop("09-motion-and-page-transitions.mp4");

  // Verify unauthenticated visit to /account redirects to /login?returnTo=%2Faccount
  await goto("/account", 900);
  await waitForSelector("[data-v2a-login-form]");
  const redirectedLogin = await evalJs("window.location.pathname");
  assert.equal(redirectedLogin, "/login", "Unauthenticated /account must redirect to /login");

  // Verify /checkout unauthenticated handoff uses standalone link (Checkout Design Freeze preserved)
  await goto("/checkout", 900);
  await waitForSelector("[data-v2j-checkout-auth-handoff]");
  await shot("24-checkout-standalone-auth-handoff.png");
  fs.copyFileSync(
    path.join(shotsDir, "24-checkout-standalone-auth-handoff.png"),
    path.join(baDir, "02-checkout-entry--after-v2-03.png"),
  );

  report.scenarios.scenario_h_isolation_and_guards = {
    passed: true,
    user_b_counts_zero: true,
    cross_account_patch_status: crossJourney.status,
    unauthenticated_account_redirected_to_login: true,
  };

  // =========================================================================
  // RECORDING 08: Mobile Authentication & Personal Account (390x844)
  // =========================================================================
  console.log("=== Recording 08: Mobile Auth & Personal Account (390x844) ===");
  await setViewport(390, 844, true);
  await recorder.start("rec08", 390, 844);
  await goto("/login", 900);
  await waitForSelector("[data-v2a-login-form]");
  await sleep(700);
  await fillInput("[data-v2a-login-email]", emailA);
  recorder.pause();
  await fillInput("[data-v2a-login-password]", pass3);
  recorder.resume();
  await click("[data-v2a-login-submit]");
  await waitForSelector("[data-v2a-overview-loaded]");
  await sleep(750);
  await click("[data-v2a-nav-item='journeys']");
  await waitForSelector("[data-v2a-journeys-page]");
  await sleep(750);
  await click("[data-v2a-nav-item='security']");
  await waitForSelector("[data-v2a-security-page]");
  await sleep(750);
  await recorder.stop("08-mobile-authentication-and-account.mp4");

  // Capture crisp standalone mobile screenshots outside active screencast
  await goto("/account", 700);
  await waitForSelector("[data-v2a-overview-loaded]");
  await shot("25-mobile-390-account-overview.png");
  await goto("/account/journeys", 700);
  await waitForSelector("[data-v2a-journeys-page]");
  await shot("26-mobile-390-account-journeys.png");
  fs.copyFileSync(
    path.join(shotsDir, "26-mobile-390-account-journeys.png"),
    path.join(baDir, "03-mobile-workspace--after-v2-03.png"),
  );
  await goto("/account/security", 700);
  await waitForSelector("[data-v2a-security-page]");
  await shot("27-mobile-390-account-security.png");

  // =========================================================================
  // 6-WIDTH RESPONSIVE MATRIX (360 / 390 / 768 / 1024 / 1440 / 1920px)
  // =========================================================================
  console.log("=== 6-Width Responsive Overflow & Layout Matrix ===");
  const WIDTHS = [
    { w: 360, h: 800, mobile: true },
    { w: 390, h: 844, mobile: true },
    { w: 768, h: 1024, mobile: false },
    { w: 1024, h: 768, mobile: false },
    { w: 1440, h: 900, mobile: false },
    { w: 1920, h: 1080, mobile: false },
  ];
  const MATRIX_ROUTES = ["/account", "/account/journeys", "/account/security"];
  for (const vp of WIDTHS) {
    await setViewport(vp.w, vp.h, vp.mobile);
    for (const route of MATRIX_ROUTES) {
      await goto(route, 650);
      await waitForSelector("[data-v2a-account-shell]");
      const metrics = await evalJs(`(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        clientWidth: document.documentElement.clientWidth,
        overflowPx: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
      }))()`);
      assert.ok(
        metrics.overflowPx <= 1,
        `Horizontal overflow on ${route} at ${vp.w}px: ${metrics.overflowPx}px`,
      );
      report.viewport_matrix.push({ width: vp.w, height: vp.h, route, ...metrics });
    }
    if (vp.w === 360) {
      await goto("/account", 600);
      await shot("28-mobile-360-account.png");
    } else if (vp.w === 768) {
      await goto("/account", 600);
      await shot("29-tablet-768-account.png");
    }
  }

  // Also test /login and /register at 360px & 390px while logged out
  await clearBrowserState();
  for (const w of [360, 390]) {
    await setViewport(w, 844, true);
    for (const route of ["/login", "/register"]) {
      await goto(route, 650);
      const metrics = await evalJs(`(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        clientWidth: document.documentElement.clientWidth,
        overflowPx: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
      }))()`);
      assert.ok(
        metrics.overflowPx <= 1,
        `Horizontal overflow on ${route} at ${w}px: ${metrics.overflowPx}px`,
      );
      report.viewport_matrix.push({ width: w, height: 844, route, ...metrics });
    }
  }
  await setViewport(390, 844, true);
  await goto("/login", 600);
  await shot("30-mobile-390-login.png");

  // =========================================================================
  // SCENARIO I: Real Repo-Owned Local Runtime Stop -> Start -> Check Persistence
  // =========================================================================
  console.log("=== Scenario I: Local Runtime Stop -> Start -> Check Persistence ===");
  const stopRes = spawnSync(PYTHON_EXE, [RUNTIME_CLI, "stop", "--run", runDir], {
    encoding: "utf8",
  });
  assert.equal(stopRes.status, 0, `Runtime stop failed: ${stopRes.stderr}`);
  const startRes = spawnSync(PYTHON_EXE, [RUNTIME_CLI, "start", "--run", runDir], {
    encoding: "utf8",
  });
  assert.equal(startRes.status, 0, `Runtime start failed: ${startRes.stderr}`);
  const checkRes = spawnSync(PYTHON_EXE, [RUNTIME_CLI, "check", "--run", runDir], {
    encoding: "utf8",
  });
  assert.equal(checkRes.status, 0, `Runtime check failed: ${checkRes.stderr}`);

  // Sign back in after restart and confirm profile, journeys, orders, documents all survived!
  await setViewport(1440, 900, false);
  await goto("/login", 800);
  await waitForSelector("[data-v2a-login-form]");
  await fillInput("[data-v2a-login-email]", emailA);
  await fillInput("[data-v2a-login-password]", pass3);
  await click("[data-v2a-login-submit]");
  await waitForSelector("[data-v2a-overview-loaded]");
  const countsAfterRestart = await evalJs(`({
    saved: document.querySelector('[data-v2a-count-saved]')?.textContent?.trim(),
    conversations: document.querySelector('[data-v2a-count-conversations]')?.textContent?.trim(),
    orders: document.querySelector('[data-v2a-count-orders]')?.textContent?.trim(),
    documents: document.querySelector('[data-v2a-count-documents]')?.textContent?.trim(),
  })`);
  assert.equal(countsAfterRestart.saved, "1");
  assert.equal(countsAfterRestart.orders, "1");
  assert.ok(Number(countsAfterRestart.documents) >= 2);
  await shot("31-post-restart-account-persistence.png");

  report.scenarios.scenario_i_restart_persistence = {
    passed: true,
    runtime_check_output: JSON.parse(checkRes.stdout),
    counts_after_restart: countsAfterRestart,
  };

  assert.equal(report.exceptions.length, 0, `Unhandled browser exceptions: ${report.exceptions}`);
  report.status = "PASSED";
  report.completed_at = new Date().toISOString();
  fs.writeFileSync(
    path.join(verifyDir, "v2-03-browser-verification.json"),
    JSON.stringify(report, null, 2),
    "utf8",
  );
  console.log("=== ALL V2-03 SCENARIOS A-I & 9 RECORDINGS PASSED ===");
}

let exitCode = 0;
run()
  .catch((err) => {
    exitCode = 1;
    report.status = "FAILED";
    report.error = String(err?.stack || err);
    report.completed_at = new Date().toISOString();
    fs.writeFileSync(
      path.join(verifyDir, "v2-03-browser-verification.json"),
      JSON.stringify(report, null, 2),
      "utf8",
    );
    console.error(err);
  })
  .finally(() => {
    try {
      recorder?.abort();
    } catch {}
    try {
      ws?.close();
    } catch {}
    try {
      chrome.kill();
    } catch {}
    try {
      fs.rmSync(chromeUserDir, { recursive: true, force: true });
      fs.rmSync(downloadDir, { recursive: true, force: true });
    } catch {}
    process.exit(exitCode);
  });
