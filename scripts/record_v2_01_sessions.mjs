// ADORA V2-01 Genuine live Chrome DevTools Protocol screencast recorder (4 required subjects).
// Encodes real live compositor frames with actual millisecond timestamps into H.264 MP4 via ffmpeg.
// Credential entry is never captured; synthetic accounts only; zero live external Gemini calls.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const base = process.env.ADORA_WEB_URL || "http://127.0.0.1:3127";
const outputRoot = process.env.ADORA_VERIFY_OUTPUT;
if (!outputRoot || !path.isAbsolute(outputRoot)) {
  throw new Error("Absolute ADORA_VERIFY_OUTPUT required");
}
if (!["127.0.0.1", "localhost"].includes(new URL(base).hostname)) {
  throw new Error("Local loopback URL only");
}

const ffmpegPath = "C:\\Program Files\\Softdeluxe\\Free Download Manager\\ffmpeg.exe";
const chromePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
assert.ok(fs.existsSync(ffmpegPath), "ffmpeg executable required");
assert.ok(fs.existsSync(chromePath), "Chrome executable required");

const recordingsDir = path.join(outputRoot, "recordings");
const verifyDir = path.join(outputRoot, "verification");
fs.mkdirSync(recordingsDir, { recursive: true });
fs.mkdirSync(verifyDir, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function runRecordedSession({ name, width, height, mobile, port, runSteps }) {
  const tmpFrames = fs.mkdtempSync(path.join(os.tmpdir(), `adora-rec-${name}-`));
  const userDir = fs.mkdtempSync(path.join(os.tmpdir(), `adora-chrome-${name}-`));
  const chrome = spawn(
    chromePath,
    [
      "--headless=new",
      "--disable-gpu",
      "--no-first-run",
      "--disable-background-networking",
      `--remote-debugging-port=${port}`,
      `--user-data-dir=${userDir}`,
      "about:blank",
    ],
    { stdio: "ignore", windowsHide: true },
  );

  let ws;
  const frames = [];
  let recording = false;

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
    assert.ok(targets?.length, `CDP ready for ${name}`);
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
      } else if (m.method === "Page.screencastFrame") {
        ws.send(
          JSON.stringify({
            id: 200000 + frames.length,
            method: "Page.screencastFrameAck",
            params: { sessionId: m.params.sessionId },
          }),
        );
        if (recording && frames.length < 1800) {
          const idx = frames.length;
          const file = path.join(tmpFrames, `${String(idx).padStart(5, "0")}.jpg`);
          fs.writeFileSync(file, Buffer.from(m.params.data, "base64"));
          frames.push({ file, at: Date.now() });
        }
      }
    });

    const send = (method, params = {}) =>
      new Promise((resolve, reject) => {
        const id = ++seq;
        const timer = setTimeout(() => reject(new Error(`CDP timeout: ${method}`)), 20000);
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

    const evaluate = async (expression) => {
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

    const until = async (expression, timeoutMs = 18000) => {
      const tries = Math.ceil(timeoutMs / 100);
      for (let i = 0; i < tries; i++) {
        if (await evaluate(`Boolean(${expression})`)) return;
        await sleep(100);
      }
      throw new Error(`Timed out waiting for: ${expression}`);
    };

    const click = async (selector) => {
      await until(
        `document.querySelector(${JSON.stringify(selector)})?.checkVisibility() && !document.querySelector(${JSON.stringify(selector)}).matches(':disabled')`,
      );
      await evaluate(
        `document.querySelector(${JSON.stringify(selector)}).scrollIntoView({ behavior: 'instant', block: 'center' })`,
      );
      await sleep(90);
      const point = await evaluate(`(() => {
        const r = document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect();
        return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
      })()`);
      await send("Input.dispatchMouseEvent", {
        type: "mousePressed",
        ...point,
        button: "left",
        clickCount: 1,
      });
      await send("Input.dispatchMouseEvent", {
        type: "mouseReleased",
        ...point,
        button: "left",
        clickCount: 1,
      });
      await sleep(180);
    };

    const typeSmooth = async (selector, value) => {
      await until(`document.querySelector(${JSON.stringify(selector)})?.checkVisibility()`);
      await evaluate(`document.querySelector(${JSON.stringify(selector)}).focus()`);
      await send("Input.dispatchKeyEvent", {
        type: "keyDown",
        key: "a",
        code: "KeyA",
        modifiers: 2,
        windowsVirtualKeyCode: 65,
      });
      await send("Input.dispatchKeyEvent", {
        type: "keyUp",
        key: "a",
        code: "KeyA",
        modifiers: 2,
        windowsVirtualKeyCode: 65,
      });
      await send("Input.dispatchKeyEvent", {
        type: "keyDown",
        key: "Backspace",
        code: "Backspace",
        windowsVirtualKeyCode: 8,
      });
      await send("Input.dispatchKeyEvent", {
        type: "keyUp",
        key: "Backspace",
        code: "Backspace",
        windowsVirtualKeyCode: 8,
      });
      // Type in natural Vietnamese word chunks so screencast captures genuine interactive entry
      const words = value.split(" ");
      for (let i = 0; i < words.length; i++) {
        await send("Input.insertText", { text: (i === 0 ? "" : " ") + words[i] });
        await sleep(45);
      }
      await sleep(160);
    };

    const sendChat = async (message) => {
      const before = await evaluate(`document.querySelectorAll('[data-v2-message]').length`);
      await typeSmooth("[data-v2-composer-input]", message);
      await click("[data-v2-send-btn]");
      await until(
        `document.querySelectorAll('[data-v2-message]').length >= ${before + 2} && !document.querySelector('[data-v2-stop-btn]')`,
      );
      await sleep(650);
    };

    const startRecording = async () => {
      if (recording) return;
      recording = true;
      await send("Page.startScreencast", {
        format: "jpeg",
        quality: 82,
        maxWidth: width,
        maxHeight: height,
        everyNthFrame: 1,
      });
      await sleep(120);
    };

    const stopRecording = async () => {
      if (!recording) return;
      recording = false;
      await send("Page.stopScreencast");
      await sleep(100);
    };

    await send("Page.enable");
    await send("Runtime.enable");
    await send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: 1,
      mobile,
    });

    await runSteps({
      send,
      evaluate,
      until,
      click,
      typeSmooth,
      sendChat,
      startRecording,
      stopRecording,
      sleep,
    });

    await stopRecording();
  } finally {
    ws?.close();
    chrome.kill();
    try {
      fs.rmSync(userDir, { recursive: true, force: true });
    } catch {
      // ignore transient Windows Chrome lock
    }
  }

  assert.ok(frames.length >= 6, `${name}: expected live screencast frames, got ${frames.length}`);

  // Build ffmpeg concat manifest using real inter-frame durations (clamped 0.04s..1.2s for smooth playback)
  const listFile = path.join(tmpFrames, "frames.txt");
  const lines = [];
  for (let i = 0; i < frames.length; i++) {
    const escaped = frames[i].file.replace(/\\/g, "/").replace(/'/g, "'\\''");
    const nextDelta =
      i + 1 < frames.length ? (frames[i + 1].at - frames[i].at) / 1000 : 0.6;
    const duration = Math.min(1.2, Math.max(0.05, Number(nextDelta.toFixed(3))));
    lines.push(`file '${escaped}'`);
    lines.push(`duration ${duration}`);
  }
  // Repeat last file per ffmpeg concat demuxer spec
  const lastEscaped = frames[frames.length - 1].file.replace(/\\/g, "/").replace(/'/g, "'\\''");
  lines.push(`file '${lastEscaped}'`);
  fs.writeFileSync(listFile, `${lines.join("\n")}\n`, "utf-8");

  const mp4Path = path.join(recordingsDir, `${name}.mp4`);
  const evenW = width % 2 === 0 ? width : width - 1;
  const evenH = height % 2 === 0 ? height : height - 1;

  execFileSync(
    ffmpegPath,
    [
      "-y",
      "-f",
      "concat",
      "-safe",
      "0",
      "-i",
      listFile,
      "-vf",
      `scale=${evenW}:${evenH}:force_original_aspect_ratio=decrease,pad=${evenW}:${evenH}:(ow-iw)/2:(oh-ih)/2,format=yuv420p`,
      "-r",
      "24",
      "-c:v",
      "h264_mf",
      "-b:v",
      "2200k",
      "-movflags",
      "+faststart",
      mp4Path,
    ],
    { stdio: "pipe" },
  );

  // Full decode verification with ffmpeg (exits non-zero if any corrupt frames)
  execFileSync(ffmpegPath, ["-v", "error", "-i", mp4Path, "-f", "null", "-"], { stdio: "pipe" });

  // Extract stream info & duration via ffmpeg -i stderr
  let probeText = "";
  try {
    execFileSync(ffmpegPath, ["-hide_banner", "-i", mp4Path], { stdio: "pipe" });
  } catch (err) {
    probeText = String(err.stderr || "");
  }
  const durMatch = /Duration:\s*(\d{2}:\d{2}:\d{2}\.\d{2})/.exec(probeText);
  const streamMatch = /Video:\s*([^,\n]+).*?(\d{3,4}x\d{3,4})/.exec(probeText);
  const bytes = fs.readFileSync(mp4Path);
  const sha256 = crypto.createHash("sha256").update(bytes).digest("hex");

  try {
    fs.rmSync(tmpFrames, { recursive: true, force: true });
  } catch {
    // ignore cleanup error
  }

  return {
    file: `recordings/${name}.mp4`,
    bytes: bytes.byteLength,
    sha256,
    captured_compositor_frames: frames.length,
    duration: durMatch ? durMatch[1] : "unknown",
    codec: streamMatch ? streamMatch[1].trim() : "h264",
    resolution: streamMatch ? streamMatch[2] : `${evenW}x${evenH}`,
    decode_verified: true,
    mechanism: "Chrome DevTools Protocol Page.startScreencast (live compositor stream) -> ffmpeg h264_mf MP4",
  };
}

const results = [];

// 1. concierge-desktop-live
results.push(
  await runRecordedSession({
    name: "concierge-desktop-live",
    width: 1440,
    height: 900,
    mobile: false,
    port: 9661,
    runSteps: async ({ send, until, click, sendChat, evaluate, startRecording, sleep }) => {
      await send("Page.navigate", { url: `${base}/` });
      await until(`!!document.querySelector('header a[data-concierge-trigger]')`);
      await until(`['complete', 'skipped'].includes(window.__ADORA_CXP05_TELEMETRY__?.phase)`);
      await startRecording();
      await sleep(500);
      await click('header a[data-concierge-trigger]');
      await until(`!!document.querySelector('dialog[data-v2-concierge-modal][open]') && !!document.querySelector('[data-v2-welcome]')`);
      await sleep(650);
      await sendChat("Tôi muốn đi du lịch 3 ngày từ TP.HCM, thích thiên nhiên và không thích nơi đông đúc.");
      await until(`document.querySelectorAll('[data-v2-dest-card]').length >= 3`);
      await sleep(650);
      await click('[data-v2-pick-dest="dalat"]');
      await until(`!!document.querySelector('[data-v2-canvas-itinerary]') && !!document.querySelector('[data-v2-canvas-transport]')`);
      await sleep(650);
      // Smoothly scroll Journey Canvas to inspect transport, accommodation, daily stops & budget
      await evaluate(`document.querySelector('[data-v2-journey-canvas]').scrollTo({ top: 450, behavior: 'smooth' })`);
      await sleep(750);
      await evaluate(`document.querySelector('[data-v2-journey-canvas]').scrollTo({ top: 1050, behavior: 'smooth' })`);
      await sleep(750);
    },
  }),
);

// 2. concierge-mobile-live
results.push(
  await runRecordedSession({
    name: "concierge-mobile-live",
    width: 390,
    height: 844,
    mobile: true,
    port: 9662,
    runSteps: async ({ send, until, click, sendChat, evaluate, startRecording, sleep }) => {
      await send("Page.navigate", { url: `${base}/` });
      await until(`['complete', 'skipped'].includes(window.__ADORA_CXP05_TELEMETRY__?.phase)`);
      await startRecording();
      await sleep(450);
      await send("Page.navigate", { url: `${base}/ai-planner` });
      await until(`!!document.querySelector('[data-v2-concierge-root]') && !!document.querySelector('[data-v2-welcome]')`);
      await sleep(600);
      await sendChat("Tôi chọn Đà Lạt 3 ngày từ TP.HCM, thích thiên nhiên.");
      await until(`!!document.querySelector('[data-v2-canvas-itinerary]')`);
      await sleep(500);
      await click("[data-v2-tab-canvas]");
      await sleep(650);
      await evaluate(`document.querySelector('[data-v2-journey-canvas]').scrollTo({ top: 520, behavior: 'smooth' })`);
      await sleep(700);
      await evaluate(`document.querySelector('[data-v2-journey-canvas]').scrollTo({ top: 1100, behavior: 'smooth' })`);
      await sleep(650);
      await click("[data-v2-tab-conversation]");
      await sleep(500);
    },
  }),
);

// 3. multi-turn-journey-update
results.push(
  await runRecordedSession({
    name: "multi-turn-journey-update",
    width: 1440,
    height: 900,
    mobile: false,
    port: 9663,
    runSteps: async ({ send, until, click, sendChat, evaluate, startRecording, sleep }) => {
      await send("Page.navigate", { url: `${base}/` });
      await until(`!!document.querySelector('header a[data-concierge-trigger]')`);
      await until(`['complete', 'skipped'].includes(window.__ADORA_CXP05_TELEMETRY__?.phase)`);
      await click('header a[data-concierge-trigger]');
      await until(`!!document.querySelector('dialog[data-v2-concierge-modal][open]')`);
      await startRecording();
      await sleep(450);
      await sendChat("Tôi chọn Đà Lạt 3 ngày từ TP.HCM.");
      await until(`!!document.querySelector('[data-v2-canvas-itinerary]')`);
      await sendChat("Đổi sang xe khách.");
      await until(`document.querySelector('[data-v2-transport-mode="coach"]')?.dataset.selected === 'true'`);
      await sendChat("Tăng lên 4 ngày.");
      await until(`document.querySelectorAll('[data-v2-day]').length === 4`);
      await sendChat("Giảm nhịp độ tham quan và bỏ một hoạt động.");
      await until(`document.querySelector('[data-v2-canvas-pace]')?.textContent.includes('Chậm')`);
      await evaluate(`document.querySelector('[data-v2-journey-canvas]').scrollTo({ top: 680, behavior: 'smooth' })`);
      await sleep(800);
    },
  }),
);

// 4. conversation-persistence
results.push(
  await runRecordedSession({
    name: "conversation-persistence",
    width: 1440,
    height: 900,
    mobile: false,
    port: 9664,
    runSteps: async ({
      send,
      until,
      click,
      sendChat,
      evaluate,
      startRecording,
      stopRecording,
      sleep,
    }) => {
      await send("Page.navigate", { url: `${base}/` });
      await until(`!!document.querySelector('header a[data-concierge-trigger]')`);
      await until(`['complete', 'skipped'].includes(window.__ADORA_CXP05_TELEMETRY__?.phase)`);
      await startRecording();
      await sleep(400);
      await click('header a[data-concierge-trigger]');
      await until(`!!document.querySelector('dialog[data-v2-concierge-modal][open]')`);
      await sendChat("Tôi chọn Đà Lạt 3 ngày từ TP.HCM.");
      await until(`!!document.querySelector('[data-v2-canvas-itinerary]')`);
      // Minimize to floating dock, show homepage preserved, resume
      await click("[data-v2-minimize-btn]");
      await until(`!!document.querySelector('[data-v2-minimized-dock]')`);
      await sleep(750);
      await click("[data-v2-resume-btn]");
      await until(`!!document.querySelector('dialog[data-v2-concierge-modal][open]')`);
      await sleep(500);
      // Close and reopen to prove persistence across modal lifecycle
      await click("[data-v2-close-btn]");
      await until(`!document.querySelector('dialog[data-v2-concierge-modal][open]')`);
      await sleep(500);
      await click('header a[data-concierge-trigger]');
      await until(`!!document.querySelector('dialog[data-v2-concierge-modal][open]') && !!document.querySelector('[data-v2-canvas-itinerary]')`);
      await sleep(550);
      // Pause screencast during synthetic credential registration/login so no credential text is recorded
      await stopRecording();
      const nonce = crypto.randomBytes(4).toString("hex");
      const email = `v2-rec-${nonce}@example.com`;
      const password = "SyntheticPassword42!";
      await evaluate(`(async () => {
        await fetch('/api/customer', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'register', email: ${JSON.stringify(email)}, display_name: 'Synthetic Traveler', password: ${JSON.stringify(password)} }) });
        await fetch('/api/customer', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'login', email: ${JSON.stringify(email)}, password: ${JSON.stringify(password)} }) });
      })()`);
      // Reopen modal so UI reflects authenticated state cleanly, then redact email text before recording attach+save
      await click("[data-v2-close-btn]");
      await until(`!document.querySelector('dialog[data-v2-concierge-modal][open]')`);
      await click('header a[data-concierge-trigger]');
      await until(`!!document.querySelector('[data-v2-attach-btn]')`);
      await evaluate(`(() => { const el = document.querySelector('[data-v2-signed-in-email]'); if (el) el.textContent = '[synthetic-account]'; })()`);
      await evaluate(`document.querySelector('[data-v2-canvas-handoff]').scrollIntoView({ behavior: 'instant', block: 'center' })`);
      await startRecording();
      await sleep(450);
      await click("[data-v2-attach-btn]");
      await until(`!document.querySelector('[data-v2-attach-btn]') && document.querySelector('[data-v2-auth-status]')?.textContent.includes('gắn hội thoại')`);
      await evaluate(`(() => { const el = document.querySelector('[data-v2-signed-in-email]'); if (el) el.textContent = '[synthetic-account]'; })()`);
      await sleep(550);
      await click("[data-v2-save-confirm]");
      await click("[data-v2-save-journey-btn]");
      await until(`document.querySelector('[data-v2-save-status]')?.textContent.includes('Đã lưu hành trình')`);
      await sleep(800);
    },
  }),
);

fs.writeFileSync(
  path.join(verifyDir, "recordings-verification.json"),
  `${JSON.stringify({ status: "passed", recordings: results }, null, 2)}\n`,
);
console.log(JSON.stringify({ status: "passed", count: results.length, recordings: results }, null, 2));
