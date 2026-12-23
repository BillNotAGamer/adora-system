# ADORA V2-02 — Premium Journey Experience Acceptance Report

- **Phase:** ADORA V2-02 — Premium Journey Experience (Destination Discovery · Personal Journey Workspace · Transport · Accommodation · Budget · Dedicated Checkout)
- **Date:** 2026-11-30
- **Branch:** `feature/adora-v2-commercial-product`
- **Parent Baseline Commit:** `e19d2a75945c4d56dc8f763346921b3d3ce2b281` (`fix(v2): activate live concierge and close UX acceptance gaps`)
- **Accepted V1 Baseline:** `df8d9dd30a04ea3a08261a68c6e01ce5007c39ba`
- **Protected Archive:** `docs/reports/assets/unrestricted-creative.zip` — Verified unmodified & untracked (SHA-256: `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`)

---

## 1. Executive Summary & Acceptance Verdict

**Verdict:** `ADORA V2-02 — PREMIUM JOURNEY EXPERIENCE READY FOR OWNER ACCEPTANCE`

ADORA V2-02 replaces the owner-rejected legacy form-based Smart Planner workflow with a cohesive, commercial-grade luxury editorial travel product connected bidirectionally to the accepted V2-01 / V2-01C AI Travel Concierge:

1. **National Editorial Destination Discovery (`/destinations` & `/destinations/[slug]`):** Surfaces all **170 verified geographic entries** across **34 administrative units** with a versioned, non-destructive editorial overlay (`adora-v2-02-editorial-overlay-v1`) that preserves exact source names, distinguishes **3 full-planning pilot collections** (Đà Lạt, Hà Nội, Đà Nẵng – Hội An) from **155 GeoNames discovery-only references** (`44` settlement anchors vs. `126` attractions), uses bespoke topographic/architectural vector art rather than mislabeled photography for non-Da Lat cities, and strictly blocks fabricated itineraries for non-pilot destinations.
2. **Interactive Personal Journey Workspace (`/journey` & `/journey/[id]`):** A 5-tab editorial travel dossier (`Tổng quan`, `Lịch trình`, `Di chuyển`, `Lưu trú`, `Ngân sách`) backed by server-validated mutations (`POST /api/v1/concierge/conversations/{id}/workspace`) with optimistic concurrency (`expected_revision` → HTTP `409 Conflict` recovery), grounded activity removal / in-place replacement from eligible alternatives / feasible day reordering, modeled transport comparison (`ADORA Sky Study` / `ADORA Road Study`), honest regional accommodation-area guidance (never fabricated hotel names or room rates), transparent 6-category budget breakdown (unknown categories shown as `Chưa biết`, never `0 đ`; `100.000 đ` ADORA demo service fee strictly separated), and a verified-coordinate straight-line `SchematicRouteMap` with a non-overlapping numbered legend.
3. **True Bidirectional Concierge–Workspace Sync:** Edits made in the Personal Journey Workspace increment conversation `revision`, persist to PostgreSQL, broadcast via `ConciergeProvider` (`syncVersion`), and inject into `active_workspace_summary` for subsequent AI turns. Launching **“Tinh chỉnh cùng AI”** from the Workspace opens the exact same conversation in the Concierge Modal, while **“Mở Không gian Hành trình →”** from the Concierge Canvas transitions straight into `/journey/[id]`.
4. **Mandatory AI Response Quality Fixes:**
   - **Safe React AST Markdown Rendering (`<SafeMarkdown />`):** Pure React renderer with zero `dangerouslySetInnerHTML`, eliminating raw `###` / `**` / `*` tokens while rejecting `javascript:`, `data:`, and protocol-relative URLs.
   - **Conversational Brevity & Grounded Narrative Reconciliation (`narrative_guard.py`):** Prevents verbose itinerary dumps in chat and detects/reconciles contradictory VND figures, unverified hotel/ticket price claims, day-count mismatches, transport-mode mismatches, or fabricated itineraries for unsupported destinations.
   - **Server-Authoritative Vietnamese Date Resolution (`dates.py`):** Resolves explicit and definite relative dates (`hôm nay`, `ngày mai`, `ngày kia`, `cuối tuần này`, `cuối tuần sau`) in `ZoneInfo("Asia/Ho_Chi_Minh")`, requests explicit clarification on ambiguous ranges (`cuối tháng sau`, `tháng sau`, `cuối tháng này` when multi-day) and conflicting dates, and formats dates unambiguously in Vietnamese (`Thứ Ba, 01/12/2026`).
