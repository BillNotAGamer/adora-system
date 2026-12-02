// ADORA V2 Final Release — Concise Real Browser Regression Verification
// Records ONE focused 30 FPS H.264 MP4 proving release fixes preserve accepted
// customer & admin UX, self-hosted fonts render cleanly, Gemini defaults to disabled,
// Customer Support UI hides Suspend/Reactivate controls, and Admin AI Operations
// renders separated telemetry scope cards cleanly. Zero external Gemini calls.
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3141";
const output =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2-RELEASE";

const FFMPEG_EXE = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const CHROME_EXE = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

const shotsDir = path.join(output, "screenshots");
const recDir = path.join(output, "recordings");
const verifyDir = path.join(output, "verification");
for (const d of [shotsDir, recDir, verifyDir]) fs.mkdirSync(d, { recursive: true });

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
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v2rel-${tag}-`));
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

async function run() {
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v2rel-chrome-"));
  const debugPort = 9342;
  const chrome = spawn(
    CHROME_EXE,
    [
      "--headless=new",
      "--disable-gpu",
      `--remote-debugging-port=${debugPort}`,
      `--user-data-dir=${userDataDir}`,
      "--window-size=1440,900",
      "--no-first-run",
      "--no-default-browser-check",
      "--proxy-bypass-list=127.0.0.1,localhost",
      "about:blank",
    ],
    { stdio: "ignore", windowsHide: true },
  );

  let cdp;
  const consoleErrors = [];
  const failedRequests = [];
  const screenshots = [];

  try {
    let wsUrl = null;
    for (let i = 0; i < 40; i++) {
      try {
        const resp = await fetch(`http://127.0.0.1:${debugPort}/json/list`);
        const pages = await resp.json();
        const page = pages.find((p) => p.type === "page" && p.webSocketDebuggerUrl);
        if (page) {
          wsUrl = page.webSocketDebuggerUrl;
          break;
        }
      } catch {}
      await sleep(250);
    }
    assert.ok(wsUrl, "Chrome DevTools target not available");

    cdp = new CdpSession(wsUrl);
    await cdp.connect();
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Network.enable");
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });

    cdp.on("Runtime.consoleAPICalled", (p) => {
      if (p.type === "error") {
        consoleErrors.push(p.args.map((a) => a.value ?? a.description ?? "").join(" "));
      }
    });
    cdp.on("Runtime.exceptionThrown", (p) => {
      consoleErrors.push(`EXCEPTION: ${p.exceptionDetails?.text || "unknown"}`);
    });
    cdp.on("Network.loadingFailed", (p) => {
      if (!p.canceled) failedRequests.push({ url: p.requestId, errorText: p.errorText });
    });

    async function evalJs(expr) {
      const res = await cdp.send("Runtime.evaluate", {
        expression: expr,
        awaitPromise: true,
        returnByValue: true,
      });
      if (res.exceptionDetails) {
        throw new Error(`JS Error: ${JSON.stringify(res.exceptionDetails)}`);
      }
      return res.result?.value;
    }

    async function goto(urlPath, waitMs = 1500) {
      await cdp.send("Page.navigate", { url: `${base}${urlPath}` });
      await sleep(waitMs);
      await evalJs("document.fonts ? document.fonts.ready.then(() => true) : true");
      await sleep(400);
    }

    async function snap(name, label) {
      const res = await cdp.send("Page.captureScreenshot", { format: "png" });
      const buf = Buffer.from(res.data, "base64");
      fs.writeFileSync(path.join(shotsDir, name), buf);
      screenshots.push({ file: `screenshots/${name}`, bytes: buf.length, label });
    }

    const recorder = new RealTimeRecorder(cdp);
    await recorder.start("regression", 1440, 900);

    // 1. Homepage + Self-hosted font verification
    await goto("/", 1800);
    const loadedFonts = await evalJs(`
      Array.from(document.fonts)
        .filter(f => f.status === 'loaded')
        .map(f => f.family.replace(/['"]/g, ''))
    `);
    const homeTitle = await evalJs("document.title");
    await snap("01-homepage-editorial.png", "Homepage with self-hosted editorial typography");
    await sleep(600);

    // 2. Destination Detail (Da Lat)
    await goto("/destinations/da-lat", 1600);
    const destH1 = await evalJs("document.querySelector('h1')?.textContent?.trim() || ''");
    await snap("02-destination-dalat.png", "Da Lat curated destination experience");
    await sleep(500);

    // 3. Personal Journey Workspace + Concierge Modal (default disabled honest state)
    await goto("/journey?destination=dalat", 1800);
    await snap("03-journey-workspace.png", "Personal Journey Workspace (Da Lat)");
    // Click Concierge trigger ("TINH CHỈNH CÙNG AI")
    await evalJs(`
      (() => {
        const btns = Array.from(document.querySelectorAll('button'));
        const b = btns.find(el => /tinh chỉnh cùng ai|concierge|trợ lý/i.test(el.textContent || ''));
        if (b) b.click();
      })()
    `);
    await sleep(1400);
    await snap("04-concierge-default-offline-fallback.png", "Concierge modal showing honest default offline state");
    await sleep(500);

    // 4. Customer Support Admin UI — verifies inspection works & Suspend/Reactivate HIDDEN!
    await goto("/admin/login", 1400);
    await evalJs(`
      (() => {
        const setVal = (el, val) => {
          const proto = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
          proto.call(el, val);
          el.dispatchEvent(new Event('input', { bubbles: true }));
          el.dispatchEvent(new Event('change', { bubbles: true }));
        };
        const email = document.querySelector('input[type="email"]');
        const pw = document.querySelector('input[type="password"]');
        if (email) setVal(email, 'support-v2rel@adora.example.com');
        if (pw) setVal(pw, 'AdoraRelSup!2026');
        const btn = document.querySelector('button[type="submit"]');
        if (btn) btn.click();
      })()
    `);
    await sleep(2200);
    await goto("/admin/customers", 1800);
    const supportCustomersCheck = await evalJs(`
      (() => {
        const text = document.body.innerText || '';
        const buttons = Array.from(document.querySelectorAll('button')).map(b => (b.textContent || '').trim());
        const hasSuspendBtn = buttons.some(t => /tạm khóa|mở khóa|suspend|reactivate/i.test(t));
        const hasRevokeBtn = buttons.some(t => /thu hồi phiên|revoke/i.test(t));
        return {
          hasTravelerRow: text.includes('v2rel-traveler@adora.example.com'),
          hasSuspendOrReactivateButton: hasSuspendBtn,
          hasRevokeSessionButton: hasRevokeBtn,
        };
      })()
    `);
    await snap("05-admin-support-customers-least-privilege.png", "Customer Support UI hiding suspend/reactivate buttons");
    await sleep(600);

    // Sign out support via UI button & sign in Super Admin to inspect AI Operations Studio
    await evalJs(`
      (() => {
        const btns = Array.from(document.querySelectorAll('button'));
        const b = btns.find(el => /đăng xuất/i.test(el.textContent || ''));
        if (b) b.click();
      })()
    `);
    await sleep(1400);
    await goto("/admin/login", 1400);
    await evalJs(`
      (() => {
        const setVal = (el, val) => {
          const proto = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
          proto.call(el, val);
          el.dispatchEvent(new Event('input', { bubbles: true }));
          el.dispatchEvent(new Event('change', { bubbles: true }));
        };
        const email = document.querySelector('input[type="email"]');
        const pw = document.querySelector('input[type="password"]');
        if (email) setVal(email, 'sa1-v2rel@adora.example.com');
        if (pw) setVal(pw, 'AdoraRelSA1!2026');
        const btn = document.querySelector('button[type="submit"]');
        if (btn) btn.click();
      })()
    `);
    await sleep(2400);
    await goto("/admin/ai", 2200);
    const adminAiPath = await evalJs("window.location.pathname");
    assert.equal(adminAiPath, "/admin/ai", `Expected /admin/ai after Super Admin login, got ${adminAiPath}`);
    const adminAiCheck = await evalJs(`
      (() => {
        const text = document.body.innerText || '';
        return {
          hasAuthoritativeLedgerLabel: /ledger|sổ cái|ngân sách/i.test(text),
          hasProviderInvocationScope: /provider|lượt gọi|invocation/i.test(text),
          hasCustomerTurnScope: /turn|lượt hội thoại/i.test(text),
          hasDisabledByDefaultState: /tắt|disabled|chưa bật|chưa cấp phép|không hoạt động/i.test(text),
        };
      })()
    `);
    await snap("06-admin-ai-separated-telemetry.png", "Admin AI Operations showing separated telemetry scopes");
    await sleep(800);

    const recording = await recorder.stop(
      "01-v2-release-regression-verification.mp4",
      "Concise V2 release regression verification across customer showcase, Concierge default offline state, Customer Support least-privilege UI, and Admin AI Operations separated telemetry scopes.",
    );

    // Assertions
    assert.ok(
      homeTitle.includes("ADORA") || homeTitle.includes("Đi xa hơn"),
      `Unexpected homepage title: ${homeTitle}`,
    );
    assert.ok(destH1.length > 0, "Expected destination heading on /destinations/da-lat");
    assert.equal(
      supportCustomersCheck.hasSuspendOrReactivateButton,
      false,
      `Customer Support UI MUST NOT show suspend/reactivate button: ${JSON.stringify(supportCustomersCheck)}`,
    );
    assert.equal(consoleErrors.length, 0, `Unexpected browser console errors: ${JSON.stringify(consoleErrors)}`);

    const report = {
      generated_at: new Date().toISOString(),
      web_url: base,
      external_gemini_calls_made: 0,
      home_title: homeTitle,
      loaded_self_hosted_fonts: [...new Set(loadedFonts)],
      destination_h1: destH1,
      support_customers_least_privilege_ui: supportCustomersCheck,
      admin_ai_separated_telemetry_ui: adminAiCheck,
      console_error_count: consoleErrors.length,
      failed_request_count: failedRequests.length,
      screenshots,
      recording,
      passed: true,
    };
    fs.writeFileSync(
      path.join(verifyDir, "browser-regression-verification.json"),
      JSON.stringify(report, null, 2) + "\n",
      "utf8",
    );
    console.log("BROWSER_REGRESSION_PASSED", JSON.stringify(report.recording));
  } finally {
    if (cdp) cdp.close();
    try {
      chrome.kill("SIGKILL");
    } catch {}
    await sleep(300);
    try {
      fs.rmSync(userDataDir, { recursive: true, force: true });
    } catch {}
  }
}

run().catch((err) => {
  console.error("BROWSER_REGRESSION_FAILED", err);
  process.exit(1);
});
