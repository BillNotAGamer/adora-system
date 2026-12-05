// ADORA V2.1-01 — Real Browser Acceptance & 30 FPS H.264 Recording Suite
// Covers:
// 1. Register -> 6-digit OTP verification -> Welcome -> Forgot/Reset password (desktop + mobile)
// 2. Simulated checkout (100,000 VND) -> Payment fulfillment with immutable Travel Dossier + Demo Receipt PDFs
// 3. Operations Studio /admin/email -> Overview, masked delivery history, template previews, retry/reconcile & RBAC
// STRICT PRIVACY: never logs or persists raw OTPs, reset tokens, API keys, or real personal emails.
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3145";
const sinkDir = process.env.ADORA_EMAIL_SINK_DIR || "";
const adminEmail = process.env.ADORA_ADMIN_EMAIL || "";
const adminPassword = process.env.ADORA_ADMIN_PASSWORD || "";
const supportEmail = process.env.ADORA_SUPPORT_EMAIL || "";
const supportPassword = process.env.ADORA_SUPPORT_PASSWORD || "";
const output =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2.1-01";

const FFMPEG_EXE = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const CHROME_EXE = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

const shotsDir = path.join(output, "screenshots");
const recDir = path.join(output, "recordings");
const verifyDir = path.join(output, "verification");
for (const d of [shotsDir, recDir, verifyDir]) fs.mkdirSync(d, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha256Buf = (buf) => crypto.createHash("sha256").update(buf).digest("hex");

function readSinkEnvelopes(recipientEmail, category) {
  if (!sinkDir || !fs.existsSync(sinkDir)) return [];
  const files = fs
    .readdirSync(sinkDir)
    .filter((f) => f.endsWith(".json"))
    .sort();
  const out = [];
  for (const fname of files) {
    try {
      const data = JSON.parse(fs.readFileSync(path.join(sinkDir, fname), "utf8"));
      if (
        String(data.recipient_email || "").toLowerCase() === recipientEmail.toLowerCase() &&
        (!category || data.category === category)
      ) {
        out.push(data);
      }
    } catch {}
  }
  return out;
}

async function waitForSinkEnvelope(recipientEmail, category, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const found = readSinkEnvelopes(recipientEmail, category);
    if (found.length > 0) return found[found.length - 1];
    await sleep(300);
  }
  throw new Error(`Timed out waiting for local_sink envelope (${category})`);
}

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
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v21-${tag}-`));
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
  assert.ok(sinkDir, "ADORA_EMAIL_SINK_DIR is required");
  assert.ok(adminEmail && adminPassword, "ADORA_ADMIN_EMAIL and ADORA_ADMIN_PASSWORD are required");

  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v21-chrome-"));
  const debugPort = 9346;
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

  let cdp = null;
  const consoleErrors = [];
  const pageErrors = [];
  const recordings = [];
  const screenshots = [];

  try {
    let wsUrl = null;
    for (let i = 0; i < 40; i++) {
      try {
        const res = await fetch(`http://127.0.0.1:${debugPort}/json/list`);
        const pages = await res.json();
        const page = pages.find((p) => p.type === "page" && p.webSocketDebuggerUrl);
        if (page) {
          wsUrl = page.webSocketDebuggerUrl;
          break;
        }
      } catch {}
      await sleep(250);
    }
    assert.ok(wsUrl, "Chrome CDP endpoint did not start");

    cdp = new CdpSession(wsUrl);
    await cdp.connect();
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("DOM.enable");
    await cdp.send("Network.enable");

    cdp.on("Runtime.exceptionThrown", (p) => {
      pageErrors.push(p.exceptionDetails?.text || "Runtime exception");
    });
    cdp.on("Runtime.consoleAPICalled", (p) => {
      if (p.type === "error") {
        consoleErrors.push(
          (p.args || []).map((a) => a.value || a.description || "").join(" ").slice(0, 200),
        );
      }
    });

    const evalJs = async (expression) => {
      const r = await cdp.send("Runtime.evaluate", {
        expression,
        awaitPromise: true,
        returnByValue: true,
      });
      if (r.exceptionDetails) {
        throw new Error(`JS error: ${r.exceptionDetails.text}`);
      }
      return r.result?.value;
    };

    const setViewport = async (w, h, mobile = false) => {
      await cdp.send("Emulation.setDeviceMetricsOverride", {
        width: w,
        height: h,
        deviceScaleFactor: 1,
        mobile,
      });
    };

    const goto = async (urlPath) => {
      const full = urlPath.startsWith("http") ? urlPath : `${base}${urlPath}`;
      await cdp.send("Page.navigate", { url: full });
      await sleep(900);
      for (let i = 0; i < 20; i++) {
        const ready = await evalJs("document.readyState");
        if (ready === "complete") break;
        await sleep(200);
      }
      await sleep(400);
    };

    const shot = async (name) => {
      const res = await cdp.send("Page.captureScreenshot", { format: "png" });
      const buf = Buffer.from(res.data, "base64");
      const filePath = path.join(shotsDir, name);
      fs.writeFileSync(filePath, buf);
      screenshots.push({ file: `screenshots/${name}`, bytes: buf.length, sha256: sha256Buf(buf) });
    };

    const waitForSelector = async (selector, timeoutMs = 15000) => {
      const deadline = Date.now() + timeoutMs;
      while (Date.now() < deadline) {
        const ok = await evalJs(`Boolean(document.querySelector(${JSON.stringify(selector)}))`);
        if (ok) return;
        await sleep(200);
      }
      throw new Error(`Timed out waiting for selector: ${selector}`);
    };

    const setInputValue = async (selector, value) => {
      await waitForSelector(selector);
      await evalJs(`(() => {
        const el = document.querySelector(${JSON.stringify(selector)});
        if (!el) throw new Error('missing ' + ${JSON.stringify(selector)});
        const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
        const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
        setter.call(el, ${JSON.stringify(value)});
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      })()`);
    };

    const clickSelector = async (selector) => {
      await waitForSelector(selector);
      await evalJs(`(() => {
        const el = document.querySelector(${JSON.stringify(selector)});
        if (!el) throw new Error('missing ' + ${JSON.stringify(selector)});
        el.click();
      })()`);
    };

    const recorder = new RealTimeRecorder(cdp);
    await setViewport(1440, 900, false);

    // =========================================================================
    // FLOW 1: Register -> 6-digit OTP Verification -> Welcome -> Password Reset
    // =========================================================================
    const suffix = crypto.randomBytes(4).toString("hex");
    const customerEmail = `v21.browser.${suffix}@example.com`;
    const pw1 = "AdoraV21!Browser#2026";
    const pw2 = "AdoraV21!ResetOk#2027";

    await recorder.start("flow1-otp-recovery", 1440, 900);
    await goto("/register");
    await waitForSelector("[data-v2a-register-form]");
    await setInputValue("[data-v2a-register-name]", "Nguyễn Minh Thư");
    await setInputValue("[data-v2a-register-email]", customerEmail);
    await setInputValue("[data-v2a-register-password]", pw1);
    await sleep(400);
    await clickSelector("[data-v2a-register-submit]");
    await waitForSelector("[data-v2a-register-success]");
    await sleep(500);
    await shot("01-register-success-otp-cta.png");

    // Navigate via CTA to /verify-email?email=...
    await clickSelector("[data-v2a-continue-verify-otp]");
    await waitForSelector("[data-v2a-otp-group]");
    await sleep(500);
    await shot("02-verify-email-6digit-otp-desktop.png");

    // Wait for background email_worker to deliver OTP envelope to local sink
    const otpEnvelope = await waitForSinkEnvelope(customerEmail, "account_verification_otp", 15000);
    const otpMatch = String(otpEnvelope.text_content || "").match(/Mã xác minh 6 chữ số \(OTP\) của bạn là:\s*(\d{6})/);
    assert.ok(otpMatch, "6-digit OTP not found in local sink envelope");
    const otpDigits = otpMatch[1];

    // Enter each of the 6 OTP digits cleanly into the segmented inputs
    for (let i = 0; i < 6; i++) {
      await setInputValue(`[data-v2a-otp-digit="${i}"]`, otpDigits[i]);
      await sleep(120);
    }
    await sleep(250);
    await clickSelector("[data-v2a-otp-submit]");
    await waitForSelector("[data-v2a-verify-success]");
    await sleep(600);
    await shot("03-verify-email-otp-success.png");

    // Confirm welcome_verified email arrived in local sink via worker
    const welcomeEnv = await waitForSinkEnvelope(customerEmail, "welcome_verified", 15000);
    assert.ok(String(welcomeEnv.subject || "").includes("Chào mừng"), "Welcome email subject mismatch");

    // Forgot Password -> Reset Password (confirm token stripped from URL bar!)
    await goto("/forgot-password");
    await waitForSelector("input[type='email']");
    await setInputValue("input[type='email']", customerEmail);
    await clickSelector("button[type='submit']");
    await sleep(800);

    const resetEnv = await waitForSinkEnvelope(customerEmail, "password_reset", 15000);
    const tokMatch = String(resetEnv.text_content || "").match(/[?&]token=([A-Za-z0-9_-]{20,})/);
    assert.ok(tokMatch, "Reset token not found in local sink envelope");
    const resetToken = tokMatch[1];

    await goto(`/reset-password?token=${resetToken}`);
    await waitForSelector("input[type='password']");
    await sleep(500);
    const currentUrlAfterLoad = await evalJs("window.location.href");
    assert.ok(!currentUrlAfterLoad.includes("token="), "Reset token must be stripped from URL bar");
    await shot("04-reset-password-token-stripped.png");

    // Fill new password + confirm password inputs on /reset-password
    await evalJs(`(() => {
      const inputs = Array.from(document.querySelectorAll('input[type="password"]'));
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
      for (const el of inputs) {
        setter.call(el, ${JSON.stringify(pw2)});
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      }
    })()`);
    await sleep(300);
    await clickSelector("button[type='submit']");
    await sleep(900);
    await shot("05-reset-password-completed.png");

    const pwChangedEnv = await waitForSinkEnvelope(customerEmail, "password_changed", 15000);
    assert.ok(Boolean(pwChangedEnv), "Password changed alert missing");

    recordings.push(
      await recorder.stop(
        "01-register-otp-verification-and-recovery.mp4",
        "Customer registration, 6-digit OTP verification, Welcome email, and scanner-safe Forgot/Reset Password flow",
      ),
    );

    // Mobile responsive snapshot of 6-digit OTP input (390x844)
    await setViewport(390, 844, true);
    await goto("/verify-email");
    await waitForSelector("[data-v2a-otp-group]");
    await sleep(400);
    const mobileOverflow = await evalJs(
      "document.documentElement.scrollWidth > document.documentElement.clientWidth",
    );
    assert.equal(mobileOverflow, false, "Mobile /verify-email has horizontal overflow");
    await shot("06-verify-email-mobile-390x844.png");
    await setViewport(1440, 900, false);

    // =========================================================================
    // FLOW 2: Customer Login -> Simulated Checkout (100,000 VND) -> Fulfillment PDFs
    // =========================================================================
    await recorder.start("flow2-checkout-fulfillment", 1440, 900);
    await goto("/login");
    await waitForSelector("input[type='email']");
    await setInputValue("input[type='email']", customerEmail);
    await setInputValue("input[type='password']", pw2);
    await clickSelector("button[type='submit']");
    await sleep(1200);

    // Trigger genuine BFF checkout flow using authenticated browser session cookies
    const commerceProof = await evalJs(`(async () => {
      const meRes = await fetch('/api/customer', { credentials: 'same-origin' });
      const meData = await meRes.json();
      const uid = meData?.user?.id;
      if (!uid) throw new Error('Customer session missing after login');
      const hdrs = { 'Content-Type': 'application/json', 'x-adora-expected-customer': uid };

      const catRes = await fetch('/api/customer?resource=commerce&action=catalog', { headers: hdrs });
      const cat = await catRes.json();

      // Compose a signed smart-travel reference journey so immutable Travel Dossier PDF is generated
      const prevRes = await fetch('/api/smart-travel?action=compose', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          destination_id: 'osm:way/340128580',
          origin: 'SGN',
          start_date: '2026-12-10',
          days: 2,
          intents: ['culture'],
          budget: 'balanced',
          pace: 'balanced',
          travelers: 2,
          transport_id: null,
          mobility: 'car',
          excluded_ids: [],
          day_start_minute: 540,
          day_end_minute: 1080,
        })
      });
      const preview = await prevRes.json();
      if (!prevRes.ok) throw new Error('Smart travel compose failed: ' + JSON.stringify(preview));

      const jRes = await fetch('/api/customer?resource=journeys', {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({
          title: 'Hành trình văn hoá Hà Nội (V2.1)',
          request: preview.request,
          proposal: {
            stops: (preview.days || []).flatMap((d) =>
              (d.visits || []).map((v) => ({ reference_id: v.place.id, day: d.day }))
            )
          },
          mode: preview.mode,
          manifest_sha256: preview.manifest_sha256,
          receipt: preview.generation_receipt,
          composition: preview.composition.request,
          confirm_attach: true,
          revision: 0,
        })
      });
      const journey = await jRes.json();
      if (!jRes.ok) throw new Error('Journey save failed: ' + JSON.stringify(journey));

      const qRes = await fetch('/api/customer?resource=commerce&action=quotes', {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({ journey_id: journey.id, sku: 'ADORA-PLANNING-DEMO' })
      });
      const quote = await qRes.json();
      if (!qRes.ok) throw new Error('Quote failed: ' + JSON.stringify(quote));

      const oRes = await fetch('/api/customer?resource=commerce&action=orders', {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({
          quote: quote.quote,
          idempotency_key: 'v21-ord-' + Date.now(),
          confirm_demo_order: true,
        })
      });
      const order = await oRes.json();
      if (!oRes.ok) throw new Error('Order failed: ' + JSON.stringify(order));

      const sRes = await fetch('/api/customer?resource=commerce&action=simulations&id=' + order.id, {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({
          outcome: 'success',
          idempotency_key: 'v21-sim-' + Date.now(),
          confirm_simulation: true,
        })
      });
      const sim = await sRes.json();
      if (!sRes.ok) throw new Error('Sim init failed: ' + JSON.stringify(sim));

      const cRes = await fetch('/api/customer?resource=commerce&action=complete-simulation&id=' + sim.id, {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({ event_token: sim.event_token })
      });
      const done = await cRes.json();
      if (!cRes.ok) throw new Error('Sim complete failed: ' + JSON.stringify(done));
      return { sku: cat.sku, amount_vnd: cat.amount_vnd, order_id: order.id, sim_status: done.status };
    })()`);
    assert.equal(commerceProof.sku, "ADORA-PLANNING-DEMO");
    assert.equal(commerceProof.amount_vnd, 100000);
    assert.equal(commerceProof.sim_status, "succeeded_demo");

    // Navigate to /account to show the paid order & verified status visually
    await goto("/account");
    await sleep(1200);
    await shot("07-account-verified-and-order-history.png");

    // Verify both order_confirmation and payment_fulfillment (with 2 immutable PDFs) delivered by worker!
    const orderConfEnv = await waitForSinkEnvelope(customerEmail, "order_confirmation", 15000);
    const fulfillEnv = await waitForSinkEnvelope(customerEmail, "payment_fulfillment", 15000);
    assert.ok(Boolean(orderConfEnv), "order_confirmation envelope missing");
    assert.equal((fulfillEnv.attachments || []).length, 2, "Expected 2 immutable PDF attachments");

    recordings.push(
      await recorder.stop(
        "02-simulated-checkout-and-document-fulfillment.mp4",
        "Verified customer login, 100,000 VND ADORA-PLANNING-DEMO simulated checkout, and payment fulfillment with Travel Dossier + demo receipt PDFs",
      ),
    );

    // =========================================================================
    // FLOW 3: Admin Operations Studio /admin/email (Overview, Templates, Retry, RBAC)
    // =========================================================================
    await recorder.start("flow3-admin-email-ops", 1440, 900);
    await goto("/admin/login");
    await waitForSelector("input[type='email']");
    await setInputValue("input[type='email']", adminEmail);
    await setInputValue("input[type='password']", adminPassword);
    await clickSelector("button[type='submit']");
    await sleep(1200);

    await goto("/admin/email");
    await waitForSelector("[data-testid='admin-email-ops']");
    await sleep(900);

    // Ensure full customer email is NEVER exposed in Admin Email Operations DOM
    const adminBodyText = await evalJs("document.body.innerText");
    assert.ok(!adminBodyText.includes(customerEmail), "Full customer email leaked into /admin/email DOM!");
    assert.ok(!adminBodyText.includes(otpDigits), "Raw OTP leaked into /admin/email DOM!");
    await shot("08-admin-email-operations-overview.png");

    // Preview Branded OTP HTML template in sandboxed iframe
    await clickSelector("[data-testid='preview-template-account_verification_otp']");
    await waitForSelector("[data-testid='template-preview-iframe']");
    await sleep(700);
    await shot("09-template-preview-otp-branded.png");
    await evalJs(`(() => {
      const btn = Array.from(document.querySelectorAll('.ops-modal button')).find(b => b.textContent.trim() === 'Đóng');
      if (btn) btn.click();
    })()`);
    await sleep(300);

    // Preview Branded Payment Fulfillment HTML template
    await clickSelector("[data-testid='preview-template-payment_fulfillment']");
    await waitForSelector("[data-testid='template-preview-iframe']");
    await sleep(700);
    await shot("10-template-preview-fulfillment-branded.png");
    await evalJs(`(() => {
      const btn = Array.from(document.querySelectorAll('.ops-modal button')).find(b => b.textContent.trim() === 'Đóng');
      if (btn) btn.click();
    })()`);
    await sleep(300);

    // Trigger authorized manual Retry on seeded failed message if present
    const hasRetryBtn = await evalJs("Boolean(document.querySelector('[data-testid^=\"email-retry-btn-\"]'))");
    let retryVerifiedInUi = false;
    if (hasRetryBtn) {
      await clickSelector('[data-testid^="email-retry-btn-"]');
      await waitForSelector("[data-testid='admin-email-action-form']");
      await setInputValue(
        "[data-testid='email-action-reason']",
        "Đã kiểm tra log Brevo và cho phép thử gửi lại",
      );
      await sleep(350);
      await shot("11-admin-email-retry-modal.png");
      await clickSelector("[data-testid='email-action-submit']");
      await waitForSelector("[data-testid='admin-email-flash']");
      await sleep(700);
      await shot("12-admin-email-retry-confirmed.png");
      retryVerifiedInUi = true;
    }

    recordings.push(
      await recorder.stop(
        "03-admin-email-operations-templates-and-retry.mp4",
        "Operations Studio /admin/email overview, masked delivery history, branded HTML template previews, and audited retry workflow",
      ),
    );

    // Verify customer_support read-only RBAC on /admin/email (ZERO retry/reconcile buttons)
    let supportReadOnlyVerified = false;
    if (supportEmail && supportPassword) {
      await evalJs("fetch('/api/admin/auth?action=logout', { method: 'POST', credentials: 'same-origin' })");
      await sleep(400);
      await goto("/admin/login");
      await waitForSelector("input[type='email']");
      await setInputValue("input[type='email']", supportEmail);
      await setInputValue("input[type='password']", supportPassword);
      await clickSelector("button[type='submit']");
      await sleep(1200);
      await goto("/admin/email");
      await waitForSelector("[data-testid='admin-email-ops']");
      await sleep(700);
      const supportCanSeeRetry = await evalJs(
        "Boolean(document.querySelector('[data-testid^=\"email-retry-btn-\"], [data-testid^=\"email-reconcile-btn-\"]'))",
      );
      assert.equal(supportCanSeeRetry, false, "customer_support must NOT see retry/reconcile controls");
      await shot("13-admin-email-customer-support-readonly.png");
      supportReadOnlyVerified = true;
    }

    const summary = {
      ok: true,
      timestamp_utc: new Date().toISOString(),
      web_url: base,
      commerce_bootstrap_proof: {
        sku: commerceProof.sku,
        amount_vnd: commerceProof.amount_vnd,
        sim_status: commerceProof.sim_status,
        fulfillment_attachment_count: (fulfillEnv.attachments || []).length,
        fulfillment_attachments: (fulfillEnv.attachments || []).map((a) => ({
          filename: a.filename,
          byte_size: a.byte_size,
          sha256: a.sha256,
        })),
      },
      otp_flow_verified: true,
      welcome_email_verified: true,
      password_reset_token_stripped_verified: true,
      password_changed_alert_verified: true,
      mobile_otp_no_horizontal_overflow: true,
      admin_email_privacy_verified: true,
      admin_email_retry_ui_verified: retryVerifiedInUi,
      admin_email_support_readonly_verified: supportReadOnlyVerified,
      console_errors: consoleErrors,
      page_errors: pageErrors,
      recordings,
      screenshots,
    };
    fs.writeFileSync(
      path.join(verifyDir, "browser-acceptance.json"),
      JSON.stringify(summary, null, 2) + "\n",
      "utf8",
    );
    console.log(JSON.stringify({ ok: true, recordings: recordings.length, screenshots: screenshots.length }));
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
  console.error(err);
  process.exit(1);
});
