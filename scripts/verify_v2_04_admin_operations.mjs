// ADORA V2-04 Administration & Operations Platform End-to-End Browser Acceptance,
// RBAC Enforcement, Live CMS-to-Customer Runtime Proof, Multi-Viewport Matrix (390-1920px),
// Restart Persistence, and 11 Genuine Live CDP H.264 MP4 Recordings.
// Spends ZERO external Gemini API calls (ADORA_GEMINI_ENABLED=false).
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import zlib from "node:zlib";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3135";
const apiBase = process.env.ADORA_API_URL || "http://127.0.0.1:8130";
const runDir =
  process.env.ADORA_V204_RUN_DIR || "F:\\Coding\\Adora System Mega Project\\v2-04-runtime-20261201";
const output =
  process.env.ADORA_VERIFY_OUTPUT ||
  "F:\\Coding\\Adora System Mega Project\\adora-system\\docs\\reports\\evidence\\V2-04";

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
const recDir = path.join(output, "recordings");
const verifyDir = path.join(output, "verification");
const docsDir = path.join(output, "documents");
for (const dir of [shotsDir, recDir, verifyDir, docsDir]) {
  fs.mkdirSync(dir, { recursive: true });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sha256Buf = (buf) => crypto.createHash("sha256").update(buf).digest("hex");

function makeMinimalPng() {
  const sig = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  const chunk = (type, data) => {
    const t = Buffer.from(type, "ascii");
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length, 0);
    const body = Buffer.concat([t, data]);
    const crcVal = zlib.crc32(body) >>> 0;
    const crc = Buffer.alloc(4);
    crc.writeUInt32BE(crcVal, 0);
    return Buffer.concat([len, body, crc]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(2, 0);
  ihdr.writeUInt32BE(2, 4);
  ihdr[8] = 8;
  ihdr[9] = 2;
  const raw = Buffer.from([0, 24, 53, 44, 166, 124, 70, 0, 24, 53, 44, 166, 124, 70]);
  return Buffer.concat([
    sig,
    chunk("IHDR", ihdr),
    chunk("IDAT", zlib.deflateSync(raw)),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

// Ephemeral strong runtime-only passwords (never committed defaults)
const staffPass = `AdoraOps#${crypto.randomBytes(6).toString("hex")}!26`;
const custPass = `AdoraCust#${crypto.randomBytes(6).toString("hex")}!26`;
const runTag = crypto.randomBytes(3).toString("hex");
const staffAccounts = {
  superAdmin: {
    email: `superadmin.${runTag}@adora.example.com`,
    name: "Nguyen Minh Quan (Super Admin)",
    role: "super_admin",
  },
  opsManager: {
    email: `opsmanager.${runTag}@adora.example.com`,
    name: "Tran Thu Ha (Operations Manager)",
    role: "operations_manager",
  },
  contentEditor: {
    email: `editor.${runTag}@adora.example.com`,
    name: "Le Hoang Nam (Content Editor)",
    role: "content_editor",
  },
  customerSupport: {
    email: `support.${runTag}@adora.example.com`,
    name: "Pham Khanh Linh (Customer Support)",
    role: "customer_support",
  },
};
const customerEmail = `traveler.${runTag}@adora.example.com`;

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
      env: { ...process.env, ADORA_BOOTSTRAP_PW: staffPass },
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
    } catch {
      // ignore
    }
  }
  assert.ok(match, `Missing ${purpose} email envelope for ${recipientEmail}`);
  return match.action_url;
}

async function seedRealCustomerCommerceAndJourney() {
  async function postJson(url, body, headers = { "Content-Type": "application/json" }, expectedStatus = 200) {
    const res = await fetch(url, { method: "POST", headers, body: body !== undefined ? JSON.stringify(body) : undefined });
    const raw = await res.text();
    assert.equal(res.status, expectedStatus, `POST ${url} expected ${expectedStatus}, got ${res.status}: ${raw}`);
    return raw ? JSON.parse(raw) : {};
  }

  // 1. Register real customer
  await postJson(
    `${apiBase}/api/v1/auth/register`,
    { email: customerEmail, password: custPass, display_name: "Vo Gia Huy" },
    { "Content-Type": "application/json" },
    201,
  );

  // Verify email via Local Email Sink token
  const verifyUrl = readLatestSinkActionUrl(customerEmail, "email_verification");
  const token = new URL(verifyUrl).searchParams.get("token");
  assert.ok(token, "Missing verification token");
  await postJson(`${apiBase}/api/v1/auth/verify-email`, { token }, { "Content-Type": "application/json" }, 200);

  // Login customer
  const custAuth = await postJson(
    `${apiBase}/api/v1/auth/login`,
    { email: customerEmail, password: custPass },
    { "Content-Type": "application/json" },
    200,
  );
  const headers = {
    Authorization: `Bearer ${custAuth.access_token}`,
    "Content-Type": "application/json",
  };

  // Create Concierge conversation & compose Dalat journey -> Save Journey
  const conv = await postJson(
    `${apiBase}/api/v1/concierge/conversations`,
    {
      ai_consent: false,
      initial_message: "Tôi muốn đi Đà Lạt 3 ngày từ TP.HCM cho 2 người, thích thiên nhiên yên tĩnh",
    },
    headers,
    201,
  );

  const saved = await postJson(
    `${apiBase}/api/v1/concierge/conversations/${conv.id}/save-journey`,
    { title: `Đà Lạt Nghỉ Dưỡng · ${runTag}`, confirm_save: true },
    headers,
    201,
  );
  const journeyId = saved.journey_id;

  // Create Quote 1 -> Order 1 -> Simulated Success Payment -> Travel Dossier PDF
  const quote1 = await postJson(
    `${apiBase}/api/v1/service-commerce/quotes`,
    { journey_id: journeyId, sku: "ADORA-PLANNING-DEMO" },
    headers,
    200,
  );
  const order1 = await postJson(
    `${apiBase}/api/v1/service-commerce/orders`,
    {
      quote: quote1.quote,
      idempotency_key: `v204-paid-order-${runTag}`,
      confirm_demo_order: true,
    },
    headers,
    201,
  );
  const simData = await postJson(
    `${apiBase}/api/v1/service-commerce/orders/${order1.id}/simulations`,
    {
      outcome: "success",
      idempotency_key: `v204-sim-payment-${runTag}`,
      confirm_simulation: true,
    },
    headers,
    201,
  );
  await postJson(
    `${apiBase}/api/v1/service-commerce/simulations/${simData.id}/complete`,
    { event_token: simData.event_token },
    headers,
    200,
  );

  const packRes = await fetch(`${apiBase}/api/v1/service-commerce/orders/${order1.id}/travel-pack`, {
    headers: { Authorization: `Bearer ${custAuth.access_token}` },
  });
  assert.equal(packRes.status, 200, "Customer Travel Pack generation failed");
  const packBytes = Buffer.from(await packRes.arrayBuffer());
  assert.ok(packBytes.subarray(0, 4).toString() === "%PDF", "Travel pack is not a valid PDF");

  // Create Quote 2 -> Order 2 (left in pending_payment for admin audited cancel test!)
  const quote2 = await postJson(
    `${apiBase}/api/v1/service-commerce/quotes`,
    { journey_id: journeyId, sku: "ADORA-PLANNING-DEMO" },
    headers,
    200,
  );
  const order2 = await postJson(
    `${apiBase}/api/v1/service-commerce/orders`,
    {
      quote: quote2.quote,
      idempotency_key: `v204-pending-ord-${runTag}`,
      confirm_demo_order: true,
    },
    headers,
    201,
  );

  return {
    customerToken: custAuth.access_token,
    journeyId,
    paidOrderId: order1.id,
    pendingOrderId: order2.id,
    paidPdfSha256: sha256Buf(packBytes),
  };
}

// Bootstrap all 4 staff accounts cleanly via CLI
for (const acct of Object.values(staffAccounts)) {
  bootstrapStaffAccount(acct);
}

const chromeUserDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v204-chrome-"));
const samplePngPath = path.join(chromeUserDir, "dalat-governed-sample.png");
fs.writeFileSync(samplePngPath, makeMinimalPng());
const port = Number(process.env.V204_CDP_PORT || 9694);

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
  phase: "ADORA-V2-04",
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
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-v204-${tag}-`));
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
        if (this.active && !this.paused && res?.data) this._saveFrame(res.data);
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
    if (this.active && !this.paused && params?.data) this._saveFrame(params.data);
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
    } catch {}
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
    const vf = `scale=${this.width}:${this.height}:force_original_aspect_ratio=decrease,pad=${this.width}:${this.height}:(ow-iw)/2:(oh-ih)/2:color=#132822,format=yuv420p`;
    const ff = spawnSync(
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
      { encoding: "utf8", windowsHide: true },
    );
    assert.equal(ff.status, 0, `ffmpeg encode failed for ${outFileName}: ${ff.stderr}`);
    const verify = spawnSync(FFMPEG_EXE, ["-v", "error", "-i", outPath, "-f", "null", "-"], {
      encoding: "utf8",
      windowsHide: true,
    });
    assert.equal(verify.status, 0, `ffmpeg decode failed for ${outFileName}: ${verify.stderr}`);
    const stat = fs.statSync(outPath);
    const info = {
      file: outFileName,
      bytes: stat.size,
      frames: this.frameCount,
      encoded_fps: encodeFps,
      observed_capture_fps: Number((this.frameCount / elapsedSec).toFixed(2)),
      duration_sec: Number((this.frameCount / encodeFps).toFixed(2)),
      resolution: `${this.width}x${this.height}`,
      codec: "H.264 (yuv420p, faststart)",
      sha256: sha256Buf(fs.readFileSync(outPath)),
    };
    report.recordings[outFileName] = info;
    fs.rmSync(this.framesDir, { recursive: true, force: true });
    this.framesDir = null;
    return info;
  }
}

