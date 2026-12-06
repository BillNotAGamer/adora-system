# ADORA V2.1-04 — Editorial Content & Brand Experience Report

**Milestone:** ADORA V2.1-04 — Editorial Content & Brand Experience (`Human Editorial Quality · Premium Discovery UX · Journey Correctness · Gemini Operational Acceptance`)  
**Branch:** `feature/adora-v2.1-commercial-integrations`  
**Baseline Parent Commit:** `6f2a963556a4afb35b3f059edfa219b9e0a54515` (`feat(v2.1): deliver survey-driven intelligent travel experience`)  
**Frozen `main` (Untouched):** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9`  
**Immutable Release Tag (Untouched):** `v2.0.0-internal.1` (`f4fea87ffca5741065a96dc85773375871c9db56`)  
**Protected Archive (Untouched & Unstaged):** `docs/reports/assets/unrestricted-creative.zip` (SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`)  
**Schema Revision:** `0011_survey_discovery_ai` (`55` tables, `662` columns, `9` critical composite foreign keys, `16` critical indexes — zero unnecessary schema migrations added)  
**Pinned External Dataset (Untouched):** `coverage-20261126-final-v2` (manifest SHA-256 `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`, `170` national discovery refs across `34` provinces, `407` activity refs across `dalat`, `hanoi`, `danang-hoian`)  
**Date:** 2026-12-07  
**Final Verdict:** **`ADORA V2.1-04 — EDITORIAL & BRAND EXPERIENCE IMPLEMENTED / LIVE GEMINI ACCEPTANCE PENDING`**

---

## 1. Verified Baseline State

Before modifying any files, actual repository, dataset, database, and local-secret states were verified:

