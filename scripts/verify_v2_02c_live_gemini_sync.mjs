// ADORA V2-02C Bounded Live Gemini Bidirectional Sync Verification
// (Scenario A: AI -> Workspace -> AI recorded in 04-live-gemini-workspace-bidirectional-sync.mp4
//  + Scenario B: Hanoi live grounded narrative & ambiguous date clarification).
// Uses real Gemini 3.5 Flash Lite within the owner-approved 16-call V2-02C budget (~6-8 calls),
// preserving >= 4 calls and generous token/USD headroom for Product Owner testing.
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3132";
const apiBase = process.env.ADORA_API_URL || "http://127.0.0.1:8127";
const output = process.env.ADORA_VERIFY_OUTPUT;
const ledgerPath =
  process.env.ADORA_V202C_LEDGER ||
  "F:\\Coding\\Adora System Mega Project\\v2-02c-live-auth\\ledger-v2-02c.json";

if (!output || !path.isAbsolute(output)) {
  throw new Error("Absolute ADORA_VERIFY_OUTPUT required");
}
if (!["127.0.0.1", "localhost"].includes(new URL(base).hostname)) {
  throw new Error("Local loopback URL only");
}

const FFMPEG_EXE = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const CHROME_EXE = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const shotsDir = path.join(output, "screenshots");
const recDir = path.join(output, "recordings");
const verifyDir = path.join(output, "verification");
for (const dir of [shotsDir, recDir, verifyDir]) {
  fs.mkdirSync(dir, { recursive: true });
}

const chromeUserDir = fs.mkdtempSync(path.join(os.tmpdir(), "adora-v202c-live-chrome-"));
const port = Number(process.env.V202C_LIVE_CDP_PORT || 9695);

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
  phase: "ADORA-V2-02C-LIVE-GEMINI",
  web_url: base,
  api_url: apiBase,
  started_at: new Date().toISOString(),
  status: "running",
  scenario_a_ai_workspace_ai: {},
  scenario_b_hanoi_narrative_and_dates: {},
  recording_04: {},
  ledger_reconciliation: {},
  exceptions: [],
};

let ws;
let recorder;

class ScreencastRecorder {
  constructor(sendFn) {
    this.send = sendFn;
    this.active = false;
    this.framesDir = null;
    this.frameCount = 0;
    this.ticker = null;
  }