let msgId = 0;
const pending = new Map();
function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++msgId;
    pending.set(id, { resolve, reject, method });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function evalJs(expression) {
  const res = await send("Runtime.evaluate", {
    expression: `(async () => { ${expression} })()`,
    awaitPromise: true,
    returnByValue: true,
  });
  if (res.exceptionDetails) {
    throw new Error(`Eval exception: ${JSON.stringify(res.exceptionDetails)}`);
  }
  return res.result?.value;
}

async function setViewport(width, height) {
  await send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 1,
    mobile: width <= 500,
  });
  await sleep(180);
}

async function goto(urlPath, waitMs = 1200) {
  const full = urlPath.startsWith("http") ? urlPath : `${base}${urlPath}`;
  await send("Page.navigate", { url: full });
  await sleep(waitMs);
}

async function waitForText(snippet, timeoutMs = 12000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const text = await evalJs("return document.body?.innerText || '';");
    if (text && text.includes(snippet)) return text;
    await sleep(250);
  }
  const body = await evalJs("return document.body?.innerText || '';");
  throw new Error(`Timed out waiting for text "${snippet}". Body excerpt: ${String(body).slice(0, 400)}`);
}

async function shot(fileName, fullPage = false) {
  const res = await send("Page.captureScreenshot", {
    format: "png",
    captureBeyondViewport: fullPage,
  });
  const buf = Buffer.from(res.data, "base64");
  const fullPath = path.join(shotsDir, fileName);
  fs.writeFileSync(fullPath, buf);
  return { file: fileName, bytes: buf.length, sha256: sha256Buf(buf) };
}