5. **Dedicated Checkout & Immutable Travel Dossier (`/checkout`, `/checkout/[orderId]`, `/checkout/[orderId]/complete`):** 4-stage commercial flow built cleanly on the accepted DEMO-04 / DEMO-05 commerce and Travel Pack backend — server-authoritative signed `100.000 đ` quote, idempotent order creation, simulated payment supporting both `declined` (failure → retry) and `success` (`paid_demo`), verified-owner immutable Travel Dossier PDF & demo receipt downloads with byte-identical SHA-256 repeat verification, and V2-03-compatible decoupled auth handoff (`sanitizeReturnPath`).

---

## 2. Live Gemini Provider Governance & Boundary Honesty

Per V2-02 Section 13:
- **Zero new external Gemini budget was requested, authorized, or spent during V2-02.**
- The accepted V2-01C live Gemini authorization ledgers (`F:\Coding\Adora System Mega Project\v2-01c-live-auth\*`) were **not touched, reset, renewed, or repurposed**.
- All V2-02 backend tests, local runtime execution (`http://127.0.0.1:8126` / `http://127.0.0.1:3131`), browser E2E scenarios, legacy regressions, and all 7 live CDP recordings were executed strictly in **non-Gemini deterministic mode** (`ADORA_GEMINI_ENABLED=false`, `ADORA_CONCIERGE_AI_ENABLED=false`), paired with unit/integration verification of the updated Gemini system prompt, date-resolution context injection, `active_workspace_summary` payload sync, and narrative reconciliation guard.
- Live Gemini provider inference remains verified as of accepted V2-01C (`e19d2a75945c4d56dc8f763346921b3d3ce2b281`); any future live-provider test against the updated V2-02 prompt instructions requires a separate explicit Product Owner budget authorization.

---

## 3. Architecture & Contract Changes

### 3.1 Backend (`services/api`) — Zero New Database Migrations
All V2-02 backend capabilities live cleanly inside `services/api/app/modules/concierge/` using the existing PostgreSQL/PostGIS schema (`0005_travel_pack`) and untouched historical baseline pins:
- `services/api/app/modules/concierge/dates.py` — `ZoneInfo("Asia/Ho_Chi_Minh")` Vietnamese date resolver & unambiguous Vietnamese display formatter.
- `services/api/app/modules/concierge/narrative_guard.py` — Server-side narrative-vs-canvas consistency validator and grounded reconciler.
- `services/api/app/modules/concierge/editorial_catalog.py` — Versioned editorial overlay (`adora-v2-02-editorial-overlay-v1`) over the 170-entry / 34-province national discovery catalog without mutating `data/demo05/*.json` or `demo_planning/editorial.py`.
- `services/api/app/modules/concierge/workspace.py` — Server-authoritative interactive Workspace mutation engine (cluster init/switch, origin, date, days 2–7, travelers, pace, budget, transport selection, mobility, stop removal, grounded replacement, feasible day reorder with receipt regeneration) and eligible alternatives query.
- `services/api/app/modules/concierge/router.py` & `schemas.py` — Added:
  - `GET /api/v1/concierge/destinations`
  - `GET /api/v1/concierge/destinations/{slug}`
  - `GET /api/v1/concierge/conversations/{id}/alternatives`
  - `POST /api/v1/concierge/conversations/{id}/workspace` (enforcing `expected_revision` → HTTP `409 Conflict`, invalid activity/infeasible reorder → HTTP `422 Unprocessable Entity`, foreign access → HTTP `404 Not Found`).
- `services/api/app/modules/concierge/provider.py` & `orchestrator.py` — Concise conversational system instruction, `server_reference_date_vn` + `date_resolution` + `active_workspace_summary` injection, and narrative guard integration.
- `packages/api-client/src/schema.d.ts` — Regenerated via `pnpm api:generate` and built via `pnpm --filter @adora/api-client build`.