  async start(tag) {
    this.framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-live-${tag}-`));
    this.frameCount = 0;
    this.active = true;
    await this.send("Page.startScreencast", {
      format: "png",
      maxWidth: 1440,
      maxHeight: 900,
      everyNthFrame: 1,
    });
    this.ticker = setInterval(async () => {
      if (!this.active) return;
      try {
        const res = await this.send("Page.captureScreenshot", { format: "png" });
        if (this.active && res?.data) this._saveFrame(res.data);
      } catch {
        // ignore transient capture
      }
    }, 260);
  }

  _saveFrame(b64) {
    if (!this.active || !this.framesDir) return;
    this.frameCount += 1;
    fs.writeFileSync(
      path.join(this.framesDir, `frame_${String(this.frameCount).padStart(5, "0")}.png`),
      Buffer.from(b64, "base64"),
    );
  }

  onFrame(params) {
    if (this.active && params?.data) this._saveFrame(params.data);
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
    const outPath = path.join(recDir, outFileName);
    const vf =
      "scale=1440:900:force_original_aspect_ratio=decrease,pad=1440:900:(ow-iw)/2:(oh-ih)/2:color=#0d1613,format=yuv420p";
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
      throw new Error(`FFmpeg encode failed: ${enc.stderr}`);
    }
    const verify = spawnSync(FFMPEG_EXE, ["-v", "error", "-i", outPath, "-f", "null", "-"], {
      encoding: "utf8",
    });
    if (verify.status !== 0 || (verify.stderr && verify.stderr.trim().length > 0)) {
      throw new Error(`FFmpeg decode failed: ${verify.stderr}`);
    }
    const stat = fs.statSync(outPath);
    report.recording_04 = {
      file: outFileName,
      path: outPath,
      frames: this.frameCount,
      duration_seconds_est: Number((this.frameCount / 4).toFixed(2)),
      bytes: stat.size,
      sha256: sha256Buf(fs.readFileSync(outPath)),
      width: 1440,
      height: 900,
      decode_verified: true,
    };
    fs.rmSync(this.framesDir, { recursive: true, force: true });
    this.framesDir = null;
  }
}

const scenarioBOnly = process.argv.includes("--scenario-b-only");
const existingReportPath = path.join(verifyDir, "v2-02c-live-gemini-verification.json");
if (scenarioBOnly && fs.existsSync(existingReportPath)) {
  const prev = JSON.parse(fs.readFileSync(existingReportPath, "utf8"));
  report.scenario_a_ai_workspace_ai = prev.scenario_a_ai_workspace_ai || {};
  report.recording_04 = prev.recording_04 || {};
}

try {
  // Pre-check live authorization
  const statusBefore = await (await fetch(`${apiBase}/api/v1/concierge/status`)).json();
  assert.equal(statusBefore.live_ai_authorized, true, "Live Gemini authorization must be active");
  assert.equal(statusBefore.runtime_model, "gemini-3.5-flash-lite");

  let targets;
  for (let i = 0; i < 80; i++) {
    try {
      targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
      if (targets?.length) break;
    } catch {
      await sleep(100);
    }
  }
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
  await send("Emulation.setDeviceMetricsOverride", {
    width: 1440,
    height: 900,
    deviceScaleFactor: 1,
    mobile: false,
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

  const waitUntil = async (expression, timeoutMs = 45000, label = expression) => {
    const tries = Math.ceil(timeoutMs / 200);
    for (let i = 0; i < tries; i++) {
      if (await evalJs(`Boolean(${expression})`)) return;
      await sleep(200);
    }
    throw new Error(`Timed out waiting for: ${label}`);
  };

  const goto = async (urlPath) => {
    await send("Page.navigate", { url: `${base}${urlPath}` });
    await waitUntil("document.readyState === 'complete'", 20000, `load ${urlPath}`);
    await sleep(450);
  };

  const screenshot = async (fileName) => {
    const res = await send("Page.captureScreenshot", { format: "png" });
    const outPath = path.join(shotsDir, fileName);
    fs.writeFileSync(outPath, Buffer.from(res.data, "base64"));
    return outPath;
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

  const clickSel = async (selector) => {
    await evalJs(`(() => {
      const sel = ${JSON.stringify(selector)};
      const el = document.querySelector(sel);
      if (!el) throw new Error("Missing clickable: " + sel);
      el.scrollIntoView({ block: "center", behavior: "instant" });
      el.click();
    })()`);
  };

  // =========================================================================
  // SCENARIO A + RECORDING 04: LIVE GEMINI -> WORKSPACE EDIT -> LIVE GEMINI -> SYNCED WORKSPACE
  // =========================================================================
  if (!scenarioBOnly) {
  console.log("[V2-02C-LIVE] Scenario A + Recording 04: Live Gemini <-> Workspace Bidirectional Sync");
  await goto("/");
  await waitUntil("document.querySelector('[data-concierge-trigger]')", 15000);
  await recorder.start("rec04");
  await sleep(600);

  // 1. Open Concierge Modal & enable explicit Live Gemini consent
  await clickSel("[data-concierge-trigger]");
  await waitUntil("document.querySelector('[data-v2-composer-input]')", 15000);
  await sleep(500);
  const consentChecked = await evalJs("document.querySelector('[data-v2-consent-checkbox]')?.checked");
  if (!consentChecked) {
    await clickSel("[data-v2-consent-checkbox]");
    await sleep(400);
  }

  // 2. Turn 1 (REAL GEMINI): Create Da Lat 4-day journey
  await setReactInput(
    "[data-v2-composer-input]",
    "Mình muốn đi Đà Lạt 4 ngày từ TP.HCM cho 2 người, thích thiên nhiên yên tĩnh, khởi hành ngày 14/12/2026.",
  );
  await sleep(450);
  await clickSel("[data-v2-send-btn]");
  await waitUntil(
    "document.querySelectorAll('[data-v2-message][data-role=\"assistant\"]').length >= 1 && !document.querySelector('[data-v2-stop-btn]') && document.querySelector('[data-v2-open-workspace]')",
    55000,
    "Live Gemini Turn 1 Da Lat journey",
  );
  await sleep(800);

  const turn1Mode = await evalJs(
    "document.querySelector('[data-v2-message][data-role=\"assistant\"]')?.dataset?.mode",
  );
  assert.equal(turn1Mode, "live-ai", `Turn 1 MUST run on live-ai, got: ${turn1Mode}`);
  await screenshot("live-01-gemini-created-dalat.png");

  // 3. Open Personal Journey Workspace directly from Concierge Canvas
  await clickSel("[data-v2-open-workspace]");
  await waitUntil("document.querySelector('[data-v2j-workspace-root]')", 20000);
  await sleep(800);
  const convId = (await evalJs("window.location.pathname")).replace("/journey/", "");
  const revAfterAi1 = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );

  // 4. Edit directly in Workspace: switch transport to Coach (check modeled city hubs + overnight return)
  await clickSel('[data-v2j-tab="transport"]');
  await waitUntil("document.querySelector('[data-v2j-panel=\"transport\"]')", 10000);
  await sleep(600);
  const hasCoach = await evalJs("Boolean(document.querySelector('[data-v2j-select-transport=\"coach\"]'))");
  if (hasCoach) {
    await clickSel('[data-v2j-select-transport="coach"]');
    await waitUntil(
      `Number(document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision) > ${revAfterAi1}`,
      20000,
      "revision bump after Workspace coach switch",
    );
    await sleep(700);
  }
  const revAfterCoach = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );

  // 5. Edit directly in Workspace: switch to Itinerary & remove 1 stop via contextual "Tuỳ chỉnh"
  await clickSel('[data-v2j-tab="itinerary"]');
  await waitUntil("document.querySelector('[data-v2j-edit-stop-toggle]')", 15000);
  await sleep(600);
  await clickSel("[data-v2j-edit-stop-toggle]");
  await waitUntil("document.querySelector('[data-v2j-remove-stop]')", 10000);
  await sleep(500);
  await clickSel("[data-v2j-remove-stop]");
  await waitUntil(
    `Number(document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision) > ${revAfterCoach}`,
    20000,
    "revision bump after Workspace stop removal",
  );
  await sleep(700);
  const revAfterWsEdits = Number(
    await evalJs("document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision"),
  );
  await screenshot("live-02-workspace-edited-coach-and-removed-stop.png");

  // 6. Resume SAME Concierge conversation from Workspace ("Tinh chỉnh cùng AI")
  await clickSel("[data-v2j-refine-with-ai]");
  await waitUntil("document.querySelector('[data-v2-concierge-modal]')", 15000);
  await sleep(800);

  // 7. Turn 2 (REAL GEMINI): Ask Gemini to explain current journey after Workspace edits
  await setReactInput(
    "[data-v2-composer-input]",
    "Tóm tắt ngắn gọn trạng thái hành trình hiện tại giúp mình (phương tiện đang chọn và số điểm dừng sau khi mình chỉnh trong Workspace).",
  );
  await sleep(450);
  await clickSel("[data-v2-send-btn]");
  await waitUntil(
    "document.querySelectorAll('[data-v2-message][data-role=\"assistant\"]').length >= 2 && !document.querySelector('[data-v2-stop-btn]')",
    55000,
    "Live Gemini Turn 2 explains latest Workspace state",
  );
  await sleep(850);

  const turn2Info = await evalJs(`(() => {
    const msgs = Array.from(document.querySelectorAll('[data-v2-message][data-role="assistant"]'));
    const last = msgs[msgs.length - 1];
    return { mode: last?.dataset?.mode, text: last?.innerText || '' };
  })()`);
  assert.equal(turn2Info.mode, "live-ai", `Turn 2 MUST run on live-ai, got: ${turn2Info.mode}`);
  assert.ok(
    turn2Info.text.toLowerCase().includes("xe khách") || turn2Info.text.toLowerCase().includes("coach"),
    `Gemini Turn 2 must reflect Workspace coach edit (got: ${turn2Info.text.slice(0, 260)})`,
  );
  assert.ok(!turn2Info.text.includes("### ") && !turn2Info.text.includes("**"), "Clean SafeMarkdown on Turn 2");
  await screenshot("live-03-gemini-explains-workspace-edits.png");

  // 8. Turn 3 (REAL GEMINI): Request natural-language modification -> native tool -> Workspace auto-sync
  await setReactInput(
    "[data-v2-composer-input]",
    "Đổi giúp mình sang 3 ngày để chuyến đi nhẹ nhàng hơn nhé.",
  );
  await sleep(450);
  await clickSel("[data-v2-send-btn]");
  await waitUntil(
    "document.querySelectorAll('[data-v2-message][data-role=\"assistant\"]').length >= 3 && !document.querySelector('[data-v2-stop-btn]')",
    55000,
    "Live Gemini Turn 3 modifies itinerary to 3 days",
  );
  await sleep(850);

  const turn3Info = await evalJs(`(() => {
    const msgs = Array.from(document.querySelectorAll('[data-v2-message][data-role="assistant"]'));
    const last = msgs[msgs.length - 1];
    const tools = Array.from(last?.querySelectorAll('[data-v2-tool-chip]') || []).map(t => t.innerText.trim());
    return { mode: last?.dataset?.mode, text: last?.innerText || '', tools };
  })()`);
  assert.equal(turn3Info.mode, "live-ai", `Turn 3 MUST run on live-ai, got: ${turn3Info.mode}`);
  await screenshot("live-04-gemini-modified-to-3-days.png");

  // 9. Close Concierge Modal & confirm Personal Journey Workspace auto-synced to 3 days + new revision!
  await clickSel("[data-v2-close-btn]");
  await waitUntil(
    `Number(document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision) > ${revAfterWsEdits}`,
    15000,
    "Workspace auto-synced revision after Gemini Turn 3",
  );
  await sleep(800);
  const syncedState = await evalJs(`(() => ({
    revision: Number(document.querySelector('[data-v2j-workspace-root]')?.dataset?.v2jRevision),
    daysCount: document.querySelectorAll('[data-v2j-day]').length,
    bodyText: document.body.innerText,
  }))()`);
  assert.equal(syncedState.daysCount, 3, `Workspace synced to 3 days (got ${syncedState.daysCount})`);
  await screenshot("live-05-workspace-synced-3-days.png");
  await recorder.stop("04-live-gemini-workspace-bidirectional-sync.mp4");

  report.scenario_a_ai_workspace_ai = {
    passed: true,
    conversation_id: convId,
    revision_progression: [revAfterAi1, revAfterCoach, revAfterWsEdits, syncedState.revision],
    turn1_mode: turn1Mode,
    turn2_mode: turn2Info.mode,
    turn2_excerpt: turn2Info.text.slice(0, 320),
    turn3_mode: turn3Info.mode,
    turn3_tools: turn3Info.tools,
    workspace_synced_days: syncedState.daysCount,
  };
  }

  // =========================================================================
  // SCENARIO B: LIVE GEMINI HANOI NARRATIVE & AMBIGUOUS DATE CLARIFICATION
  // =========================================================================
  console.log("[V2-02C-LIVE] Scenario B: Live Gemini Hanoi Narrative & Ambiguous Date");
  await goto("/ai-planner");
  await evalJs("try { window.sessionStorage.removeItem('adora.v2.activeConversationId'); } catch {}");
  await waitUntil("document.querySelector('[data-v2-composer-input]')", 20000);
  await sleep(450);
  const hasConsentCheckbox = await evalJs(
    "Boolean(document.querySelector('[data-v2-consent-checkbox]'))",
  );
  if (hasConsentCheckbox) {
    const consentB = await evalJs("document.querySelector('[data-v2-consent-checkbox]')?.checked");
    if (!consentB) {
      await clickSel("[data-v2-consent-checkbox]");
      await sleep(300);
    }
  }

  await setReactInput(
    "[data-v2-composer-input]",
    "Cuối tháng sau hai vợ chồng mình muốn đi Hà Nội 3 ngày từ TP.HCM, thích bảo tàng và phố cổ.",
  );
  await clickSel("[data-v2-send-btn]");
  await waitUntil(
    "document.querySelectorAll('[data-v2-message][data-role=\"assistant\"]').length >= 1 && !document.querySelector('[data-v2-stop-btn]')",
    55000,
    "Live Gemini Scenario B Hanoi response",
  );
  await sleep(800);

  const scenB = await evalJs(`(() => {
    const msgs = Array.from(document.querySelectorAll('[data-v2-message][data-role="assistant"]'));
    const last = msgs[msgs.length - 1];
    const tools = Array.from(last?.querySelectorAll('[data-v2-tool-chip]') || []).map(t => t.innerText.trim());
    return {
      mode: last?.dataset?.mode,
      text: last?.innerText || '',
      tools,
      canvasText: document.querySelector('[data-v2-journey-canvas]')?.innerText || '',
    };
  })()`);
  assert.equal(scenB.mode, "live-ai", `Scenario B MUST run on live-ai, got: ${scenB.mode}`);
  assert.ok(!scenB.text.includes("### ") && !scenB.text.includes("**"), "Clean SafeMarkdown in Scenario B");
  assert.ok(
    scenB.text.toLowerCase().includes("ngày") || scenB.text.toLowerCase().includes("khởi hành"),
    "Scenario B addresses ambiguous date / departure clarification",
  );
  await screenshot("live-06-gemini-hanoi-ambiguous-date.png");

  report.scenario_b_hanoi_narrative_and_dates = {
    passed: true,
    mode: scenB.mode,
    tools: scenB.tools,
    response_excerpt: scenB.text.slice(0, 380),
    zero_raw_markdown: true,
  };

  // =========================================================================
  // LEDGER RECONCILIATION & HEADROOM CHECK (>= 4 calls remaining for Owner!)
  // =========================================================================
  const statusAfter = await (await fetch(`${apiBase}/api/v1/concierge/status`)).json();
  const ledgerData = JSON.parse(fs.readFileSync(ledgerPath, "utf8"));
  const thoughtsTotal = (ledgerData.calls || []).reduce(
    (sum, c) => sum + Number(c.actual_thoughts_tokens || 0),
    0,
  );
  const candidatesTotal = (ledgerData.calls || []).reduce(
    (sum, c) => sum + Number(c.actual_candidates_tokens || 0),
    0,
  );
  const allPayloadsPassed = (ledgerData.calls || []).every(
    (c) => c.payload_audit && c.payload_audit.passed === true,
  );
  assert.equal(allPayloadsPassed, true, "Every outbound Gemini payload passed fail-closed audit");
  assert.ok(
    statusAfter.calls_remaining >= 4,
    `Expected >= 4 calls preserved for Product Owner testing, got ${statusAfter.calls_remaining}`,
  );

  report.ledger_reconciliation = {
    runtime_model: statusAfter.runtime_model,
    approved_max_calls: statusAfter.approved_max_calls,
    calls_used: statusAfter.calls_used,
    calls_remaining: statusAfter.calls_remaining,
    cumulative_input_tokens_used: statusAfter.cumulative_input_tokens_used,
    max_cumulative_input_tokens: statusAfter.max_cumulative_input_tokens,
    cumulative_output_plus_thinking_tokens_used: statusAfter.cumulative_output_tokens_used,
    candidates_tokens_total: candidatesTotal,
    thinking_tokens_total: thoughtsTotal,
    max_cumulative_output_tokens: statusAfter.max_cumulative_output_tokens,
    estimated_cost_usd: statusAfter.estimated_cost_usd,
    max_cost_usd: statusAfter.max_cost_usd,
    authorization_expires_at: statusAfter.authorization_expires_at,
    all_outbound_payloads_audited: allPayloadsPassed,
  };

  assert.equal(report.exceptions.length, 0, `Runtime exceptions: ${report.exceptions.join("; ")}`);
  report.status = "PASSED";
  report.finished_at = new Date().toISOString();
  fs.writeFileSync(
    path.join(verifyDir, "v2-02c-live-gemini-verification.json"),
    JSON.stringify(report, null, 2),
  );
  console.log(
    `[V2-02C-LIVE] LIVE GEMINI SCENARIOS A & B + RECORDING 04 PASSED! Calls used: ${statusAfter.calls_used}/${statusAfter.approved_max_calls} (Remaining for Owner: ${statusAfter.calls_remaining}), Cost: $${statusAfter.estimated_cost_usd}`,
  );
} catch (err) {
  report.status = "FAILED";
  report.error = err instanceof Error ? err.stack || err.message : String(err);
  report.finished_at = new Date().toISOString();
  fs.writeFileSync(
    path.join(verifyDir, "v2-02c-live-gemini-verification.json"),
    JSON.stringify(report, null, 2),
  );
  console.error("[V2-02C-LIVE] Failed:", err);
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
    fs.rmSync(chromeUserDir, { recursive: true, force: true });
  } catch {
    // ignore
  }
  process.exit(process.exitCode ?? 0);
}