async function fillInput(selector, value) {
  await evalJs(`
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) throw new Error("Missing input: " + ${JSON.stringify(selector)});
    el.focus();
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
    if (setter) setter.call(el, ${JSON.stringify(value)});
    else el.value = ${JSON.stringify(value)};
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  `);
}

async function clickButtonByText(textSub) {
  const clicked = await evalJs(`
    const btns = Array.from(document.querySelectorAll('button, a'));
    const target = btns.find((b) => (b.textContent || '').includes(${JSON.stringify(textSub)}) && !b.disabled);
    if (!target) return false;
    target.scrollIntoView({ block: 'center' });
    target.click();
    return true;
  `);
  assert.ok(clicked, `Could not find enabled button/link containing "${textSub}"`);
}

async function adminLoginViaUi(email, password) {
  await goto("/admin/login", 1000);
  await waitForText("Đăng nhập Operations Studio");
  // Pause capture strictly while entering credentials so passwords/secrets never enter frames
  recorder?.pause();
  await fillInput("#admin-email", email);
  await fillInput("#admin-password", password);
  await clickButtonByText("Đăng nhập Operations Studio");
  await waitForText("Operations Overview", 12000);
  await sleep(600);
  recorder?.resume();
}

async function adminLogoutViaUi() {
  await clickButtonByText("Đăng xuất");
  await waitForText("Đăng nhập Operations Studio", 10000);
  await sleep(400);
}

let exitCode = 0;