### 3.2 Frontend (`apps/web`)
- `apps/web/src/lib/safe-markdown-parser.ts`, `safe-markdown.tsx`, `safe-markdown.test.ts` — Pure React AST Markdown renderer + `sanitizeReturnPath` helper.
- `apps/web/src/app/api/customer/concierge/route.ts` — Proxies all 4 new V2-02 endpoints, forwards safe 409/422 detail strings, and upgrades the HttpOnly `adora_concierge_guest` cookie to a bounded per-conversation token bag (up to 8 anonymous drafts) so anonymous travelers can freely inspect multiple destination workspaces without losing access to earlier drafts.
- `apps/web/src/components/journey/v2-journey.css` & `editorial-destination-art.tsx` — Editorial design system (warm paper `#f9f6f0`, obsidian `#0d1613`, deep forest `#152b24`, antique gold `#b89456`, `--font-display` Vietnamese serif typography), bespoke vector destination art for non-photo destinations, and `SchematicRouteMap` with numbered pins + non-overlapping coordinate legend.
- `apps/web/src/components/discovery/national-destination-discovery.tsx`, `editorial-destination-detail.tsx`, `apps/web/src/app/destinations/page.tsx`, `apps/web/src/app/destinations/[slug]/page.tsx`.
- `apps/web/src/components/journey/personal-journey-workspace.tsx`, `auth-handoff-card.tsx`, `apps/web/src/app/journey/page.tsx`, `apps/web/src/app/journey/[id]/page.tsx`.
- `apps/web/src/app/checkout/page.tsx`, `apps/web/src/app/checkout/[orderId]/page.tsx`, `apps/web/src/app/checkout/[orderId]/complete/page.tsx`.
- `apps/web/src/components/concierge/concierge-provider.tsx`, `live-concierge-experience.tsx`, `concierge-journey-canvas.tsx`, `apps/web/src/app/providers.tsx`, `apps/web/src/components/layout/site-header.tsx` — Bidirectional sync bus, `Mở Không gian Hành trình →` CTA, `Hành trình` top navigation item, and Next.js 16 `cacheComponents`-compatible `<Suspense>` boundaries.

---

## 4. Verification & Test Results

### 4.1 Static Checks, Schema Audit & Automated Tests
| Gate | Command / Scope | Result |
|---|---|---|
| Backend Lint | `ruff check services/api/app services/api/tests services/api/scripts` | **PASS** (0 errors) |
| Backend Typecheck | `mypy services/api/app` | **PASS** (0 issues across 101 source files) |
| Alembic Migration Check | `alembic check` against disposable V2-02 PostgreSQL | **PASS** (`No new upgrade operations detected`) |
| Schema Audit | `python scripts/audit_schema.py` | **PASS** (`34 tables, 317 columns, 9 critical composite FKs, 12 critical indexes, revision 0005_travel_pack`) |
| Backend Full Pytest Suite | `pytest services/api/tests -q --tb=short` (disposable PG+Redis, non-Gemini) | **PASS** (**525 passed**, 15 skipped A2-admin-only, 0 failed) |
| API Contract Generation | `pnpm api:generate` & `pnpm --filter @adora/api-client build` | **PASS** |
| Web Typecheck | `pnpm --filter @adora/web typecheck` | **PASS** (0 errors) |
| Web ESLint | `pnpm --filter @adora/web lint` | **PASS** (0 errors; 16 pre-existing legacy `<img>` warnings only) |
| Web Unit Tests | `pnpm --filter @adora/web test` | **PASS** (**76/76 passed**, including SafeMarkdown & `sanitizeReturnPath`) |
| Web Production Build | `pnpm --filter @adora/web build` (Next.js 16.4.6 Turbopack + `cacheComponents`) | **PASS** (30/30 routes compiled & optimized) |

### 4.2 End-to-End Live Browser Verification (Scenarios A–G) & Legacy Regressions
Executed against production Next.js (`http://127.0.0.1:3131`) + FastAPI (`http://127.0.0.1:8126`) backed by fresh attested disposable PostgreSQL/PostGIS + Redis (`adora_pe01_backend_02a46b79a5`), zero runtime exceptions (`exceptions: []`):