- **Git baseline:** `feature/adora-v2.1-commercial-integrations` @ `6f2a963556a4afb35b3f059edfa219b9e0a54515` (parent `e5391fe45569bc3d2b85f66aa1bc6d32ef443242`); `main` frozen @ `e8bbe07d...`; `v2.0.0-internal.1` immutable @ `f4fea87f...`.
- **Protected archive:** `docs/reports/assets/unrestricted-creative.zip` confirmed byte-identical (`ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`) and unstaged.
- **External secrets directory:** `F:\Coding\Adora System Mega Project\adora-local-secrets\` inspected by filename only — contains prior `brevo.env`, `r2.env`, `demo-origin-auth.env`, and campaign ledgers; **no `gemini-operational.env` or paid Gemini spending authorization was supplied**. Consequently, zero live paid Gemini calls, zero live Brevo sends, zero live R2 operations, and zero real payments were executed.

---

## 2. ADORA Editorial Standard V1.0

Authored authoritative brand and product copy standard at [`docs/product/ADORA_EDITORIAL_STANDARD_V1.0.md`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/docs/product/ADORA_EDITORIAL_STANDARD_V1.0.md) covering:

- Brand personality & tone (experienced Vietnamese travel editor and practical personal travel consultant).
- Explicit Anti-AI-Slop prohibition list (*"hành trình độc bản"*, *"chạm đến cảm xúc"*, *"chữa lành tâm hồn"*, *"kiến tạo trải nghiệm"*, *"bản giao hưởng"*, *"tuyệt tác"*, unsupported superlatives, developer/DB tokens in primary UI).
- Rules for travel descriptions, survey questions, qualitative recommendation fit labels, concise AI Concierge advice, transactional microcopy, errors/empty states, versioned emails (`adora-email-v1.1.0`), versioned Travel Dossier PDFs (`adora-personal-dossier-v4`), Vietnamese-first terminology glossary, and natural placement of consumer/simulation/privacy disclosures.

---

## 3. Route-by-Route Editorial Transformation & UX Refinement

Full machine-readable inventory in `verification/editorial-inventory.json` and side-by-side comparisons in `verification/editorial-before-after-review.md`:

| Surface / Artifact | Key V2.1-04 Improvements |
| :--- | :--- |
| **`/` (Homepage & Navigation)** | Preserved accepted cinematic homepage geometry, art direction, and animations; `Khám phá` (`/discover`) remains primary survey-first entry; verified zero AI slop clichés and zero broken images. |
| **`/discover` — Stage A (Emotional)** | Tightened hero headline (*"Chọn chuyến đi đúng với nhịp của bạn."*) and mobile padding (`@media (max-width: 768px)`) so Stage A Question 1 is immediately visible above the fold on `390×844` mobile (`screenshots/13-mobile-survey-stage-a.png`). Non-therapeutic disclosure placed cleanly below the form fields. |
| **`/discover` — Stage B (Preferences)** | Upgraded category matrix into visual selection cards (`.disc-cat-media`) with approved local mood imagery (explicitly captioned `"Minh họa · ..."`), verified grounded counts (`Thác nước & Suối: 5`, `Biển & Đảo: 8`, `Làng nghề: 15`), and unmistakable unavailable styling for `Cắm trại` (`0` records, `screenshots/03-desktop-survey-stage-b.png`). |
| **`/discover` — Stage C (Travel Profile)** | Preserved unmistakable `Tổng ngân sách cả nhóm` vs. `Ngân sách mỗi người` toggle with live VND conversion, explicit `Nửa ngày` option, and state preservation across stages. |
| **`/discover` — Stage D (Recommendations)** | Replaced heuristic `Mức phù hợp 96/100` pseudo-precision and `Pilot batch ...` developer text with qualitative editorial fit badges (`Rất phù hợp` / `Phù hợp cao` via `fit_label_vi`) and concise source-grounded rationales (`screenshots/05-desktop-recommendations.png`). |
| **`/discover` — Stage E (Activity Selection)** | Replaced raw database tags (`MUSEUM · R2`, `hanoi`, repeated unverified boilerplate on every row) with human Vietnamese category labels (`Bảo tàng`, `Thác nước & Suối`, `Làng nghề & Văn hóa`, `Bãi biển & Duyên hải`), practical area names (`Hà Nội`, `Đà Lạt`, `Hội An`), single clean ticket/hours disclosure above the list, explicit half-day 4-hour budget summary, and `Xác nhận & Tạo lịch trình` CTA (`screenshots/06-desktop-activity-selection.png`). |
| **`/journey/[id]` (Workspace & Concierge)** | Renders **`Nửa ngày (tối đa 4 giờ)`** for half-day journeys (`screenshots/16-mobile-half-day-journey.png`); displays structured **J-01 Before/After Diff** card on `PendingItineraryProposal` (`screenshots/08-desktop-concierge-diff-proposal.png`) with **`Áp dụng thay đổi`** / **`Giữ lịch trình hiện tại`**; replaced `wellness: "Chữa lành"` with `"Thư giãn & Cân bằng"` and replaced developer heading `Hợp đồng lựa chọn thương mại (adora-commercial-selection-v1)` with `Minh bạch chi phí & dịch vụ ADORA`. |
| **Concierge Prompt (`provider.py`)** | Updated `CONCIERGE_SYSTEM_INSTRUCTION` per Editorial Standard V1.0: concise 2–4 sentence Vietnamese advisor voice, anti-AI-slop rules, minimal-change respect for confirmed selections, strict ban on fabricated prices/ratings/hours or therapeutic claims. |
| **Travel Dossier PDF (`travel_pack.py`)** | Bumped `TEMPLATE_VERSION` to `adora-personal-dossier-v4` (preserving historical cached PDFs); honors J-02 `"Nửa ngày (tối đa 4 giờ)"` header, half-day `08:30–12:30` window, omits 60-minute lunch boilerplate on half-day trips, and keeps technical IDs in the provenance appendix. |
| **Email Templates (`email/templates.py`)** | Bumped `TEMPLATE_VERSION` to `adora-email-v1.1.0` (preserving historical `v1.0.0` outbox records); automated test verifies zero banned AI slop phrases. |

---

## 4. Targeted Knowledge Taxonomy Audit & Media Provenance

### Taxonomy Defect Audit (`verification/taxonomy-enrichment-audit.json`)
Auditing all `407` verified places and `170` national discovery references in `adora-data-workspace` (zero mutation of parent dataset or manifests) proved that three V2.1-03 coverage gaps were **Cause A (incorrect taxonomy mapping)** while one was **Cause C (genuine missing source records)**:

| Category | V2.1-03 Status / Count | V2.1-04 Status / Count | Root Cause & Verification |
| :--- | :--- | :--- | :--- |
| **`waterfalls`** (`Thác nước & Suối`) | `unavailable` (`0`) | **`itinerary_ready` (`5`)** | **Cause A fixed:** OSM/Overture tagged `Thác Datanla` (`attraction`), `Thác Cam Ly` (`park`), `Kdl Thác Cam Ly` (`historic_site`), `Cam Ly Waterfall` (`historic_site`), and `Suối Mơ, Xã Hòa Bắc` (`historic_site`). Verified classifier matches all 5 while excluding reservoirs (`Hồ Thác Bà`, `Hồ Thác Mơ`). |
| **`beaches_islands`** (`Biển & Đảo`) | `limited_editorial` (`2`) | **`itinerary_ready` (`8`)** | **Cause A fixed:** Captured missed `My Khe Beach Park`, `Công viên Biển Đông`, and 4 Son Tra / Da Nang Bay coastal viewpoints in `danang-hoian` while explicitly excluding parking lots (`Bãi Đậu xe`, `Bãi xe ngầm`) and Hanoi riverbanks. |
| **`traditional_villages`** (`Làng nghề`) | `itinerary_ready` (`3`) | **`itinerary_ready` (`15`)** | **Cause A fixed:** Captured Thanh Ha Pottery Village, Kim Bong Carpentry Village, Phuoc Kieu Village, XQ Da Lat Historical Village, Triem Tay Village, etc. across all 3 clusters. |
| **`camping`** (`Cắm trại`) | `unavailable` (`0`) | **`unavailable` (`0`)** | **Cause C preserved honestly:** Zero genuine camping/glamping venues exist across all 407 places and 170 discovery refs; preserved truthfully as unavailable. |

### Media Provenance (`verification/media-provenance-inventory.json`)
- **Approved local assets audited:** `9` local repository assets under `apps/web/public/images/` (full SHA-256 inventory recorded), `0` hotlinked external images, `0` live Cloudflare R2 uploads/deletes, `0` misrepresented destination photos.
- **Prioritized missing documentary assets:** Logged P1 need for licensed documentary photographs of `cluster:hanoi` and `cluster:danang-hoian` (which currently render honest `EditorialDestinationArt` SVG monographs captioned *"Minh hoạ biên tập · Không phải ảnh chụp địa điểm"*) and P2 category imagery.

---

## 5. J-01 — Concierge Modification Correctness (Resolved)

Implemented [`services/api/app/modules/concierge/minimal_change.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/concierge/minimal_change.py) and hardened [`tools.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/concierge/tools.py) & [`router.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/concierge/router.py). Full verification in `verification/j01-concierge-proposal-verification.json`:

