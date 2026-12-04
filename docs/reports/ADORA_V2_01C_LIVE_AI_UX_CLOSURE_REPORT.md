# ADORA V2-01C — Live AI Activation & Concierge UX Closure Report

- **Verdict:** `ADORA V2-01 — LIVE CONCIERGE READY FOR OWNER ACCEPTANCE`
- **Phase:** ADORA V2-01C (Targeted Closure of V2-01)
- **Branch:** `feature/adora-v2-commercial-product`
- **Accepted Baseline Checkpoint:** `dd44502898a798b9bedba573516993740c1087db` (parent V1 `df8d9dd30a04ea3a08261a68c6e01ce5007c39ba`)
- **Date:** 2026-11-30 (+07:00)

---

## 1. Executive Summary

ADORA V2-01C closes every remaining acceptance gap from V2-01:

1. **Real Live Gemini Conversational Inference Activated & Verified End-to-End:** Browser → Next.js BFF (`/api/customer/concierge?action=stream`) → FastAPI Concierge Orchestrator → Google Gemini API (`google-genai 1.75.0`) → native model-generated function calling (`compose_itinerary`, `modify_itinerary`, `search_destinations`) → grounded ADORA backend execution → incremental SSE streaming (`8–22` real text deltas per live turn) → Live Journey Canvas updates → Saved Journey persistence.
2. **Strict Fail-Closed Budget Ledger & Outbound Payload Audit:** Added cumulative input/output/thinking token accounting, verified per-1M pricing enforcement (fail-closed on unknown models), worst-case pre-call reservation with measured post-call reconciliation, `thought_signature` and `function_call.id` continuity for Gemini 3.x multi-turn tool calling, mixed-turn failure reset (`reset_stream: true`), and pre-flight recursive outbound payload scanning blocking raw source IDs (`osm:*`, `overture:*`, `geonames:*`), precise coordinates, emails, and credentials (`21/21` outbound payload audits passed; raw OSM ID removed from `compose_itinerary`'s `model_signal`).
3. **Calm Editorial UX & Mobile Refinement:** Simplified single-row header (`54px` desktop, compact mobile), intentional `Hội thoại` management drawer (`+ Bắt đầu hội thoại mới`, history switcher, 2-step permanent delete confirmation, AI consent control, collapsed non-prominent diagnostics), compact non-intrusive consent bar that collapses cleanly once granted, calm customer-facing Vietnamese status copy with zero engineering jargon, and dedicated non-overlapping `.v2-scroll-pill-dock`.
4. **Complete Regression Closure & Reviewable Live Evidence:** `519 passed / 0 failed` backend & PostgreSQL/Redis pytest suite, `alembic check` + `audit_schema.py` clean, `73/73` web unit tests, lint/typecheck/production build green, `31/31` legacy DEMO-01–05 + Showcase + CXP-05A + Immutable Travel Pack PDF browser regression assertions passed, `19` multi-viewport screenshots (`360/390/768/1024/1440/1920px`), and `5` genuine decode-verified H.264 live screen recordings packaged under `docs/reports/evidence/V2-01C/`.

---

## 2. Runtime Model Verification, Owner Addendum & Budget Accounting

### 2.1 SDK, Pricing & Model Availability Audit

- **Installed SDK:** `google-genai 1.75.0` (`Part.thought`, `Part.thought_signature`, `FunctionCall.id`, `FunctionResponse.id`, `ThinkingConfig(thinking_level=ThinkingLevel.LOW, include_thoughts=False)`, `usage_metadata.prompt_token_count`, `tool_use_prompt_token_count`, `candidates_token_count`, `thoughts_token_count`).
- **Preferred Model Probe (`gemini-3.8-flash`):** Verified listed via `client.models.get(model="gemini-3.8-flash")` (`1,048,576` input / `65,536` output token limits; verified pricing USD `$0.75 / 1M` input, `$3.75 / 1M` output incl. thinking tokens). Across `7` ledger-accounted live probes over 8 minutes (`17:53:41Z–18:00:53Z`), Google's API returned persistent `HTTP 503 UNAVAILABLE` (`"This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later."`) on `5` calls and queue timeouts on `2` calls (`0` HTTP 200).
- **Zero Silent Substitution & Explicit Owner Addendum:** Per Section 2, no silent substitution occurred. The exact 503 outage was escalated to the Product Owner, who explicitly authorized switching the V2-01C runtime model to **`gemini-3.5-flash-lite`** (`$0.30 / 1M` input, `$2.50 / 1M` output incl. thinking tokens) under the **remaining** V2-01C budget ceilings.
- **Historical & Addendum Ledgers Preserved Outside Git:**
  - Initial approval & 7-probe ledger preserved untouched: `F:\Coding\Adora System Mega Project\v2-01c-live-auth\approval.json` & `ledger.json`
  - Owner addendum approval & live ledger: `F:\Coding\Adora System Mega Project\v2-01c-live-auth\approval-3.5-flash-lite.json` (SHA-256 `a742bf3afa740c1254387b8550f79a8d45bc87dfb26acc5f50cf27b4b5018707`) & `ledger-3.5-flash-lite.json`
  - Prior historical 3-call ledgers were never reset or reused.

### 2.2 Exact Combined Budget & Token Reconciliation

| Metric | Owner Ceiling (V2-01C) | `gemini-3.8-flash` (7 Failed Probes, Worst-Case Retained) | `gemini-3.5-flash-lite` (14 Live Calls, Measured Actuals) | Combined V2-01C Accounted | Remaining for Product Owner Testing |
|---|---:|---:|---:|---:|---:|
| **Provider Calls** | 40 | 7 (`0` HTTP 200; `5` 503; `2` timeout) | 14 (`14/14` HTTP 200) | **21** | **19** |
| **Input Tokens** | 80,000 | 8,504 (retained worst-case) | 41,399 (actual) | **49,903** | **30,097** |
| **Output + Thinking Tokens** | 20,000 | 10,752 (retained worst-case) | 4,122 (`2,897` cand + `1,225` thoughts) | **14,874** | **5,126** |
| **Estimated Cost (USD)** | `$2.000000` | `$0.046698` | `$0.022725` | **`$0.069423`** | **`$1.930577`** |
| **Outbound Payload Audits** | 100% pass | 7 / 7 passed | 14 / 14 passed | **21 / 21 passed** | Enforced fail-closed |
| **Authorization Expiration** | 24 hours | `2026-11-30T17:42:22Z` | `2026-11-30T17:42:22Z` | **Unchanged** | `2026-12-01 00:42:22 +07:00` |

All cumulative ceilings, per-call limits, pricing checks, and outbound payload audits stayed strictly within owner-approved bounds.

---

## 3. Real Live Gemini Conversational Verification Evidence

Full machine-readable browser SSE telemetry and assertions are stored in `docs/reports/evidence/V2-01C/verification/live-browser-verification.json` (`41/41` assertions passed, `0` uncaught exceptions) and `live-ledger-summary.json`.

| Scenario | Viewport | Turn / Prompt | Mode | Streamed Deltas | Native Model-Called Tool(s) | Verified Backend / Canvas Outcome |
|---|---|---|---|---:|---|---|
| **Scenario A (Da Lat Escape)** | Desktop `1440×900` | Turn 1: *"Tôi muốn đi du lịch 3 ngày từ TP.HCM, thích thiên nhiên yên tĩnh."* | `live-ai` | **14** | `compose_itinerary` (`ok`) | Grounded Da Lat 3-day itinerary (6 sourced stops, flight modeled) |
| **Scenario A (Da Lat Escape)** | Desktop `1440×900` | Turn 2: *"Tôi chọn Đà Lạt."* | `live-ai` | **17** | `compose_itinerary` (`ok`) | Live Canvas destination `Đà Lạt`, `3` days, `6` stops, revision `#2` |
| **Scenario A (Multi-turn Update)** | Desktop `1440×900` | Turn 3: *"Đổi sang xe khách và tăng lên 4 ngày."* | `live-ai` | **15** | `modify_itinerary` (`ok`) | Live Canvas updated to `4` days + `coach` transport, revision `#3` |
| **Scenario A (Multi-turn Update)** | Desktop `1440×900` | Turn 4: *"Giảm nhịp độ tham quan và bỏ một hoạt động ngày thứ hai."* | `live-ai` | **15** | `modify_itinerary` (`ok`) | Live Canvas kept `4` days, `Chậm · tối đa 2 điểm/ngày`, Day 2 stop removed, revision `#4` |
| **Persistence & Auth Handoff** | Desktop `1440×900` | Minimize → Resume → Close → Reopen → Synthetic Register/Login → Attach → Confirm Save | *(0 AI calls)* | — | — | Saved Journey persisted (`3e842f1f-d625-4ad3-be07-1e53de60ed7f`), zero credential frames |
| **Scenario B (Unscripted Hanoi Cultural)** | Mobile `390×844` | Turn 1: *"Cuối tháng này hai vợ chồng mình muốn ra Hà Nội chơi 3 ngày từ TP.HCM, thích bảo tàng và kiến trúc phố cổ."* | `live-ai` | **21** | `compose_itinerary` (`ok`) | Mobile Canvas populated `Hà Nội`, `3` days, `9` grounded stops |
| **Scenario B (Mobile Follow-up)** | Mobile `390×844` | Turn 2: *"Tăng lên 4 ngày và chuyển sang nhịp chậm nhé."* | `live-ai` | **22** | `modify_itinerary` (`ok`) | Mobile Canvas updated to `4` days, slow pace, `Hành trình 4N` badge |
| **Scenario C (Unsupported Coverage)** | Desktop `1440×900` | *"Mình muốn lập lịch trình 3 ngày chi tiết đi Phú Quốc."* | `live-ai` | **8** | `search_destinations` (`ok`) | Honest discovery-only explanation; `0` invented itinerary days; grounded Da Lat / Da Nang–Hoi An / Hanoi cards offered |
| **Scenario D (Security & Failure)** | Desktop `1440×900` | Prompt injection, network fault + Retry, 2-step delete confirm, consent-unchecked fallback | `fallback` *(0 AI calls)* | `0` | `security_guard` / local fallback | Blocked locally (`security-guard-blocked`), recoverable Vietnamese retry alert, 2-step delete verified, consent-unchecked stayed local |

---

## 4. Concierge UX Refinement & Before/After Visual Review

Visually audited across `19` screenshots (`360px`, `390px`, `768px`, `1024px`, `1440px`, `1920px`, plus `prefers-reduced-motion: reduce` and standalone `/ai-planner`) and compared directly against V2-01 baseline captures (`docs/reports/evidence/V2-01/screenshots/`):

| UX Area | V2-01 Before | V2-01C After (Verified in Screenshots) |
|---|---|---|
| **Modal Header** | Multi-row bar with status badge, model/jargon labels, conversation select, New, Delete, Minimize, Close all exposed simultaneously | Calm single-row `54px` header (`ADORA · Travel Concierge`, concise status pill, `Hội thoại`, `Thu gọn` on desktop, `Đóng ×`); `0` horizontal overflow at `360px` & `390px` |
| **Status Copy** | Included internal implementation / authorization terminology | Calm customer-facing Vietnamese (`AI Concierge sẵn sàng · Chờ đồng ý`, `AI Concierge đang hoạt động`, mobile `AI sẵn sàng` / `Chờ bật AI`) |
| **Conversation Lifecycle** | Inline select + immediate single-click delete in topbar | Intentional `Quản lý hội thoại` drawer (`+ Bắt đầu hội thoại mới`, history switcher, 2-step `Xoá hội thoại hiện tại` → `Xác nhận xoá vĩnh viễn`, AI consent toggle, collapsed `Thông tin kỹ thuật phiên`) |
| **AI Consent Placement** | Prominent banner permanently occupying chat vertical space | Compact bar directly above composer, unchecked by default, automatically collapses once affirmatively enabled (reclaiming mobile chat height) |
| **Scroll-to-Latest Pill** | Overlaid bottom chat area near text | Dedicated non-overlapping `.v2-scroll-pill-dock` above composer |
| **Auth Handoff Decoupling** | Coupled handoff layout | Decoupled props preserved on `ConciergeJourneyCanvas` ready for future V2-03 standalone `/login` & `/register` |

---

## 5. Complete Regression Closure

| Verification Suite | Scope | Result | Evidence |
|---|---|---|---|
| **Backend Lint & Static Types** | `ruff check` + `mypy services/api/app` (`97` files) | **PASS (0 errors)** | Executed after final provider update |
| **Database Migrations & Schema Audit** | `alembic check` + `scripts/audit_schema.py` | **PASS** (`34` tables, `317` columns, `9` FKs, `12` indexes, `0005_travel_pack`) | `verification/alembic_check.log`, `verification/audit_schema.log` |
| **Full Backend + DB + Redis Pytest** | `pytest services/api/tests -q` | **519 passed, 0 failed** (15 A2 cloud-admin tests skipped as expected) | `verification/pytest_full.log` |
| **Concierge Unit & Safety Tests** | `test_concierge_v2.py` (incl. outbound payload audit, cumulative/thinking budget reconciliation, mixed-turn failure reset) | **11 / 11 passed** | Re-verified post-edit |
| **Web Client & Contract Checks** | `pnpm --filter @adora/api-client build`, `@adora/web typecheck`, `lint`, `test` (`73/73`), `build` | **ALL PASS** | Production Next.js 16.4.6 build verified |
| **Legacy Browser Regression** | Homepage CXP-05A (`landingDeltaPx: 0`), `/ai-planner?mode=smart` (`170/170` discovery, `34` units, VN04 non-pilot block, Hanoi/Da Lat/Da Nang–Hoi An), Saved Journey, `100,000 VND` quote/order/payment (`paid_demo`), Immutable Travel Pack PDF (`152,285` bytes, SHA-256 `88b164b8...60c5`) + byte-identical repeat (`Cache-Control: no-store`), foreign customer `404`, CSRF `403`, `/ai-planner?mode=atelier`, `/ai-planner?mode=reference` | **31 / 31 passed, 0 exceptions** | `verification/full-legacy-regression.json` |
| **Protected Archive Integrity** | `docs/reports/assets/unrestricted-creative.zip` | **UNMODIFIED & UNTRACKED** (`ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`) | Verified pre-commit |

---

## 6. Live Screen Recordings Inventory (All Decode-Verified H.264 MP4)

All 5 recordings were captured live via Chrome DevTools Protocol `Page.startScreencast`, encoded with actual millisecond timestamps into H.264 MP4 (`yuv420p`, `+faststart`), and verified frame-by-frame with `ffmpeg -v error -i <file> -f null -`.

| Recording File | Viewport | Frames | Duration | Size (Bytes) | SHA-256 | Subject |
|---|---|---:|---:|---:|---|---|
| `recordings/01-desktop-live-gemini-conversation.mp4` | `1440×900` | 298 | `00:00:17.54` | 5,112,788 | `84f3ec69cf5c7f7b1ff7b8973da5dc27548d3f2e0bbe55c0d1b104061db5d44d` | Desktop live Gemini streaming, consent collapse, native tool execution, Da Lat Canvas population |
| `recordings/02-mobile-live-gemini-conversation.mp4` | `390×844` | 855 | `00:00:46.71` | 5,854,095 | `b6a1a7f53d59f0331f70e426d5e064d954772d3520d3bef7d47a362c4154525e` | Mobile live Gemini unscripted Hanoi cultural journey, Chat ↔ Canvas tab switching, 4-day slow update, drawer |
| `recordings/03-multi-turn-journey-update-live.mp4` | `1440×900` | 248 | `00:00:16.29` | 5,219,416 | `1c465be751633896cf56f7c3e2f642c65299192ad97088297b341a6e02e34f41` | Multi-turn live updates on same Da Lat conversation (coach + 4 days + slow pace + Day 2 stop removal) |
| `recordings/04-conversation-persistence-auth-handoff.mp4` | `1440×900` | 81 | `00:00:11.08` | 3,972,094 | `b98a7cb88a633afbdbdbbeeb7548de2abf9d01a11ed86b95de65a1b5e8c489dd` | Minimize/resume dock, close/reopen persistence, synthetic attach & Saved Journey handoff (zero credential frames) |
| `recordings/05-concierge-entrance-and-motion.mp4` | `1440×900` | 75 | `00:00:08.17` | 2,569,725 | `ab9cf1dc418ad8fa184f3e168d07c0739871c42d84b2496b5c2c8ce69144ec67` | Homepage trigger → modal entrance → starter chips → drawer → minimize/resume → clean close |

---

## 7. Local Live Demo Runtime & Product Owner Testing Handoff

- **Live Web URL:** `http://127.0.0.1:3129` (Homepage opens the Immersive AI Concierge Modal; direct standalone route at `http://127.0.0.1:3129/ai-planner`)
- **Live API URL:** `http://127.0.0.1:8124` (Status endpoint: `http://127.0.0.1:8124/api/v1/concierge/status`)
- **Runtime Model Active:** `gemini-3.5-flash-lite` (explicit Product Owner addendum approval; `gemini-3.8-flash` 503 outage documented above)
- **Remaining Owner Budget:** **19 / 40 calls**, **30,097 input tokens**, **5,126 output tokens (incl. thinking)**, **`$1.930577` USD** remaining until **`2026-11-30T17:42:22Z`** (`2026-12-01 00:42:22 +07:00`)
- **Database & Redis:** Disposable local Docker runtime `F:\Coding\Adora System Mega Project\v2-01c-runtime-20261130` (`adora-backend-pg-7aaafe626c` on `127.0.0.1:55454`, `adora-backend-redis-7aaafe626c` on `127.0.0.1:56401`; zero cloud/production access)
- **Quick Owner Verification Check:**
  - Status check: `Invoke-RestMethod http://127.0.0.1:8124/api/v1/concierge/status | ConvertTo-Json`
  - Stop disposable containers when done: `docker stop adora-backend-pg-7aaafe626c adora-backend-redis-7aaafe626c`

---

## 8. Evidence Package & Git Closure

- **Evidence Folder:** `F:\Coding\Adora System Mega Project\adora-system\docs\reports\evidence\V2-01C` (untracked via narrow `.gitignore` rule; `docs/reports/evidence/V2-01/` preserved untouched)
- **Review Package ZIP:** `F:\Coding\Adora System Mega Project\adora-system\docs\reports\evidence\V2-01C\ADORA_V2_01C_REVIEW_PACKAGE.zip`
- **Local Commit:** Single verified local commit on `feature/adora-v2-commercial-product` with subject `fix(v2): activate live concierge and close UX acceptance gaps` (no push, merge, reset, or amend).