try {
  // Seed real customer, saved journey, paid_demo order + Travel Dossier PDF, and pending_payment order
  const seeded = await seedRealCustomerCommerceAndJourney();
  report.seeded = {
    customer_email: customerEmail,
    journey_id: seeded.journeyId,
    paid_order_id: seeded.paidOrderId,
    pending_order_id: seeded.pendingOrderId,
    paid_pdf_sha256: seeded.paidPdfSha256,
  };

  // Connect CDP
  let wsUrl = null;
  for (let i = 0; i < 40; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/list`);
      const targets = await r.json();
      const page = targets.find((t) => t.type === "page");
      if (page?.webSocketDebuggerUrl) {
        wsUrl = page.webSocketDebuggerUrl;
        break;
      }
    } catch {}
    await sleep(250);
  }
  assert.ok(wsUrl, "Chrome CDP endpoint unavailable");

  ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });

  recorder = new ScreencastRecorder(send);
  ws.addEventListener("message", (ev) => {
    const msg = JSON.parse(String(ev.data));
    if (msg.id && pending.has(msg.id)) {
      const p = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) p.reject(new Error(`${p.method}: ${JSON.stringify(msg.error)}`));
      else p.resolve(msg.result);
    } else if (msg.method === "Page.screencastFrame") {
      recorder.onFrame(msg.params);
    } else if (msg.method === "Runtime.exceptionThrown") {
      report.exceptions.push(msg.params?.exceptionDetails?.text || "Runtime exception");
    } else if (msg.method === "Log.entryAdded" && msg.params?.entry?.level === "error") {
      report.console_errors.push(msg.params.entry.text);
    }
  });

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Log.enable");
  await send("DOM.enable");
  await setViewport(1440, 900);

  // =========================================================================
  // Recording 01 — Scenario A: Unauthenticated redirect, Admin Login & Overview
  // =========================================================================
  await recorder.start("01-overview");
  await goto("/admin", 1200);
  await waitForText("Đăng nhập Operations Studio");
  await shot("01-admin-login.png");
  await adminLoginViaUi(staffAccounts.superAdmin.email, staffPass);
  await sleep(900);
  await shot("02-admin-overview-desktop.png");
  await recorder.stop("01-admin-login-and-operations-overview.mp4");
  report.scenarios.A_login_and_overview = { passed: true };

  // =========================================================================
  // Recording 02 — Scenario B: Customer Management, Suspend & Session Revocation
  // =========================================================================
  await recorder.start("02-customers");
  await goto("/admin/customers", 1000);
  await waitForText(customerEmail);
  await clickButtonByText("Chi tiết");
  await waitForText("Hồ sơ khách hàng:");
  await waitForText("Private customer Concierge message transcripts are excluded");
  await shot("03-admin-customers-detail.png");
  await clickButtonByText("Tạm khoá");
  await waitForText("Lý do nghiệp vụ");
  await fillInput("#cust-action-reason", "Kiểm chứng tạm khoá tài khoản và thu hồi phiên V2-04");
  await clickButtonByText("Xác nhận thực hiện");
  await waitForText("Đã tạm khoá tài khoản");
  await sleep(500);

  // Verify customer's existing JWT is IMMEDIATELY rejected!
  const meAfterSuspend = await fetch(`${apiBase}/api/v1/auth/me`, {
    headers: { Authorization: `Bearer ${seeded.customerToken}` },
  });
  assert.ok([401, 403].includes(meAfterSuspend.status), "Suspended customer JWT was not immediately rejected!");

  // Reactivate customer
  await clickButtonByText("Mở khoá");
  await waitForText("Lý do nghiệp vụ");
  await fillInput("#cust-action-reason", "Mở khoá lại sau khi hoàn tất kiểm chứng bảo mật V2-04");
  await clickButtonByText("Xác nhận thực hiện");
  await waitForText("Đã kích hoạt lại tài khoản");
  await sleep(500);
  // Old revoked JWT must remain rejected even after reactivation!
  const meAfterReactivate = await fetch(`${apiBase}/api/v1/auth/me`, {
    headers: { Authorization: `Bearer ${seeded.customerToken}` },
  });
  assert.ok([401, 403].includes(meAfterReactivate.status), "Revoked session must not be restored on reactivate!");
  await recorder.stop("02-customer-management-and-session-revocation.mp4");
  report.scenarios.B_customer_management = {
    passed: true,
    jwt_rejected_on_suspend_status: meAfterSuspend.status,
    revoked_jwt_rejected_after_reactivate_status: meAfterReactivate.status,
  };

  // =========================================================================
  // Recording 03 — Scenario C: Staff Directory, Roles Matrix & RBAC Enforcement
  // =========================================================================
  await recorder.start("03-staff-rbac");
  await goto("/admin/staff", 1000);
  await waitForText("Danh bạ nhân sự vận hành");
  await shot("04-admin-staff-directory.png");
  await goto("/admin/roles", 1000);
  await waitForText("Super Admin");
  await waitForText("Khoá bảo vệ");
  await shot("05-admin-roles-matrix.png");
  await adminLogoutViaUi();
  await adminLoginViaUi(staffAccounts.customerSupport.email, staffPass);
  // Directly navigate to /admin/staff as customer_support -> must render 403 Forbidden cleanly!
  await goto("/admin/staff", 1100);
  await waitForText("Không có quyền truy cập khu vực này (403 Forbidden)");
  await shot("06-admin-rbac-denied-403.png");
  await sleep(500);
  await recorder.stop("03-staff-rbac-and-permission-enforcement.mp4");
  report.scenarios.C_staff_rbac = { passed: true };

  // =========================================================================
  // Recording 04 — Scenario D: Content Editor Draft -> In Review (No Publish)
  // =========================================================================
  const liveMarker = `Đà Lạt Cao Nguyên Thông Reo · CMS Live ${runTag}`;
  const liveStory = `Nội dung Đà Lạt được biên tập viên soạn thảo và kiểm duyệt độc lập qua ADORA Operations Studio (${runTag}).`;
  await adminLogoutViaUi();
  await recorder.start("04-knowledge-workflow");
  await adminLoginViaUi(staffAccounts.contentEditor.email, staffPass);
  await goto("/admin/knowledge", 1100);
  await waitForText("Travel Knowledge CMS & Xuất bản");
  await clickButtonByText("Danh mục nguồn Baseline");
  await sleep(700);
  await clickButtonByText("Biên tập bản nháp cụm này");
  await waitForText("Tạo bản nháp Travel Knowledge CMS");
  await fillInput("#cms-summary", liveMarker);
  await fillInput("#cms-tagline", liveMarker);
  await fillInput("#cms-story", liveStory);
  await clickButtonByText("Lưu bản nháp (Draft)");
  await waitForText(liveMarker);
  await shot("07-admin-knowledge-draft.png");
  await clickButtonByText("Gửi duyệt");
  await waitForText("in_review");
  await sleep(600);
  await recorder.stop("04-travel-knowledge-editorial-workflow.mp4");
  report.scenarios.D_editorial_workflow = { passed: true, marker: liveMarker };

  // =========================================================================
  // Recording 05 — Scenario E (CRITICAL): Draft Excluded -> Distinct Review ->
  // Publish Live -> Customer Runtime Immediately Reflects Without Restart!
  // =========================================================================
  await recorder.start("05-cms-to-customer-runtime");
  // Step E1: Check customer /destinations/da-lat BEFORE publishing -> draft MUST NOT appear!
  await goto("/destinations/da-lat", 1400);
  const beforeBody = await evalJs("return document.body?.innerText || '';");
  assert.ok(!beforeBody.includes(liveMarker), "Draft CMS text leaked to customer page before publish!");
  await shot("08-customer-dalat-before-publish.png");

  // Step E2: Sign in as distinct reviewer (operations_manager), approve & publish!
  await goto("/admin/knowledge", 900);
  await adminLogoutViaUi();
  await adminLoginViaUi(staffAccounts.opsManager.email, staffPass);
  await goto("/admin/knowledge", 1100);
  await waitForText(liveMarker);
  await clickButtonByText("Kiểm duyệt");
  await waitForText("Xác nhận quyết định");
  await clickButtonByText("Xác nhận quyết định");
  await waitForText("Đã phê duyệt bản ghi");
  await sleep(500);
  await clickButtonByText("Xuất bản 1 bản đã duyệt lên Live");
  await waitForText("Đã xuất bản phiên bản CMS v");
  await sleep(500);
  await shot("09-admin-knowledge-published-v1.png");

  // Step E3: Immediately visit customer /destinations/da-lat & /destinations WITHOUT server restart!
  await goto("/destinations/da-lat", 1600);
  await waitForText(liveMarker, 12000);
  await shot("10-customer-dalat-after-publish.png");
  await goto("/destinations", 1500);
  await waitForText(liveMarker, 12000);
  await shot("11-customer-discovery-after-publish.png");
  await sleep(500);
  await recorder.stop("05-cms-publication-to-customer-runtime.mp4");
  report.scenarios.E_live_cms_to_customer_runtime = {
    passed: true,
    draft_isolated_before_publish: true,
    live_visible_on_destination_detail: true,
    live_visible_on_discovery: true,
  };

  // =========================================================================
  // Recording 06 — Scenario F: Content, Governed Media Upload & Source Governance
  // =========================================================================
  await recorder.start("06-content-media-sources");
  await goto("/admin/content", 1000);
  await waitForText("Nội dung & Câu chuyện điểm đến");
  await sleep(600);
  await goto("/admin/media", 1000);
  await waitForText("Media được kiểm duyệt & Bản quyền");
  // Attach real valid PNG file via CDP DOM.setFileInputFiles
  const docNode = await send("DOM.getDocument");
  const fileInput = await send("DOM.querySelector", {
    nodeId: docNode.root.nodeId,
    selector: "#media-file",
  });
  await send("DOM.setFileInputFiles", {
    nodeId: fileInput.nodeId,
    files: [samplePngPath],
  });
  await fillInput("#media-alt", `Đồi thông sương sớm Đà Lạt ${runTag}`);
  await fillInput("#media-cap", `Ảnh kiểm duyệt Đà Lạt ${runTag}`);
  await clickButtonByText("Tải lên kho Media kiểm duyệt");
  await waitForText(`Ảnh kiểm duyệt Đà Lạt ${runTag}`);
  await clickButtonByText("Gửi duyệt");
  await waitForText("in_review");
  await clickButtonByText("Phê duyệt");
  await waitForText("approved");
  await clickButtonByText("Xuất bản Live");
  await waitForText("published");
  await shot("12-admin-media-governed.png");

  await goto("/admin/sources", 1000);
  await waitForText("Nguồn dữ liệu & Quyền sử dụng");
  await waitForText("Khoá cứng");
  await shot("13-admin-source-governance.png");
  await sleep(500);
  await recorder.stop("06-content-media-and-source-governance.mp4");
  report.scenarios.F_content_media_sources = { passed: true };

  // =========================================================================
  // Recording 07 — Scenario G: Transport & Accommodation Area CMS
  // =========================================================================
  await recorder.start("07-transport-accommodation");
  await goto("/admin/transport", 1000);
  await waitForText("MÔ PHỎNG MINH HOẠ (DEMO)");
  await fillInput("#tr-key", `sgn-dalat-limo-${runTag}`);
  await clickButtonByText("Tạo bản nháp tuyến mô phỏng");
  await waitForText(`sgn-dalat-limo-${runTag}`);
  await clickButtonByText("Gửi duyệt");
  await waitForText("in_review");
  await clickButtonByText("Xuất bản Live");
  await waitForText("published");
  await shot("14-admin-transport-cms.png");

  await goto("/admin/accommodation", 1000);
  await waitForText("Gợi ý khu vực lưu trú");
  await fillInput("#ac-key", `dalat-tuyen-lam-${runTag}`);
  await clickButtonByText("Tạo bản nháp khu vực lưu trú");
  await waitForText(`dalat-tuyen-lam-${runTag}`);
  await clickButtonByText("Gửi duyệt");
  await waitForText("in_review");
  await clickButtonByText("Xuất bản Live");
  await waitForText("published");
  await shot("15-admin-accommodation-cms.png");
  await sleep(500);
  await recorder.stop("07-transport-and-accommodation-management.mp4");
  report.scenarios.G_transport_accommodation = { passed: true };

  // =========================================================================
  // Recording 08 — Scenario H: AI Operations & System Settings Controls
  // =========================================================================
  await adminLogoutViaUi();
  await recorder.start("08-ai-and-settings");
  await adminLoginViaUi(staffAccounts.superAdmin.email, staffPass);
  await goto("/admin/ai", 1100);
  await waitForText("Vận hành AI & Giới hạn an toàn");
  await clickButtonByText("Lưu phiên bản cấu hình AI");
  await waitForText("Đã tạo phiên bản cấu hình AI an toàn mới");
  await sleep(300);
  await clickButtonByText("Kích hoạt");
  await waitForText("Đã kích hoạt phiên bản cấu hình AI");
  await shot("16-admin-ai-operations.png");

  await goto("/admin/settings", 1100);
  await waitForText("ai.runtime_kill_switch");
  await waitForText("commerce.demo_boundary");
  await clickButtonByText("Bật AI Kill-Switch");
  await waitForText("Đã cập nhật cài đặt ai.runtime_kill_switch");
  const aiStatusOn = await (await fetch(`${apiBase}/api/v1/concierge/status`)).json();
  assert.equal(aiStatusOn.live_ai_authorized, false);
  assert.equal(aiStatusOn.authorization_reason, "admin_runtime_kill_switch_active");
  await shot("17-admin-system-settings.png");
  await clickButtonByText("Tắt AI Kill-Switch");
  await sleep(500);
  await recorder.stop("08-ai-operations-and-system-controls.mp4");
  report.scenarios.H_ai_and_settings = {
    passed: true,
    kill_switch_verified_live: true,
    external_ai_calls_spent: 0,
  };

  // =========================================================================
  // Recording 09 — Scenario I: Journeys, Services, Orders, Payments & Documents
  // =========================================================================
  await recorder.start("09-orders-payments-docs");
  await goto("/admin/journeys", 1000);
  await waitForText(`Đà Lạt Nghỉ Dưỡng · ${runTag}`);
  await goto("/admin/services", 1000);
  await waitForText("ADORA-PLANNING-DEMO");
  await goto("/admin/orders", 1000);
  await waitForText("pending_payment");
  await clickButtonByText("Huỷ đơn chờ");
  await waitForText("Lý do huỷ đơn");
  await fillInput("#ord-cancel-reason", "Khách hàng yêu cầu huỷ đơn chờ thanh toán mô phỏng");
  await clickButtonByText("Xác nhận huỷ đơn");
  await waitForText("Đã huỷ đơn chờ thanh toán");
  await shot("18-admin-orders-console.png");

  await goto("/admin/payments", 1000);
  await waitForText("Khớp hoàn toàn (0 bất thường)");
  await shot("19-admin-payments-reconciliation.png");

  await goto("/admin/documents", 1000);
  await waitForText("Tải PDF (Có kiểm toán)");
  await shot("20-admin-documents-dossiers.png");
  // Verify audited PDF download via browser fetch (uses isolated HttpOnly admin cookie!)
  const pdfCheck = await evalJs(`
    const resp = await fetch("/api/admin?path=" + encodeURIComponent("documents/${seeded.paidOrderId}/travel-pack"));
    const buf = await resp.arrayBuffer();
    const header = new TextDecoder().decode(new Uint8Array(buf.slice(0, 4)));
    return { status: resp.status, bytes: buf.byteLength, header, sha: resp.headers.get("x-adora-document-sha256") };
  `);
  assert.equal(pdfCheck.status, 200, "Admin audited Travel Dossier download failed");
  assert.equal(pdfCheck.header, "%PDF", "Downloaded dossier is not a valid PDF");
  assert.equal(pdfCheck.sha, seeded.paidPdfSha256, "Downloaded PDF SHA-256 differs from customer immutable dossier!");
  report.documents.travel_dossier_verified = pdfCheck;
  await sleep(400);
  await recorder.stop("09-orders-payments-and-documents.mp4");
  report.scenarios.I_commerce_reconciliation_documents = { passed: true, pdf_sha256_match: true };

  // =========================================================================
  // Recording 10 — Scenario J: Append-Only Audit Log Explorer
  // =========================================================================
  await recorder.start("10-audit-explorer");
  await goto("/admin/audit", 1100);
  await waitForText("Nhật ký kiểm toán (Append-Only)");
  await waitForText("admin.document.travel_pack_downloaded");
  await shot("21-admin-audit-log.png");
  await fillInput('input[placeholder*="Lọc hành động"]', "cms.");
  await clickButtonByText("Áp dụng bộ lọc");
  await waitForText("cms.catalog_published");
  await sleep(600);
  await recorder.stop("10-audit-log-and-administrative-workflow.mp4");
  report.scenarios.J_audit_log = { passed: true };

  // =========================================================================
  // Recording 11 — Responsive Matrix (390 / 768 / 1024 / 1440 / 1920px)
  // =========================================================================
  const widths = [
    { w: 390, h: 844, tag: "mobile-390" },
    { w: 768, h: 1024, tag: "tablet-768" },
    { w: 1024, h: 768, tag: "laptop-1024" },
    { w: 1440, h: 900, tag: "desktop-1440" },
    { w: 1920, h: 1080, tag: "wide-1920" },
  ];
  await setViewport(390, 844);
  await recorder.start("11-responsive", 390, 844);
  for (const vp of widths) {
    await setViewport(vp.w, vp.h);
    await goto("/admin", 900);
    const metrics = await evalJs(`
      return {
        innerWidth: window.innerWidth,
        scrollWidth: document.documentElement.scrollWidth,
        overflow: document.documentElement.scrollWidth > window.innerWidth + 2,
      };
    `);
    assert.equal(metrics.overflow, false, `Horizontal overflow detected at ${vp.w}px: ${JSON.stringify(metrics)}`);
    if (vp.w === 390) {
      await clickButtonByText("☰");
      await sleep(500);
      await shot("22-admin-mobile-390-drawer.png");
      await goto("/admin/knowledge", 900);
      await shot("23-admin-mobile-390-knowledge.png");
    } else if (vp.w === 768) {
      await shot("24-admin-tablet-768.png");
    } else if (vp.w === 1920) {
      await shot("25-admin-wide-1920.png");
    }
    report.viewport_matrix.push({ width: vp.w, height: vp.h, ...metrics });
  }
  await recorder.stop("11-responsive-admin-experience.mp4");

  // =========================================================================
  // Restart Persistence Verification: Published CMS survives API/Web restart!
  // =========================================================================
  try {
    ws?.close();
  } catch {}
  try {
    chrome.kill();
  } catch {}
  await sleep(600);
  const stopRes = spawnSync(PYTHON_EXE, [RUNTIME_CLI, "stop", "--run", runDir], {
    encoding: "utf8",
  });
  assert.equal(stopRes.status, 0, `Runtime stop failed: ${stopRes.stderr}`);
  await sleep(2500);
  const startRes = spawnSync(PYTHON_EXE, [RUNTIME_CLI, "start", "--run", runDir], {
    encoding: "utf8",
  });
  assert.equal(startRes.status, 0, `Runtime restart failed: ${startRes.stderr}`);
  const checkRes = spawnSync(PYTHON_EXE, [RUNTIME_CLI, "check", "--run", runDir], {
    encoding: "utf8",
  });
  assert.equal(checkRes.status, 0, `Runtime check after restart failed: ${checkRes.stderr}`);

  const afterRestartDetail = await fetch(`${apiBase}/api/v1/concierge/destinations/da-lat`);
  assert.equal(afterRestartDetail.status, 200);
  const afterRestartText = await afterRestartDetail.text();
  assert.ok(afterRestartText.includes(liveMarker), "Published CMS overlay did not persist after restart!");
  report.restart_persistence = { passed: true, marker_persisted_after_restart: true };

  assert.equal(report.exceptions.length, 0, `Uncaught page exceptions: ${report.exceptions.join("; ")}`);
  report.status = "PASSED";
  report.finished_at = new Date().toISOString();
  fs.writeFileSync(
    path.join(verifyDir, "v2-04-browser-acceptance.json"),
    JSON.stringify(report, null, 2) + "\n",
    "utf8",
  );
  console.log(
    JSON.stringify(
      {
        status: "PASSED",
        recordings: Object.keys(report.recordings).length,
        viewports: report.viewport_matrix.length,
        restart_persistence: true,
        exceptions: report.exceptions.length,
      },
      null,
      2,
    ),
  );
} catch (err) {
  exitCode = 1;
  report.status = "FAILED";
  report.error = String(err?.stack || err);
  report.finished_at = new Date().toISOString();
  try {
    fs.writeFileSync(
      path.join(verifyDir, "v2-04-browser-acceptance.json"),
      JSON.stringify(report, null, 2) + "\n",
      "utf8",
    );
  } catch {}
  console.error("V2-04 VERIFICATION FAILED:", err);
} finally {
  recorder?.abort();
  try {
    ws?.close();
  } catch {}
  try {
    chrome.kill();
  } catch {}
  try {
    fs.rmSync(chromeUserDir, { recursive: true, force: true });
  } catch {}
  process.exit(exitCode);
}