- **Root cause eliminated:** `_modify_itinerary` previously delegated to `_compose_itinerary()`, discarding the traveler's confirmed 3-stop selection and regenerating 12 default stops when duration changed `3 → 4 days`.
- **Minimal-change engine:** Locked confirmed journeys now preserve the exact customer-selected stops verbatim across duration, pace, budget, and transport changes (`3 → 4 ngày` keeps all `3` exact `entity_id`s; extra days stay openly labeled for optional additions). Targeted reorder, single-activity replacement, explicit addition, and explicit removal touch only the intended stops; full regeneration requires explicit `full_regeneration=True`.
- **Structured `ProposalBeforeAfterDiff`:** Every `PendingItineraryProposal` carries exact before/after duration, `retained_activities`, `added_activities`, `removed_activities`, `reordered_activities`, `transport_change_vi` + time delta, truthful `estimated_cost_delta_vnd` (only from known simulated transport subtotals, never fabricating unknown stays/tickets), `budget_implications_vi`, and `unresolved_constraints_vi`.
- **Concurrency, idempotency & auth guards:**
  - Confirmed proposals store `base_journey_revision`; confirming a stale proposal after a workspace edit returns **`409 Conflict`**.
  - Repeating `/confirm` on an already confirmed/dismissed proposal returns **`409 Conflict`**.
  - Confirming atomically syncs `DiscoverySurvey.commercial_selection` and `selected_activity_ids` without mutating historical `service_orders`, and uses canonical `reference_request()` so `/save-journey` passes seamlessly.
  - Cross-account / invalid-token `/confirm` and `/dismiss` attempts are rejected (`401`/`403`/`404`).

---

## 6. J-02 — Half-Day Duration Invariant (Resolved)

Implemented end-to-end across [`composer.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/discovery_survey/composer.py), [`trip_semantics.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/concierge/trip_semantics.py), [`selection_contract.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/service_commerce/selection_contract.py), [`travel_pack.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/service_commerce/travel_pack.py), and [`personal-journey-workspace.tsx`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/components/journey/personal-journey-workspace.tsx). Full verification in `verification/j02-half-day-duration-verification.json`:

- **Documented half-day time budget:** **`240` minutes (4 hours, `08:30–12:30`)**, validated using `estimated_visit_minutes` + geospatial inter-stop travel time (Haversine `distance()` at urban speed) + `15` min entry/rest buffer per stop.
- **Actionable overflow conflict:** Selecting 3 Hanoi museums (`> 240` min) returns **`409 Conflict`** (`half_day_time_budget_exceeded`) with exact visit/travel/buffer minute breakdown and one-click alternatives (`extend_days` or `trim_selection`), never silently dropping stops.
- **No full-day overestimation:** Half-day `CommercialSelectionContract` enforces `duration_kind: "half_day"`, `duration_label_vi: "Nửa ngày"`, `time_budget_minutes: 240`, `accommodation.nights: 0`, and caps local mobility at half-day rates (`<= 350,000 VND`, never full-day `700,000 VND`).
- **End-to-end `"Nửa ngày"` rendering:** Fixed the `SmartRequest.days` (`ge=2`) leak in `trip_semantics.py` and `travel_pack.py` so Journey Workspace (hero + overview), Commercial Selection, and Travel Dossier `adora-personal-dossier-v4` all consistently display **`Nửa ngày (tối đa 4 giờ)`** (verified in `screenshots/16-mobile-half-day-journey.png` and `test_j02`).

---

## 7. Gemini Voice, Operational Safety & Acceptance Status

Full audit in `verification/gemini-operational-acceptance.json` and runbook updated in [`docs/releases/ADORA_V2_LOCAL_RUNBOOK.md`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/docs/releases/ADORA_V2_LOCAL_RUNBOOK.md):

- **Official model & pricing confirmed (`ai.google.dev`):** `gemini-3.5-flash-lite` (`$0.30` input / `$2.50` output+thinking per 1M tokens, 1,048,576 input context). Matches `MODEL_PRICING_PER_1M_USD` in `privacy.py`.
- **Operational safety verified offline (`test_v2104_gemini_operational_safety_thinking_and_crash_recovery`):**
  - `actual_thinking_tokens` added to billed output tokens at the output rate (`$2.50 / 1M`).
  - Ambiguous post-transport failures (`transport_dispatched=True`) NEVER release reservations to zero — downgraded safely to `failed_unknown` keeping `reserved_cost_microusd` counted against daily/monthly spend.
  - `recover_stale_reservations()` recovers abandoned `"reserved"` rows after worker crash into `failed_unknown` preserving reserved spend.
  - PostgreSQL advisory-lock concurrency (`pg_advisory_xact_lock(72049001)`), per-customer/app RPM limits, restart-safe ledger persistence, and Admin kill-switch verified.