- **Scenario A (Concierge → Workspace):** Homepage → Concierge Modal → Da Lat 4-day natural-language request → `Mở Không gian Hành trình →` → `/journey/[id]` loads Da Lat 4-day dossier, schematic route map, revision `#1`. **PASSED.**
- **Scenario B (Interactive Refinement + Sync + Concurrency):** Reorder stop (`#1 → #2`), replace stop with eligible alternative (`#2 → #3`), remove stop (`#3 → #4`), switch transport to `coach`, inspect Accommodation & Budget tabs (unknown items = `Chưa biết`, never `0 đ`; `100.000 đ` ADORA demo fee strictly separated), launch `Tinh chỉnh cùng AI` confirming exact conversation sync, and verify stale `expected_revision: 0` returns HTTP `409 Conflict`. **PASSED.**
- **Scenario C (Destination Discovery 170/34):** Verified `170` entries, `34` provinces, `44` settlement anchors vs `126` attractions, Hang Sơn Đoòng (`gn-10281266`) editorial refinement & discovery-only itinerary block, and Hà Nội (`/destinations/ha-noi`) bespoke SVG composition with zero mislabeled Da Lat photography. **PASSED.**
- **Scenario D (Hanoi & Da Nang–Hoi An Workspaces):** Verified `/journey?destination=hanoi` and `/journey?destination=danang-hoian` initialize, compose grounded itineraries, and display regional guidance honestly. **PASSED.**
- **Scenario E (Full Commercial Lifecycle → Travel Dossier PDF):** Synthetic registration → login (screencast paused & email redacted) → attach anonymous draft → save journey → `/checkout?journey=...` signed `100.000 đ` quote → create order → `/checkout/[orderId]` `declined` payment simulation + failure banner + retry → `success` (`paid_demo`) → `/checkout/[orderId]/complete` → immutable Travel Dossier PDF download (`150,105` bytes, valid `%PDF-`) with byte-identical repeat download SHA-256 (`a2ee90731cf59636c3cb9997909046e998e337d2aecae66988f66ab1105c6c11`) matching client verification display. **PASSED.**
- **Scenario F (Error & Security):** Invalid activity ID → HTTP `422`; foreign Customer B read/mutate on Customer A's conversation, workspace, and Travel Dossier PDF → HTTP `404`; cross-origin POST → HTTP `403`. **PASSED.**
- **Scenario G (Vietnamese Date & Markdown Consistency):** Ambiguous range `"Cuối tháng sau..."` triggers concrete Vietnamese date clarification instead of guessing; `"Khởi hành ngày mai..."` resolves deterministically to `Thứ Ba, 01/12/2026`; `<SafeMarkdown />` renders headings/lists/bold cleanly with zero raw `###` or `**` markers. **PASSED.**
- **Legacy Regressions:**
  - `scripts/verify_v2_01c_legacy_regression.mjs`: **PASSED (31 assertions)** — Homepage CXP-05A, DEMO-01..05 Smart Planner, Travel Pack PDF repeat hash, CSRF 403, Legacy Atelier intact.
  - `scripts/verify_v2_01_concierge.mjs`: **PASSED (29 assertions, 19 screenshots, 0 exceptions)** — V2-01 Concierge flows intact.

### 4.3 Visual Review Findings & Fixes Applied
Actual visual inspection of captured desktop (`1440px`) and mobile (`390px`) screenshots surfaced **3 real visual defects** and **2 functional E2E UX bugs**, all fixed and re-verified before final evidence capture:
1. **Vietnamese Serif Diacritics (`v2-journey.css`):** `.v2j-serif` referenced `--font-editorial` instead of the app's loaded `--font-display`, causing broken Vietnamese double diacritics (`ồ`, `ế`, `ắ`). Fixed to `font-family: var(--font-display), Georgia, serif;` and re-verified crisp rendering across Workspace, Discovery, and Checkout.
2. **Clustered Hanoi Map Labels (`editorial-destination-art.tsx`):** Tightly spaced Old Quarter points overlapped inline SVG labels. Replaced inline SVG text with clean numbered pins + a 2-column numbered coordinate legend underneath the SVG; re-verified zero overlap on `10-destination-detail-hanoi-pilot.png`.
3. **Mobile `360px`/`390px` Grid Symmetry (`v2-journey.css`):** `.v2j-metrics-grid` (2 columns on `<768px`) and `.v2j-ws-body` (`1fr` without `minmax(0, 1fr)` / `min-width: 0`) clipped narrow mobile metric edges. Fixed to single-column metrics below `540px` and `minmax(0, 1fr)` + `min-width: 0`; re-verified symmetric mobile framing with **0px horizontal overflow across all 19 viewport checks (`360 / 390 / 768 / 1024 / 1440 / 1920px` + `prefers-reduced-motion`)**.
4. **Multi-Draft Anonymous Cookie Isolation (`api/customer/concierge/route.ts`):** Creating a second anonymous workspace previously overwrote the single `adora_concierge_guest` cookie. Upgraded to a bounded per-conversation HttpOnly JSON token bag (max 8 drafts) so anonymous travelers can browse multiple destinations without losing earlier drafts.
5. **Declined Payment Feedback Persistence (`checkout/[orderId]/page.tsx`):** `loadOrder()` cleared the declined simulation alert immediately after setting it; added `preserveError` parameter so declined retry instructions stay visible until the user retries.

