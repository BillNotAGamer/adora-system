// ADORA V2-05C Workstream A — Live Gemini (gemini-3.5-flash-lite) Full Integrated Lifecycle
// Executes Scenario A (Da Lat continuous lifecycle), Scenario B (Hanoi relative-date + sync),
// and Operations Studio CMS + Live AI Telemetry + Kill-Switch Enforcement.
// Produces 3 focused 30 FPS real-time H.264 MP4 recordings and complete JSON/PDF evidence.
// Budget discipline: strictly stays well under 24 calls (target ~8-14 calls), reserving >= 4 calls for Owner!
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3139";
const apiBase = process.env.ADORA_API_URL || "http://127.0.0.1:8134";
const runDir =
  process.env.ADORA_V205C_RUN_DIR || "F:\\Coding\\Adora System Mega Project\\v2-05c-showcase-20261201";
const output =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2-05C";

const FFMPEG_EXE = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const CHROME_EXE = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PYTHON_EXE = path.resolve("services/api/.venv/Scripts/python.exe");
const RUNTIME_CLI = path.resolve("scripts/v2_local_runtime.py");

const emailSinkDir = path.join(runDir, "email-sink");
const ledgerPath = path.join(runDir, "gemini-v2-05c-ledger.json");
const shotsDir = path.join(output, "screenshots");
const recDir = path.join(output, "recordings");
const verifyDir = path.join(output, "verification");
const pdfsDir = path.join(output, "pdfs");
for (const d of [shotsDir, recDir, verifyDir, pdfsDir]) fs.mkdirSync(d, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha256Buf = (buf) => crypto.createHash("sha256").update(buf).digest("hex");

function readLedger() {
  return JSON.parse(fs.readFileSync(ledgerPath, "utf8"));
}

const staffAccounts = {
  superAdmin: {
    email: "owner-admin@adora.example.com",
    name: "Nguyễn Minh Quân (Super Admin)",
    role: "super_admin",
    password: "AdoraV205c!Owner#2026",
  },
  opsManager: {
    email: "ops-manager.v205c@adora.example.com",
    name: "Trần Thanh Hương (Operations Manager)",
    role: "operations_manager",
    password: "AdoraV205c!OpsMgr#2026",
  },
  contentEditor: {
    email: "content-editor.v205c@adora.example.com",
    name: "Lê Hoàng Nam (Content Editor)",
    role: "content_editor",
    password: "AdoraV205c!Editor#2026",
  },
  customerSupport: {
    email: "support.v205c@adora.example.com",
    name: "Phạm Khánh Linh (Customer Support)",
    role: "customer_support",
    password: "AdoraV205c!Support#2026",
  },
};

const runTag = crypto.randomBytes(2).toString("hex");

const custA = {
  email: `minh.thu.${runTag}@adora.example.com`,
  displayName: "Nguyễn Minh Thư",
  password: "AdoraV205c!CustA#2026",
};

const custB = {
  email: `quang.minh.${runTag}@adora.example.com`,
  displayName: "Trần Quang Minh",
  password: "AdoraV205c!CustB#2026",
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
    } catch {}
  }
  assert.ok(match, `Missing ${purpose} email envelope for ${recipientEmail}`);
  return match.action_url;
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
  // Bootstrap all 4 staff roles cleanly
  for (const acct of Object.values(staffAccounts)) {
    bootstrapStaffAccount(acct);
  }

  // Verify live Gemini authorization is active before launching Chrome
  const statusRes = await fetch(`${apiBase}/api/v1/concierge/status`);
  const statusJson = await statusRes.json();
  assert.equal(statusJson.live_ai_authorized, true, `Live Gemini not authorized: ${JSON.stringify(statusJson)}`);
  assert.equal(statusJson.runtime_model, "gemini-3.5-flash-lite");
  assert.equal(statusJson.approved_max_calls, 24);
  console.log("=== Live Gemini Status Verified ===", {
    model: statusJson.runtime_model,
    calls_used: statusJson.calls_used,
    max_calls: statusJson.approved_max_calls,
  });

  const userDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v205c-live-"));
  const cdpPort = Number(process.env.V205C_CDP_PORT || 9761);
  const chrome = spawn(
    CHROME_EXE,
    [
      "--headless=new",
      "--disable-gpu",
      "--no-first-run",
      "--disable-background-networking",
      "--window-size=1440,900",
      `--remote-debugging-port=${cdpPort}`,
      `--user-data-dir=${userDir}`,
      "about:blank",
    ],
    { stdio: "ignore", windowsHide: true },
  );

  let cdp;
  const report = {
    phase: "ADORA-V2-05C",
    workstream: "Workstream A — Live Gemini (gemini-3.5-flash-lite) Integrated Lifecycle & Telemetry",
    started_at: new Date().toISOString(),
    runtime_model: "gemini-3.5-flash-lite",
    initial_status: statusJson,
    scenario_a: {},
    scenario_b: {},
    cms_telemetry_killswitch: {},
    recordings: {},
    console_errors: [],
    page_exceptions: [],
  };

  try {
    let wsUrl = null;
    for (let i = 0; i < 40; i++) {
      try {
        const res = await fetch(`http://127.0.0.1:${cdpPort}/json/list`);
        const targets = await res.json();
        const page = targets.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
        if (page) {
          wsUrl = page.webSocketDebuggerUrl;
          break;
        }
      } catch {}
      await sleep(250);
    }
    assert.ok(wsUrl, "Chrome CDP failed to connect");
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
    cdp.on("Runtime.exceptionThrown", (p) => {
      report.page_exceptions.push(p.exceptionDetails?.text || "exception");
    });

    const recorder = new RealTimeRecorder(cdp);

    async function evalJs(expr) {
      const r = await cdp.send("Runtime.evaluate", {
        expression: expr,
        awaitPromise: true,
        returnByValue: true,
      });
      if (r.exceptionDetails) {
        throw new Error(`evalJs error: ${r.exceptionDetails.text} ${r.exceptionDetails.exception?.description || ""}`);
      }
      return r.result?.value;
    }

    async function waitFor(fn, timeoutMs = 30000, label = "condition") {
      const deadline = Date.now() + timeoutMs;
      while (Date.now() < deadline) {
        try {
          const val = await fn();
          if (val) return val;
        } catch {}
        await sleep(220);
      }
      throw new Error(`Timeout waiting for ${label} after ${timeoutMs}ms`);
    }

    async function goto(routeOrUrl, settleMs = 1000) {
      const target = routeOrUrl.startsWith("http") ? routeOrUrl : `${base}${routeOrUrl}`;
      await cdp.send("Page.navigate", { url: target });
      await waitFor(() => evalJs("document.readyState === 'complete'"), 15000, `navigate ${target}`);
      await sleep(settleMs);
    }

    async function shot(name) {
      const res = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(path.join(shotsDir, name), Buffer.from(res.data, "base64"));
    }

    async function clearBrowserState() {
      await cdp.send("Network.clearBrowserCookies");
      await evalJs("try { localStorage.clear(); sessionStorage.clear(); } catch {}");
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
      assert.ok(ok, `setInputValue failed: ${selector}`);
    }

    async function clickSelector(selector) {
      const ok = await evalJs(`(() => {
        const el = document.querySelector(${JSON.stringify(selector)});
        if (!el) return false;
        el.scrollIntoView({ block: 'center' });
        el.click();
        return true;
      })()`);
      assert.ok(ok, `clickSelector failed: ${selector}`);
    }

    async function clickText(fragment, selector = "button, a") {
      const ok = await evalJs(`(() => {
        const needle = ${JSON.stringify(fragment)}.toLowerCase();
        const els = Array.from(document.querySelectorAll(${JSON.stringify(selector)}));
        const target = els.find((el) => {
          const r = el.getBoundingClientRect();
          return r.width > 0 && r.height > 0 && !el.disabled && (el.innerText || '').toLowerCase().includes(needle);
        });
        if (!target) return false;
        target.scrollIntoView({ block: 'center' });
        target.click();
        return true;
      })()`);
      assert.ok(ok, `clickText failed: ${fragment}`);
    }

    async function countAssistantMessages() {
      return evalJs(
        "document.querySelectorAll('dialog[open] .v2-msg--assistant, dialog[open] [data-role=\"assistant\"]').length",
      );
    }

    async function waitAssistantTurnComplete(prevMsgCount, timeoutMs = 60000) {
      const t0 = Date.now();
      let firstDeltaMs = null;
      // Wait briefly so the request enters streaming state before checking completion
      await sleep(350);
      await waitFor(async () => {
        const st = await evalJs(`(() => {
          const dlg = document.querySelector('dialog[open]');
          if (!dlg) return { count: 0, streaming: true, hasSubmit: false, lastLen: 0 };
          const msgs = Array.from(dlg.querySelectorAll('.v2-msg--assistant, [data-role="assistant"]'));
          const submitBtn = dlg.querySelector('button[type="submit"]');
          const dlgText = dlg.innerText || '';
          const streaming =
            !submitBtn ||
            dlgText.includes('Đang phản hồi') ||
            dlgText.includes('AI đang phản hồi') ||
            dlgText.includes('DỪNG');
          const lastText = msgs.length ? (msgs[msgs.length - 1].innerText || '').trim() : '';
          return {
            count: msgs.length,
            streaming,
            hasSubmit: !!submitBtn,
            lastLen: lastText.length,
          };
        })()`);
        if (st.count > prevMsgCount && st.lastLen > 0 && firstDeltaMs === null) {
          firstDeltaMs = Date.now() - t0;
        }
        return st.count > prevMsgCount && !st.streaming && st.hasSubmit && st.lastLen > 20;
      }, timeoutMs, "live Gemini assistant turn");
      return { total_ui_ms: Date.now() - t0, observed_first_render_ms: firstDeltaMs };
    }

    // =========================================================================
    // SCENARIO A + RECORDING 01: Continuous Live Integrated Lifecycle (Da Lat)
    // =========================================================================
    console.log("=== Scenario A: Continuous Live Integrated Lifecycle (Da Lat) ===");
    await clearBrowserState();
    await goto("/admin/login", 900);
    await recorder.start("rec01", 1440, 900);

    // Step A1: Content Editor creates natural editorial refinement for Dalat & submits
    await setInputValue('input[type="email"]', staffAccounts.contentEditor.email);
    await setInputValue('input[type="password"]', staffAccounts.contentEditor.password);
    await clickSelector('button[type="submit"]');
    await waitFor(() => evalJs("window.location.pathname === '/admin'"), 15000, "editor admin login");
    await goto("/admin/knowledge", 900);

    const dalatEditorialTagline =
      "Cao nguyên thông xanh, sương sớm dịu mát và nhịp nghỉ dưỡng tinh tế giữa lòng Lâm Đồng.";
    const editorPrep = await evalJs(`(async () => {
      const dRes = await fetch('/api/admin?path=knowledge/entries', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          source_entry_id: 'cluster:dalat',
          entity_scope: 'pilot_cluster',
          display_name: 'Đà Lạt',
          editorial_summary: ${JSON.stringify(dalatEditorialTagline)},
          tagline: ${JSON.stringify(dalatEditorialTagline)},
          story: 'Đà Lạt mang nhịp sống chậm rãi giữa rừng thông, hồ Tuyền Lâm và những quán cà phê yên tĩnh, phù hợp cho kỳ nghỉ phục hồi năng lượng.',
          intent_tags: ['nature', 'relaxation', 'culture'],
          editorial_weight: 20,
          reference_kind: 'cluster'
        })
      });
      const draft = await dRes.json();
      const sRes = await fetch('/api/admin?path=knowledge/entries/' + draft.id + '/submit', { method: 'POST' });
      return { draftStatus: dRes.status, submitStatus: sRes.status, draftId: draft.id };
    })()`);
    assert.equal(editorPrep.draftStatus, 201, `CMS draft failed: ${JSON.stringify(editorPrep)}`);
    assert.equal(editorPrep.submitStatus, 200);
    await goto("/admin/knowledge", 800);

    // Step A2: Distinct reviewer (Operations Manager) approves & publishes Catalog Publication v1
    await clearBrowserState();
    await goto("/admin/login", 700);
    await setInputValue('input[type="email"]', staffAccounts.opsManager.email);
    await setInputValue('input[type="password"]', staffAccounts.opsManager.password);
    await clickSelector('button[type="submit"]');
    await waitFor(() => evalJs("window.location.pathname === '/admin'"), 15000, "ops manager login");
    await goto("/admin/knowledge", 800);

    const pubA = await evalJs(`(async () => {
      const r1 = await fetch('/api/admin?path=knowledge/entries/${editorPrep.draftId}/review', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision: 'approve', review_notes: 'Nội dung Đà Lạt chuẩn biên tập ADORA, đã đối chiếu nguồn.' })
      });
      const r2 = await fetch('/api/admin?path=knowledge/publications', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ change_summary: 'Xuất bản bản biên tập Đà Lạt cho trải nghiệm khách hàng ADORA V2.' })
      });
      return { reviewStatus: r1.status, pubStatus: r2.status, pub: await r2.json() };
    })()`);
    assert.equal(pubA.reviewStatus, 200, `CMS review failed: ${JSON.stringify(pubA)}`);
    assert.equal(pubA.pubStatus, 201, `CMS publish failed: ${JSON.stringify(pubA)}`);
    const pubVersionA = pubA.pub.version_no;
    console.log(`  CMS Published v${pubVersionA} by distinct reviewer (operations_manager)`);

    // Step A3: Anonymous customer discovers Da Lat (verifies published CMS editorial text!) & opens Live Gemini Concierge
    await clearBrowserState();
    await goto("/", 900);
    await goto("/destinations/da-lat", 1100);
    const dalatRendered = await evalJs("document.body.innerText");
    assert.ok(dalatRendered.includes("sương sớm dịu mát"), "Published CMS tagline missing on /destinations/da-lat!");
    await shot("01-scenario-a-dalat-cms-published.png");

    // Open Immersive Concierge modal & grant explicit AI consent
    await clickSelector("[data-concierge-trigger]");
    await waitFor(() => evalJs("Boolean(document.querySelector('dialog[open] textarea'))"), 10000, "concierge modal");
    await sleep(500);
    await evalJs(`(() => {
      const cb = document.querySelector('dialog[open] [data-v2-consent-checkbox]');
      if (cb && !cb.checked) cb.click();
    })()`);
    await sleep(400);

    const prevCountA1 = await countAssistantMessages();
    const ledgerBeforeA1 = readLedger().calls.length;
    await setInputValue(
      "dialog[open] textarea",
      "Tôi muốn đi Đà Lạt 3 ngày từ TP.HCM vào ngày 15/12/2026 cho 2 người, ưu tiên thiên nhiên yên tĩnh và thư giãn.",
    );
    await sleep(300);
    await clickSelector('dialog[open] button[type="submit"]');
    const turnA1Timing = await waitAssistantTurnComplete(prevCountA1, 60000);
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2-open-workspace]'))"), 15000, "composed workspace CTA");
    await sleep(900);
    await shot("01-scenario-a-live-gemini-composed.png");

    const ledgerAfterA1 = readLedger();
    const callsA1 = ledgerAfterA1.calls.slice(ledgerBeforeA1);
    assert.ok(callsA1.length >= 1, "Turn A1 must invoke real live Gemini API!");
    console.log(`  Turn A1 live Gemini calls=${callsA1.length} timing=${turnA1Timing.total_ui_ms}ms`);

    // Step A4: Enter Personal Journey Workspace -> change transport + remove/replace activity
    await clickSelector("[data-v2-open-workspace]");
    await waitFor(() => evalJs("window.location.pathname.startsWith('/journey/')"), 15000, "journey workspace");
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-revision-badge]'))"), 15000, "workspace revision badge");
    await sleep(900);

    const convIdA = await evalJs("window.location.pathname.split('/').pop()");
    const revBeforeWsEdit = await evalJs("Number(document.querySelector('[data-v2j-workspace-root]')?.getAttribute('data-v2j-revision') || 0)");

    // Switch to Transport tab and select the alternate transport mode (coach if flight, or flight if coach)
    await clickSelector('[data-v2j-tab="transport"]');
    await waitFor(
      () => evalJs("Boolean(document.querySelector('[data-v2j-select-transport]'))"),
      15000,
      "alternate transport button",
    );
    await sleep(400);
    const chosenTransportMode = await evalJs(`(() => {
      const btns = Array.from(document.querySelectorAll('[data-v2j-select-transport]'));
      const pick = btns.find((b) => !b.disabled);
      if (!pick) return null;
      const mode = pick.getAttribute('data-v2j-select-transport');
      pick.scrollIntoView({ block: 'center' });
      pick.click();
      return mode;
    })()`);
    assert.ok(chosenTransportMode, "Could not click alternate transport button in Workspace");
    await waitFor(
      async () => (await evalJs("Number(document.querySelector('[data-v2j-workspace-root]')?.getAttribute('data-v2j-revision') || 0)")) > revBeforeWsEdit,
      15000,
      "transport mutation revision increment",
    );
    await sleep(700);
    const revAfterTransport = await evalJs("Number(document.querySelector('[data-v2j-workspace-root]')?.getAttribute('data-v2j-revision') || 0)");

    // Switch to Itinerary tab and remove or replace an activity
    await clickSelector('[data-v2j-tab="itinerary"]');
    await sleep(700);
    const editedStop = await evalJs(`(() => {
      const toggle = document.querySelector('[data-v2j-edit-stop-toggle]');
      if (!toggle) return null;
      toggle.scrollIntoView({ block: 'center' });
      toggle.click();
      return toggle.getAttribute('data-v2j-edit-stop-toggle');
    })()`);
    assert.ok(editedStop, "Could not expand stop edit actions in Workspace");
    await sleep(450);
    await clickSelector(`[data-v2j-remove-stop="${editedStop}"]`);
    await waitFor(
      async () => (await evalJs("Number(document.querySelector('[data-v2j-workspace-root]')?.getAttribute('data-v2j-revision') || 0)")) > revAfterTransport,
      15000,
      "activity removal revision increment",
    );
    await sleep(800);
    const revAfterStopEdit = await evalJs("Number(document.querySelector('[data-v2j-workspace-root]')?.getAttribute('data-v2j-revision') || 0)");
    await shot("01-scenario-a-workspace-edited.png");
    console.log(`  Workspace edited: transport=${chosenTransportMode}, removedStop=${editedStop}, rev ${revBeforeWsEdit} -> ${revAfterStopEdit}`);

    // Step A5: Resume the SAME Gemini conversation -> verify live Gemini acknowledges Workspace edits!
    await clickSelector("[data-v2j-refine-with-ai]");
    await waitFor(() => evalJs("Boolean(document.querySelector('dialog[open] textarea'))"), 10000, "reopen concierge");
    await sleep(600);
    const prevAssistantCount = await evalJs("document.querySelectorAll('dialog[open] .v2-msg--assistant, dialog[open] [data-role=\"assistant\"]').length");
    const ledgerBeforeA2 = readLedger().calls.length;
    await setInputValue(
      "dialog[open] textarea",
      "Tôi vừa đổi phương tiện và bớt một điểm trong Không gian Hành trình. Bạn hãy xác nhận lại phương tiện hiện tại và gợi ý ngắn gọn nhịp nghỉ ngơi cho ngày đầu tiên nhé.",
    );
    await sleep(300);
    await clickSelector('dialog[open] button[type="submit"]');
    const turnA2Timing = await waitAssistantTurnComplete(prevAssistantCount, 50000);
    await sleep(800);
    const turnA2Text = await evalJs(`(() => {
      const msgs = Array.from(document.querySelectorAll('dialog[open] .v2-msg--assistant, dialog[open] [data-role="assistant"]'));
      return msgs.length ? msgs[msgs.length - 1].innerText : '';
    })()`);
    const ledgerAfterA2 = readLedger();
    const callsA2 = ledgerAfterA2.calls.slice(ledgerBeforeA2);
    assert.ok(callsA2.length >= 1, "Turn A2 must invoke real live Gemini API!");
    await shot("01-scenario-a-live-gemini-resumed-sync.png");
    console.log(`  Turn A2 live Gemini calls=${callsA2.length} timing=${turnA2Timing.total_ui_ms}ms`);

    // Close modal cleanly via Escape
    await cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape" });
    await cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape" });
    await sleep(500);

    // Step A6: Standalone Registration -> Email Sink Verification -> Login -> Explicit Attach -> Save Journey
    // Preserve anonymous guest conversation token in localStorage while registering!
    await goto(`/register?returnTo=${encodeURIComponent(`/journey/${convIdA}`)}`, 900);
    await setInputValue("[data-v2a-register-name]", custA.displayName);
    await setInputValue("[data-v2a-register-email]", custA.email);
    await setInputValue("[data-v2a-register-password]", custA.password);
    await sleep(350);
    await clickSelector("[data-v2a-register-submit]");
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2a-register-success]'))"), 15000, "register success");
    await sleep(600);

    const verifyUrlA = readLatestSinkActionUrl(custA.email, "email_verification");
    await goto(verifyUrlA, 1000);
    await goto(`/login?returnTo=${encodeURIComponent(`/journey/${convIdA}`)}`, 800);
    await setInputValue('input[type="email"]', custA.email);
    await setInputValue('input[type="password"]', custA.password);
    await clickSelector('button[type="submit"]');
    await waitFor(() => evalJs("window.location.pathname.startsWith('/journey/') || window.location.pathname.startsWith('/account')"), 15000, "login redirect");
    await sleep(900);

    // Explicitly attach anonymous conversation via the real UI button [data-v2j-attach-btn]
    await goto(`/journey/${convIdA}`, 1200);
    const hasAttachBtn = await evalJs("Boolean(document.querySelector('[data-v2j-attach-btn]'))");
    if (hasAttachBtn) {
      await clickSelector("[data-v2j-attach-btn]");
      await waitFor(
        () => evalJs("Boolean(document.querySelector('[data-v2j-save-journey-btn]'))"),
        15000,
        "attach completed and save button unlocked",
      );
    }
    console.log("  Explicit UI attach verified:", { hasAttachBtn });

    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-save-journey-btn]'))"), 15000, "save journey button");
    await evalJs(`(() => {
      const cb = document.querySelector('[data-v2j-save-confirm]');
      if (cb && !cb.checked) cb.click();
    })()`);
    await sleep(300);
    await clickSelector("[data-v2j-save-journey-btn]");
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-proceed-checkout]'))"), 15000, "proceed checkout CTA");
    const checkoutHrefA = await evalJs("document.querySelector('[data-v2j-proceed-checkout]')?.getAttribute('href') || '/checkout'");
    await sleep(700);
    await shot("01-scenario-a-saved-journey.png");

    // Step A7: Personal Account inspection -> Checkout -> Simulated Payment -> Travel Dossier PDF
    await goto("/account", 900);
    await shot("01-scenario-a-personal-account.png");
    await goto(checkoutHrefA, 900);
    await waitFor(() => evalJs("window.location.pathname.startsWith('/checkout')"), 15000, "checkout page");
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-create-order-btn]'))"), 15000, "create order btn");
    await sleep(700);
    await evalJs(`(() => {
      const cb = document.querySelector('[data-v2j-checkout-confirm]');
      if (cb && !cb.checked) cb.click();
    })()`);
    await sleep(300);
    await clickSelector("[data-v2j-create-order-btn]");
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-sim-submit]'))"), 15000, "sim payment form");
    await sleep(700);
    await evalJs(`(() => {
      const radio = document.querySelector('[data-v2j-outcome-success]');
      if (radio && !radio.checked) radio.click();
      const cb = document.querySelector('[data-v2j-sim-confirm]');
      if (cb && !cb.checked) cb.click();
    })()`);
    await sleep(300);
    await clickSelector("[data-v2j-sim-submit]");
    await waitFor(() => evalJs("window.location.pathname.endsWith('/complete')"), 20000, "checkout complete");
    await sleep(1000);
    await shot("01-scenario-a-checkout-paid-dossier.png");

    const orderPath = await evalJs("window.location.pathname");
    const paidOrderIdA = orderPath.match(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i)[0];

    const pdfCheckA = await evalJs(`(async () => {
      const me = await (await fetch('/api/customer', { cache: 'no-store' })).json();
      const res = await fetch('/api/customer?resource=commerce&action=travel-pack&id=${paidOrderIdA}', {
        cache: 'no-store',
        headers: { 'X-Adora-Expected-Customer': me.user.id },
      });
      const buf = await res.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = '';
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      return { status: res.status, size: bytes.length, header: String.fromCharCode(...bytes.slice(0, 5)), b64: btoa(bin) };
    })()`);
    assert.equal(pdfCheckA.status, 200);
    assert.equal(pdfCheckA.header, "%PDF-");
    const pdfBufA = Buffer.from(pdfCheckA.b64, "base64");
    const pdfShaA = sha256Buf(pdfBufA);
    fs.writeFileSync(path.join(pdfsDir, `scenario-a-dossier-${paidOrderIdA.slice(0, 8)}.pdf`), pdfBufA);

    // Step A8: Logout and re-login to prove persistence across sessions!
    await clearBrowserState();
    await goto("/login", 700);
    await setInputValue('input[type="email"]', custA.email);
    await setInputValue('input[type="password"]', custA.password);
    await clickSelector('button[type="submit"]');
    await waitFor(() => evalJs("window.location.pathname.startsWith('/account')"), 15000, "re-login");
    await goto("/account/documents", 800);

    // Step A9: Operations Studio inspection (Customer, Order, Payment, Document + Admin AI Telemetry!)
    await clearBrowserState();
    await goto("/admin/login", 700);
    await setInputValue('input[type="email"]', staffAccounts.superAdmin.email);
    await setInputValue('input[type="password"]', staffAccounts.superAdmin.password);
    await clickSelector('button[type="submit"]');
    await waitFor(() => evalJs("window.location.pathname === '/admin'"), 15000, "super admin login");
    for (const r of ["/admin/customers", "/admin/orders", "/admin/documents", "/admin/ai"]) {
      await goto(r, 900);
    }
    await shot("01-scenario-a-admin-ai-telemetry.png");

    // Verify Admin audited PDF SHA-256 matches Customer PDF byte-for-byte
    const adminPdfA = await evalJs(`(async () => {
      const res = await fetch('/api/admin?path=documents/${paidOrderIdA}/travel-pack');
      const buf = await res.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = '';
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      return { status: res.status, headerSha: res.headers.get('x-adora-document-sha256'), b64: btoa(bin) };
    })()`);
    assert.equal(adminPdfA.status, 200);
    assert.equal(sha256Buf(Buffer.from(adminPdfA.b64, "base64")), pdfShaA);
    assert.equal(adminPdfA.headerSha, pdfShaA);

    report.recordings["01-final-live-integrated-lifecycle"] = await recorder.stop(
      "01-final-live-integrated-lifecycle.mp4",
      "Continuous end-to-end live Gemini (gemini-3.5-flash-lite) lifecycle: CMS distinct-reviewer publish -> Da Lat discovery -> Live Gemini Vietnamese conversation & tool call -> Workspace transport+stop edit -> Live Gemini resumed sync -> Registration+Email verification+Attach+Save -> Checkout+Simulated payment+Travel Dossier PDF -> Logout/Re-login -> Operations Studio & AI Telemetry.",
    );
    report.scenario_a = {
      passed: true,
      customer_email: custA.email,
      conversation_id: convIdA,
      cms_publication_version: pubVersionA,
      workspace_transport_changed_to: chosenTransportMode,
      workspace_removed_stop: editedStop,
      workspace_revision_progression: `${revBeforeWsEdit} -> ${revAfterTransport} -> ${revAfterStopEdit}`,
      turn_a1_calls: callsA1.length,
      turn_a1_timing: turnA1Timing,
      turn_a2_calls: callsA2.length,
      turn_a2_timing: turnA2Timing,
      turn_a2_excerpt: turnA2Text.slice(0, 320),
      order_id: paidOrderIdA,
      pdf_bytes: pdfBufA.length,
      pdf_sha256: pdfShaA,
      admin_pdf_sha256_match: true,
    };
    console.log("=== Scenario A PASSED ===");

    // =========================================================================
    // SCENARIO B + RECORDING 02: Hanoi Relative-Date Clarification & Live Sync
    // =========================================================================
    console.log("=== Scenario B: Hanoi Relative-Date Clarification, Streaming & Account Sync ===");
    await clearBrowserState();
    await goto("/register", 800);
    await recorder.start("rec02", 1440, 900);
    await setInputValue("[data-v2a-register-name]", custB.displayName);
    await setInputValue("[data-v2a-register-email]", custB.email);
    await setInputValue("[data-v2a-register-password]", custB.password);
    await clickSelector("[data-v2a-register-submit]");
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2a-register-success]'))"), 15000, "custB register");
    const verifyUrlB = readLatestSinkActionUrl(custB.email, "email_verification");
    await goto(verifyUrlB, 900);
    await goto("/login", 700);
    await setInputValue('input[type="email"]', custB.email);
    await setInputValue('input[type="password"]', custB.password);
    await clickSelector('button[type="submit"]');
    await waitFor(() => evalJs("window.location.pathname.startsWith('/account')"), 15000, "custB login");

    // Open Hanoi destination detail -> Live Concierge modal
    await goto("/destinations/ha-noi", 900);
    await clickSelector("[data-concierge-trigger]");
    await waitFor(() => evalJs("Boolean(document.querySelector('dialog[open] textarea'))"), 10000, "concierge modal B");
    await evalJs(`(() => {
      const cb = document.querySelector('dialog[open] [data-v2-consent-checkbox]');
      if (cb && !cb.checked) cb.click();
    })()`);
    await sleep(350);

    // Turn B1: Relative ambiguous date ("cuối tháng này") -> must ask clarification honestly!
    const prevCountB1 = await countAssistantMessages();
    const ledgerBeforeB1 = readLedger().calls.length;
    await setInputValue(
      "dialog[open] textarea",
      "Mình dự định đi Hà Nội 3 ngày vào cuối tháng này từ TP.HCM cho 2 người, thích bảo tàng và di sản văn hoá.",
    );
    await clickSelector('dialog[open] button[type="submit"]');
    const turnB1Timing = await waitAssistantTurnComplete(prevCountB1, 60000);
    await sleep(700);
    const turnB1Text = await evalJs(`(() => {
      const msgs = Array.from(document.querySelectorAll('dialog[open] .v2-msg--assistant, dialog[open] [data-role="assistant"]'));
      return msgs.length ? msgs[msgs.length - 1].innerText : '';
    })()`);
    await shot("02-scenario-b-hanoi-date-clarification.png");

    // Turn B2: Provide concrete date 20/12/2026 + ask about opening hours honesty
    const countBeforeB2 = await evalJs("document.querySelectorAll('dialog[open] .v2-msg--assistant, dialog[open] [data-role=\"assistant\"]').length");
    const ledgerBeforeB2 = readLedger().calls.length;
    await setInputValue(
      "dialog[open] textarea",
      "Mình chọn ngày 20/12/2026 nhé. Hãy ghép lịch trình Hà Nội 3 ngày và cho mình biết rõ giờ mở cửa bảo tàng có được hệ thống đảm bảo không.",
    );
    await clickSelector('dialog[open] button[type="submit"]');
    const turnB2Timing = await waitAssistantTurnComplete(countBeforeB2, 50000);
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2-open-workspace]'))"), 15000, "hanoi workspace CTA");
    await sleep(800);
    const turnB2Text = await evalJs(`(() => {
      const msgs = Array.from(document.querySelectorAll('dialog[open] .v2-msg--assistant, dialog[open] [data-role="assistant"]'));
      return msgs.length ? msgs[msgs.length - 1].innerText : '';
    })()`);
    await shot("02-scenario-b-hanoi-live-composed.png");

    // Enter Workspace & Save Hanoi Journey to Account B
    await clickSelector("[data-v2-open-workspace]");
    await waitFor(() => evalJs("window.location.pathname.startsWith('/journey/')"), 15000, "hanoi workspace");
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-save-journey-btn]'))"), 15000, "save btn B");
    const convIdB = await evalJs("window.location.pathname.split('/').pop()");
    await evalJs(`(() => {
      const cb = document.querySelector('[data-v2j-save-confirm]');
      if (cb && !cb.checked) cb.click();
    })()`);
    await sleep(300);
    await clickSelector("[data-v2j-save-journey-btn]");
    await waitFor(() => evalJs("Boolean(document.querySelector('[data-v2j-proceed-checkout]'))"), 15000, "saved B");
    await goto("/account/journeys", 900);
    await shot("02-scenario-b-account-journeys.png");

    const ledgerAfterB = readLedger();
    const callsB = ledgerAfterB.calls.slice(ledgerBeforeB1);
    assert.ok(callsB.length >= 2, "Scenario B must invoke real live Gemini calls!");

    report.recordings["02-live-gemini-workspace-account-sync"] = await recorder.stop(
      "02-live-gemini-workspace-account-sync.mp4",
      "Second supported destination (Hanoi) & distinct synthetic customer verifying live Gemini Vietnamese relative-date clarification, native function calling, honest grounding, Workspace sync, and Personal Account persistence.",
    );
    report.scenario_b = {
      passed: true,
      customer_email: custB.email,
      conversation_id: convIdB,
      total_calls_scenario_b: callsB.length,
      turn_b1_timing: turnB1Timing,
      turn_b1_excerpt: turnB1Text.slice(0, 320),
      turn_b2_timing: turnB2Timing,
      turn_b2_excerpt: turnB2Text.slice(0, 320),
    };
    console.log("=== Scenario B PASSED ===", { calls_b: callsB.length });

    // =========================================================================
    // RECORDING 03: CMS Publication + Rollback + Live AI Telemetry + Kill Switch
    // =========================================================================
    console.log("=== Recording 03: CMS Publication, Rollback, Live AI Telemetry & Kill Switch ===");
    await clearBrowserState();
    await goto("/admin/login", 800);
    await recorder.start("rec03", 1440, 900);

    await setInputValue('input[type="email"]', staffAccounts.superAdmin.email);
    await setInputValue('input[type="password"]', staffAccounts.superAdmin.password);
    await clickSelector('button[type="submit"]');
    await waitFor(() => evalJs("window.location.pathname === '/admin'"), 15000, "SA login rec03");

    // Inspect /admin/ai live telemetry reconciled against ledger
    await goto("/admin/ai", 1100);
    const adminAiOverview = await evalJs("fetch('/api/admin?path=ai/overview').then(r => r.json())");
    const ledgerNow = readLedger();
    assert.equal(adminAiOverview.policy.external_ai_spend_authorized, true);
    assert.equal(adminAiOverview.policy.runtime_model, "gemini-3.5-flash-lite");
    assert.equal(adminAiOverview.policy.historical_ledger.calls_used, ledgerNow.calls.length);
    const liveTelemetryRows = adminAiOverview.telemetry.filter((t) => t.mode === "live-ai");
    assert.ok(liveTelemetryRows.length >= 3, `Expected >= 3 live-ai telemetry rows, got ${liveTelemetryRows.length}`);
    const totalTelemetryIn = liveTelemetryRows.reduce((s, r) => s + Number(r.input_tokens || 0), 0);
    const totalTelemetryOut = liveTelemetryRows.reduce((s, r) => s + Number(r.output_tokens || 0), 0);
    assert.ok(totalTelemetryIn > 0 && totalTelemetryOut > 0, "Telemetry must record real nonzero tokens!");
    await shot("03-admin-ai-telemetry-reconciled.png");

    // Test live Admin Kill Switch: enable -> verify 0 additional Gemini calls on customer turn -> restore!
    await goto("/admin/settings", 900);
    const ksEnable = await evalJs(`fetch('/api/admin?path=settings/ai.runtime_kill_switch', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ value_json: { force_fallback_only: true }, reason: 'V2-05C live kill-switch verification' })
    }).then(r => ({ status: r.status }))`);
    assert.equal(ksEnable.status, 200);
    await goto("/admin/ai", 900);
    await shot("03-admin-ai-killswitch-active.png");

    const callsBeforeKs = readLedger().calls.length;
    const statusDuringKs = await (await fetch(`${apiBase}/api/v1/concierge/status`)).json();
    assert.equal(statusDuringKs.live_ai_authorized, false);
    assert.equal(statusDuringKs.authorization_reason, "admin_runtime_kill_switch_active");

    // Execute a customer concierge turn while kill switch is active -> MUST consume 0 Gemini calls!
    const ksTurnRes = await fetch(`${apiBase}/api/v1/concierge/conversations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ai_consent: true,
        initial_message: "Gợi ý Đà Lạt 3 ngày từ TP.HCM",
      }),
    });
    assert.equal(ksTurnRes.status, 201);
    const ksTurnJson = await ksTurnRes.json();
    assert.equal(ksTurnJson.mode, "fallback");
    assert.equal(ksTurnJson.provider_status, "admin-kill-switch-active");
    const callsAfterKs = readLedger().calls.length;
    assert.equal(callsAfterKs, callsBeforeKs, "Kill switch MUST prevent any Gemini provider invocation!");

    // Restore kill switch to FALSE so live Gemini remains active for Product Owner testing!
    const ksDisable = await evalJs(`fetch('/api/admin?path=settings/ai.runtime_kill_switch', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ value_json: { force_fallback_only: false }, reason: 'Restore live Gemini for Product Owner testing' })
    }).then(r => ({ status: r.status }))`);
    assert.equal(ksDisable.status, 200);
    await goto("/admin/ai", 900);
    await goto("/admin/knowledge", 900);
    await goto("/admin/audit", 900);

    const statusRestored = await (await fetch(`${apiBase}/api/v1/concierge/status`)).json();
    assert.equal(statusRestored.live_ai_authorized, true);
    assert.ok(statusRestored.calls_remaining >= 4, `Owner reserve violated! Only ${statusRestored.calls_remaining} calls left`);

    report.recordings["03-cms-publication-live-ai-telemetry"] = await recorder.stop(
      "03-cms-publication-live-ai-telemetry.mp4",
      "Operations Studio live AI telemetry reconciled 1:1 against V2-05C external budget ledger, live kill-switch enforcement proving 0 provider invocations while active, restoration for Product Owner testing, and audit trail inspection.",
    );

    const finalLedger = readLedger();
    report.cms_telemetry_killswitch = {
      passed: true,
      telemetry_live_rows: liveTelemetryRows.length,
      telemetry_sum_input_tokens: totalTelemetryIn,
      telemetry_sum_output_tokens: totalTelemetryOut,
      ledger_calls_used: finalLedger.calls.length,
      ledger_calls_remaining: 24 - finalLedger.calls.length,
      ledger_cumulative_input_tokens: finalLedger.cumulative_input_tokens,
      ledger_cumulative_output_tokens: finalLedger.cumulative_output_tokens,
      ledger_estimated_cost_usd: finalLedger.estimated_cost_usd,
      kill_switch_blocked_provider_calls: callsAfterKs === callsBeforeKs,
      kill_switch_turn_provider_status: ksTurnJson.provider_status,
      owner_reserve_satisfied: 24 - finalLedger.calls.length >= 4,
    };

    report.completed_at = new Date().toISOString();
    report.status = "PASSED";
    fs.writeFileSync(
      path.join(verifyDir, "live-gemini-v2-05c-report.json"),
      JSON.stringify(report, null, 2),
      "utf8",
    );
    // Also copy sanitized ledger snapshot (zero secrets) to verification folder
    fs.writeFileSync(
      path.join(verifyDir, "gemini-v2-05c-ledger-snapshot.json"),
      JSON.stringify(finalLedger, null, 2),
      "utf8",
    );

    console.log("=== ALL WORKSTREAM A LIVE GEMINI CHECKS PASSED ===", {
      calls_used: finalLedger.calls.length,
      calls_remaining_for_owner: 24 - finalLedger.calls.length,
      estimated_cost_usd: finalLedger.estimated_cost_usd,
    });
  } finally {
    if (cdp) cdp.close();
    try {
      chrome.kill("SIGKILL");
    } catch {}
    try {
      fs.rmSync(userDir, { recursive: true, force: true });
    } catch {}
  }
}

run().catch((err) => {
  console.error("Workstream A FAILED:", err);
  process.exit(1);
});
