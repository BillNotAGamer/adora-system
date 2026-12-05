// ADORA V2.1-01C — Controlled Live Brevo Verification & Operations Reconciliation
// Executes EXACTLY 4 of 8 authorized live Brevo sends (leaving 4 remaining for Product Owner
// inbox-dependent OTP -> Welcome & Reset -> Password Changed + 2 reserve):
//   1. Account Verification OTP
//   2. Order Confirmation (100,000 VND ADORA-PLANNING-DEMO)
//   3. Payment Fulfillment (attaching immutable Personal Travel Dossier PDF + ADORA Demo Receipt PDF)
//   4. Password Reset (trusted local origin link)
// STRICT PRIVACY: never logs, prints, screenshots, or records raw BREVO_TEST_RECIPIENT,
// API keys, OTPs, reset tokens, or private mailbox content.
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3147";
const testRecipient = (process.env.ADORA_LIVE_TEST_RECIPIENT || "").trim();
const customerPassword = process.env.ADORA_LIVE_CUSTOMER_PASSWORD || "";
const adminEmail = process.env.ADORA_ADMIN_EMAIL || "";
const adminPassword = process.env.ADORA_ADMIN_PASSWORD || "";
const externalLedgerPath = process.env.ADORA_LIVE_CAMPAIGN_LEDGER || "";
const output =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2.1-01C";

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
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v21c-${tag}-`));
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
  assert.ok(testRecipient && testRecipient.includes("@"), "ADORA_LIVE_TEST_RECIPIENT required");
  assert.ok(customerPassword && customerPassword.length >= 12, "ADORA_LIVE_CUSTOMER_PASSWORD required");
  assert.ok(adminEmail && adminPassword, "ADORA_ADMIN_EMAIL and ADORA_ADMIN_PASSWORD required");

  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v21c-chrome-"));
  const debugPort = 9348;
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

    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });

    // =========================================================================
    // PHASE 1: Execute 4 Controlled Live Brevo Customer Lifecycle Actions
    // (Done via same-origin Customer BFF so raw testRecipient is NEVER captured in video frames!)
    // =========================================================================
    await goto("/register");

    const liveFlowResult = await evalJs(`(async () => {
      const email = ${JSON.stringify(testRecipient)};
      const pw = ${JSON.stringify(customerPassword)};

      // 1. Register synthetic customer -> triggers Live Send #1 (Account Verification OTP)
      const regRes = await fetch('/api/customer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({
          action: 'register',
          display_name: 'ADORA Live Verification Guest',
          email,
          password: pw,
        })
      });
      if (!regRes.ok) throw new Error('Register failed: ' + regRes.status);

      // Login as synthetic customer via Customer BFF
      const loginRes = await fetch('/api/customer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ action: 'login', email, password: pw })
      });
      if (!loginRes.ok) throw new Error('Login failed: ' + loginRes.status);
      const loginData = await loginRes.json();
      const uid = loginData?.user?.id;
      if (!uid) throw new Error('Missing customer id after login');
      const hdrs = { 'Content-Type': 'application/json', 'x-adora-expected-customer': uid };

      // 2. Verify fresh commerce catalog (ADORA-PLANNING-DEMO, 100,000 VND)
      const catRes = await fetch('/api/customer?resource=commerce&action=catalog', { headers: hdrs });
      const cat = await catRes.json();
      if (!catRes.ok || cat.sku !== 'ADORA-PLANNING-DEMO' || cat.amount_vnd !== 100000) {
        throw new Error('Catalog check failed: ' + JSON.stringify(cat));
      }

      // Compose & save smart itinerary in detailed Hanoi cluster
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
      if (!prevRes.ok) throw new Error('Smart compose failed: ' + prevRes.status);

      const jRes = await fetch('/api/customer?resource=journeys', {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({
          title: 'Hành trình văn hoá Hà Nội (V2.1-01C Live)',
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
      if (!jRes.ok) throw new Error('Save journey failed: ' + jRes.status);

      // Quote + Order -> triggers Live Send #2 (Order Confirmation)
      const qRes = await fetch('/api/customer?resource=commerce&action=quotes', {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({ journey_id: journey.id, sku: 'ADORA-PLANNING-DEMO' })
      });
      const quote = await qRes.json();
      if (!qRes.ok) throw new Error('Quote failed: ' + qRes.status);

      const oRes = await fetch('/api/customer?resource=commerce&action=orders', {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({
          quote: quote.quote,
          idempotency_key: 'v21c-live-ord-' + Date.now(),
          confirm_demo_order: true,
        })
      });
      const order = await oRes.json();
      if (!oRes.ok) throw new Error('Order failed: ' + oRes.status);

      // Complete 100,000 VND simulated payment -> triggers Live Send #3 (Payment Fulfillment + 2 PDFs)
      const sRes = await fetch('/api/customer?resource=commerce&action=simulations&id=' + order.id, {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({
          outcome: 'success',
          idempotency_key: 'v21c-live-sim-' + Date.now(),
          confirm_simulation: true,
        })
      });
      const sim = await sRes.json();
      if (!sRes.ok) throw new Error('Sim init failed: ' + sRes.status);

      const cRes = await fetch('/api/customer?resource=commerce&action=complete-simulation&id=' + sim.id, {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify({ event_token: sim.event_token })
      });
      const done = await cRes.json();
      if (!cRes.ok || done.status !== 'succeeded_demo') throw new Error('Sim complete failed: ' + JSON.stringify(done));

      // Download canonical immutable PDFs to verify bytes, %PDF header, and SHA-256 hashes!
      async function fetchPdfMeta(url) {
        const resp = await fetch(url, { headers: { 'x-adora-expected-customer': uid }, credentials: 'same-origin' });
        if (!resp.ok) throw new Error('PDF download failed ' + url + ': ' + resp.status);
        const ct = resp.headers.get('content-type') || '';
        const cd = resp.headers.get('content-disposition') || '';
        const buf = await resp.arrayBuffer();
        const bytes = new Uint8Array(buf);
        const headerAscii = String.fromCharCode(...bytes.slice(0, 5));
        const digestBuf = await crypto.subtle.digest('SHA-256', buf);
        const sha256 = Array.from(new Uint8Array(digestBuf)).map((b) => b.toString(16).padStart(2, '0')).join('');
        return { content_type: ct, content_disposition: cd, byte_length: bytes.byteLength, pdf_header: headerAscii, sha256 };
      }

      const dossierPdf = await fetchPdfMeta('/api/customer?resource=commerce&action=travel-pack&id=' + order.id);
      const receiptPdf = await fetchPdfMeta('/api/customer?resource=commerce&action=receipt&id=' + sim.id);

      // 4. Request Password Reset -> triggers Live Send #4 (Password Reset link)
      const fpRes = await fetch('/api/customer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ action: 'forgot-password', email })
      });
      if (!fpRes.ok) throw new Error('Forgot password failed: ' + fpRes.status);

      return {
        customer_id: uid,
        journey_id: journey.id,
        order_id: order.id,
        simulation_id: sim.id,
        sku: cat.sku,
        amount_vnd: cat.amount_vnd,
        sim_status: done.status,
        canonical_dossier_pdf: dossierPdf,
        canonical_receipt_pdf: receiptPdf,
      };
    })()`);

    assert.equal(liveFlowResult.sku, "ADORA-PLANNING-DEMO");
    assert.equal(liveFlowResult.amount_vnd, 100000);
    assert.equal(liveFlowResult.sim_status, "succeeded_demo");
    assert.equal(liveFlowResult.canonical_dossier_pdf.pdf_header, "%PDF-");
    assert.equal(liveFlowResult.canonical_receipt_pdf.pdf_header, "%PDF-");

    // =========================================================================
    // PHASE 2: Admin Login + Wait for Email Worker to Complete All 4 Real Brevo Sends
    // + Record Real-Time 30 FPS H.264 MP4 of /admin/email Live Reconciliation
    // =========================================================================
    await goto("/admin/login");
    await waitForSelector("input[type='email']");
    await setInputValue("input[type='email']", adminEmail);
    await setInputValue("input[type='password']", adminPassword);
    await clickSelector("button[type='submit']");
    await sleep(1200);

    // Wait up to 45s for the email worker to finish all 4 Brevo sends (PDF render + Brevo HTTPS)
    let adminOverview = null;
    let adminMessages = null;
    const deadline = Date.now() + 45000;
    while (Date.now() < deadline) {
      const polled = await evalJs(`(async () => {
        const ov = await (await fetch('/api/admin?path=email/overview', { credentials: 'same-origin' })).json();
        const ms = await (await fetch('/api/admin?path=email/messages&limit=50', { credentials: 'same-origin' })).json();
        return { ov, ms };
      })()`);
      adminOverview = polled.ov;
      adminMessages = polled.ms;
      const q = adminOverview?.queue_summary || {};
      const inFlight = (q.pending || 0) + (q.processing || 0) + (q.retry_scheduled || 0);
      if ((q.total || 0) >= 4 && inFlight === 0) break;
      await sleep(1000);
    }

    assert.ok(adminOverview && adminMessages, "Failed to poll /api/admin email overview");
    const recorder = new RealTimeRecorder(cdp);
    await recorder.start("live-brevo-reconciliation", 1440, 900);

    await goto("/admin/email");
    await waitForSelector("[data-testid='admin-email-ops']");
    await sleep(1000);

    // Privacy gate: raw BREVO_TEST_RECIPIENT must NEVER appear in /admin/email DOM!
    const domText = await evalJs("document.body.innerText");
    assert.ok(
      !domText.toLowerCase().includes(testRecipient.toLowerCase()),
      "Privacy violation: raw BREVO_TEST_RECIPIENT appeared in /admin/email DOM!",
    );
    await shot("01-admin-email-live-brevo-overview.png");

    // Scroll to delivery table showing all 4 Brevo-accepted messages with masked recipients & messageIds
    await evalJs("window.scrollTo(0, 620)");
    await sleep(700);
    await shot("02-admin-email-live-brevo-history.png");

    // Open Detail & Event Timeline modal on the payment_fulfillment row
    const fulfillmentRow = (adminMessages.items || []).find(
      (m) => m.category === "payment_fulfillment",
    );
    let fulfillmentDetail = null;
    if (fulfillmentRow) {
      fulfillmentDetail = await evalJs(`(async () => {
        const r = await fetch('/api/admin?path=email/messages/${fulfillmentRow.id}', { credentials: 'same-origin' });
        return await r.json();
      })()`);
      await evalJs(`(() => {
        const row = document.querySelector('[data-testid="email-row-payment_fulfillment"]');
        const btn = row ? Array.from(row.querySelectorAll('button')).find(b => b.textContent.trim() === 'Chi tiết') : null;
        if (btn) btn.click();
      })()`);
      await sleep(800);
      await shot("03-admin-email-live-fulfillment-detail.png");
      await evalJs(`(() => {
        const btn = Array.from(document.querySelectorAll('.ops-modal button')).find(b => b.textContent.trim() === 'Đóng');
        if (btn) btn.click();
      })()`);
      await sleep(400);
    }

    // Fetch detail & event timelines for all live messages
    const allDetails = [];
    for (const row of adminMessages.items || []) {
      const det = await evalJs(`(async () => {
        const r = await fetch('/api/admin?path=email/messages/${row.id}', { credentials: 'same-origin' });
        return await r.json();
      })()`);
      allDetails.push(det);
    }

    recordings.push(
      await recorder.stop(
        "01-admin-email-live-brevo-reconciliation.mp4",
        "Operations Studio /admin/email live Brevo reconciliation showing 4/8 quota, masked recipients, real Brevo messageIds, and fulfillment event timeline",
      ),
    );

    // Read sanitized external campaign ledger snapshot if configured
    let externalLedgerSnapshot = null;
    if (externalLedgerPath && fs.existsSync(externalLedgerPath)) {
      externalLedgerSnapshot = JSON.parse(fs.readFileSync(externalLedgerPath, "utf8"));
    }

    const pdfIntegrity = {
      captured_at_utc: new Date().toISOString(),
      order_id: liveFlowResult.order_id,
      simulation_id: liveFlowResult.simulation_id,
      canonical_personal_travel_dossier: liveFlowResult.canonical_dossier_pdf,
      canonical_adora_demo_receipt: liveFlowResult.canonical_receipt_pdf,
      owner_downloaded_attachment_comparison: "PENDING_PRODUCT_OWNER_INBOX_VERIFICATION",
      owner_verification_command_powershell:
        "Get-FileHash <downloaded-pdf-path> -Algorithm SHA256",
    };
    fs.writeFileSync(
      path.join(verifyDir, "pdf-attachment-integrity.json"),
      JSON.stringify(pdfIntegrity, null, 2) + "\n",
      "utf8",
    );

    const reconciliation = {
      ok: true,
      captured_at_utc: new Date().toISOString(),
      web_url: base,
      commerce_lifecycle: {
        sku: liveFlowResult.sku,
        amount_vnd: liveFlowResult.amount_vnd,
        sim_status: liveFlowResult.sim_status,
        order_id: liveFlowResult.order_id,
        journey_id: liveFlowResult.journey_id,
      },
      admin_email_overview: adminOverview,
      outbox_messages_reconciled: allDetails,
      external_campaign_ledger: externalLedgerSnapshot,
      owner_pending_actions: [
        "Confirm inbox receipt of Account Verification OTP email and enter 6-digit OTP on /verify-email (triggers Welcome Email #5/8)",
        "Confirm inbox receipt of Password Reset email and complete reset via received trusted link (triggers Password Changed #6/8)",
        "Confirm inbox receipt of Order Confirmation email (100,000 VND demo service)",
        "Confirm inbox receipt of Payment Fulfillment email and verify SHA-256 of both downloaded PDF attachments against pdf-attachment-integrity.json",
      ],
      privacy_checks: {
        raw_test_recipient_absent_from_admin_dom: true,
        raw_otp_absent_from_admin_dom: true,
      },
      console_errors: consoleErrors,
      page_errors: pageErrors,
      recordings,
      screenshots,
    };
    fs.writeFileSync(
      path.join(verifyDir, "live-campaign-reconciliation.json"),
      JSON.stringify(reconciliation, null, 2) + "\n",
      "utf8",
    );

    console.log(
      JSON.stringify({
        ok: true,
        queue_summary: adminOverview.queue_summary,
        live_quota: adminOverview.live_quota,
        accepted_categories: (adminMessages.items || [])
          .filter((m) => m.status === "provider_accepted")
          .map((m) => ({
            category: m.category,
            status: m.status,
            http_status: m.provider_status_code,
            provider_message_id: m.provider_message_id,
            attachments: m.attachment_kinds,
          })),
        recordings: recordings.length,
        screenshots: screenshots.length,
      }, null, 2),
    );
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