- **External owner-managed config:** Added `--enable-operational-gemini` + `--gemini-operational-env` to [`scripts/v2_local_runtime.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/scripts/v2_local_runtime.py) supporting `F:\Coding\Adora System Mega Project\adora-local-secrets\gemini-operational.env` (child env only, never persisted or committed).
- **Live acceptance status:** **`PENDING_OWNER_BILLING_AND_SPEND_AUTHORIZATION`** (`0` live paid calls executed). Proposed 6-attempt bounded acceptance campaign (survey normalization, grounded rationale, Concierge editorial voice, minimal-change proposal, measured token/USD reconciliation) is documented in `gemini-operational-acceptance.json` for separate Product Owner approval.

---

## 8. Real Browser Acceptance Recordings (A–E) & Regression Results

### Five Real Chrome H.264 MP4 Recordings (`verification/browser-e2e-verification.json`)
Executed via [`scripts/verify_v2_1_04_browser.mjs`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/scripts/verify_v2_1_04_browser.mjs) (`0` console errors, `0` horizontal overflow across all 14 checks, `0` broken images, all 5 MP4s FFmpeg decode-verified):

| Flow | Recording File | Viewport | Duration | Frames | SHA-256 |
| :--- | :--- | :---: | ---: | ---: | :--- |
| **A** | `recordings/01-desktop-homepage-to-survey.mp4` | `1440×900` | `8.69s` | `329` | `96b523d3910e68c8c4b4d548cc837d9a5facd060cb525cdbd4f8d17d140179e3` |
| **B** | `recordings/02-desktop-recommendations-to-itinerary.mp4` | `1440×900` | `6.67s` | `207` | `12493b3ea58ff7e8ac30833bc4fef291646bc4303d29bd168403c75d666edbcf` |
| **C** | `recordings/03-desktop-concierge-diff-confirm.mp4` | `1440×900` | `3.57s` | `119` | `49f8a8f37e8097d5ab6ad0abbd9892183be4e70de57b8b8d965f99506c83689d` |
| **D** | `recordings/04-mobile-survey-and-half-day.mp4` | `390×844` | `11.65s` | `510` | `3c99b5caa2796bfe8d18f395cd98f68f718e78cbd827ffc957aa5140369f42d0` |
| **E** | `recordings/05-desktop-checkout-and-documents.mp4` | `1440×900` | `10.10s` | `292` | `77fc26e5e40085917b400f4887d582272c5c8a1f2401fcafdb241fc2a26f0178` |

### Independent Native Command Exit Codes (`docs/reports/evidence/V2.1-04/logs/`)

| Check | Result | Exit Code | Raw Log |
| :--- | :--- | :---: | :--- |
| `ruff check` | `All checks passed!` | `0` | `logs/ruff.log` |
| `mypy app` | `Success: no issues found in 138 source files` | `0` | `logs/mypy.log` |
| `pnpm api:generate` | Regenerated `openapi.json` & `packages/api-client/src/schema.d.ts` | `0` | `logs/api-generate.log` |
| `pnpm --filter @adora/api-client build` | Clean build | `0` | `logs/api-client-build.log` |
| `pnpm --filter @adora/web typecheck` | Clean `tsc --noEmit` | `0` | `logs/web-typecheck.log` |
| `pnpm --filter @adora/web lint` | `0` ESLint errors | `0` | `logs/web-lint.log` |
| `pnpm --filter @adora/web test` | **`97 passed, 0 failed`** (`8` suites) | `0` | `logs/web-test.log` |
| `pnpm --filter @adora/web build` | **`69/69` Next.js production routes** | `0` | `logs/web-build.log` |
| `alembic current` / `check` / `audit_schema.py` | `0011_survey_discovery_ai (head)`, `55` tables / `662` columns, zero drift | `0` | `logs/alembic-*.log`, `logs/audit-schema.log` |
| Focused V2.1-04 Suite | **`4 passed, 0 failed`** (`J-01`, `J-02`, Gemini safety, editorial/taxonomy) | `0` | `logs/pytest-v2104-focused.log` |
| Full Backend Suite (`pytest -q`) | **`582 passed, 15 skipped, 0 failed`** (`97.39s`) | `0` | `logs/pytest-full.log` |
| Browser E2E (`verify_v2_1_04_browser.mjs`) | 5 MP4 recordings, 16 screenshots, `0` errors, `0` overflow, `0` broken images | `0` | `logs/browser-e2e.log` |

---

## 9. External Service Usage & Remaining Production Limitations

- **External service usage (`verification/external-service-usage-verification.json`):** `0` live Brevo sends (`local_sink`), `0` live Cloudflare R2 operations (`local`), `0` paid Gemini calls, `0` real payment gateway transactions, `0` production deployments.
- **Remaining limitations:**
  1. Live paid Gemini operational acceptance awaits owner billing setup and explicit spending authorization (`gemini-operational.env`).
  2. `camping` genuinely has `0` source records in the pinned dataset and remains honestly unavailable.
  3. Licensed documentary photographs for Hanoi and Da Nang–Hoi An remain prioritized P1 media uploads in `media-provenance-inventory.json`.
  4. Real-money payment gateways (VNPAY/MoMo) and live supplier booking/pricing remain out of scope by milestone policy.

---

## 10. Git Closure & Evidence Bundle

- **Branch:** `feature/adora-v2.1-commercial-integrations` (local commit only; no push, no merge into `main`, no new release tag).
- **Commit Subject:** `feat(v2.1): elevate editorial content and premium travel experience`
- **Review Evidence Bundle:** `docs/reports/evidence/V2.1-04/ADORA_V2_1_04_EDITORIAL_BRAND_EXPERIENCE_REVIEW_PACKAGE.zip` (with `screenshots/`, `recordings/`, `verification/`, `logs/`, `documents/`, `manifest.json`, `final-git-state.json`, and this report; CRC, SHA-256, manifest integrity, secret-scan, and FFmpeg video decode verified).