---

## 5. Evidence Package Inventory (`docs/reports/evidence/V2-02/`)

All binary evidence artifacts are stored untracked under `F:\Coding\Adora System Mega Project\adora-system\docs\reports\evidence\V2-02\` (gitignored via narrow rule; V2-01 and V2-01C evidence preserved untouched):

### 5.1 Seven Live Browser CDP Screencast Recordings (H.264 MP4, FFmpeg Decode-Verified)
| # | Filename | Dimensions | Frames | Size (bytes) | SHA-256 | Decode Check |
|---|---|---|---:|---:|---|---|
| 1 | `recordings/01-concierge-to-journey-workspace.mp4` | 1440×900 | 167 | 5,561,002 | `813a6b01829747abb5225698f6149a3f12a57bb7c36312dd3770f290edb80037` | PASS |
| 2 | `recordings/02-destination-discovery.mp4` | 1440×900 | 89 | 2,995,324 | `6aca0d84bf4072cd25c4aaf303825c1a147fbd9ef731c2389c6c48536b1e8058` | PASS |
| 3 | `recordings/03-interactive-itinerary-refinement.mp4` | 1440×900 | 100 | 3,498,804 | `fcf56bd3ab67284d56b9e2a807577817bc5223c4dbcdbb515ea4065a1031a3ce` | PASS |
| 4 | `recordings/04-transport-accommodation-budget.mp4` | 1440×900 | 116 | 3,981,351 | `7890d340975da11a77d91125f6d0bf1bc6d9783231c964800f633d37141ae24f` | PASS |
| 5 | `recordings/05-checkout-to-travel-dossier.mp4` | 1440×900 | 89 | 2,740,222 | `75c6829021855ec699fd1c2a1b0d2b0f30ed27678a67c59f2ef0d52b917c4360` | PASS |
| 6 | `recordings/06-mobile-journey-experience.mp4` | 390×844 | 155 | 2,911,508 | `e96b0014719a0ef420ae8ebb55e1ebbd80ad7d8dd6cce0a01d11a6348cbf50b3` | PASS |
| 7 | `recordings/07-full-customer-lifecycle.mp4` | 1440×900 | 216 | 6,902,150 | `26b46daad08cf55f4a7abf9300e0e2eb219f6722bdcb9d310ac3f6cbac972388` | PASS |

### 5.2 Screenshots, Documents & Verification Logs
- `screenshots/`: 31 desktop, tablet, and mobile screenshots covering Concierge-to-Workspace handoff, all 5 Workspace tabs, Destination Discovery (170/34), Hang Sơn Đoòng discovery-only guard, Hanoi & Da Nang–Hoi An workspaces, Checkout stages 1–4 (including declined retry & Travel Dossier reveal), Vietnamese date/Markdown rendering, and `360 / 768 / 1920px` matrix snapshots.
- `documents/travel-dossier-sample.pdf`: Actual downloaded Travel Dossier PDF (`150,105` bytes, SHA-256 `e7d7d4ac368f07c36eb304c9fcad7d2d4f20aac71c95101ea6aa346dbfac1b00`).
- `verification/`: `alembic-check.log`, `audit-schema.log`, `backend-pytest.log`, `v2-02-browser-verification.json`, `legacy-regression-report.json`, and `v2-01-regression/` results.
- `manifest.json`, `final-git-state.json`, and `ADORA_V2_02_REVIEW_PACKAGE.zip` (generated post-commit and verified via `zipfile.testzip()`).
