# ADORA V2.1-03 — Survey-Driven Intelligent Travel Experience Report

**Milestone:** ADORA V2.1-03 — Survey-Driven Intelligent Travel Experience (`Post-Demo Product Correction · Intelligent Discovery · Gemini Operational Integration`)  
**Branch:** `feature/adora-v2.1-commercial-integrations`  
**Reconciliation Parent Commit:** `e5391fe45569bc3d2b85f66aa1bc6d32ef443242` (`chore(v2.1): reconcile durable post-demo BFF, origin auth, and runtime scripts`)  
**Frozen `main` Baseline (Untouched):** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9`  
**Immutable Release Tag (Untouched):** `v2.0.0-internal.1` (`f4fea87ffca5741065a96dc85773375871c9db56`)  
**Protected Archive (Untouched & Unstaged):** `docs/reports/assets/unrestricted-creative.zip` (SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`)  
**Schema Revision:** `0011_survey_discovery_ai` (`55` tables, `662` columns, `9` critical composite foreign keys, `16` critical indexes)  
**Pinned External Dataset:** `coverage-20261126-final-v2` (manifest SHA-256 `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`, `170` national discovery refs across `34` provinces, `407` itinerary-ready activity refs across `3` clusters)  
**Date:** 2026-12-06  
**Final Verdict:** **`ADORA V2.1-03 — IMPLEMENTED / LIVE GEMINI OPERATIONAL ACCEPTANCE PENDING`**

---

## 1. Repository Reconciliation & Git Ancestry

Before starting V2.1-03 implementation, durable post-demo engineering improvements from the emergency instructor demo branch (`demo/adora-instructor-20261206` @ `89be0efb...`) were carefully audited and reconciled onto `feature/adora-v2.1-commercial-integrations` (accepted V2.1-02C baseline `f0c0ee8ba6228e2e0998f4063e21b001fccf25c9`) as commit `e5391fe45569bc3d2b85f66aa1bc6d32ef443242`:

- **Preserved durable improvements:** resilient customer BFF forwarding and guest cookie handoff, origin-authentication hardening (`ADORA_ORIGIN_AUTH_REQUIRED`), local runtime orchestration improvements (`scripts/v2_local_runtime.py`), and concierge provider/fallback telemetry logging.
- **Excluded demo-only artifacts:** zero temporary credentials, zero demo-only admin passwords, zero live demo secrets, and zero Vercel/tunnel deployment scripts entered `feature/adora-v2.1-commercial-integrations`.
- **Governance invariants intact:** `main` remained frozen at `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9`; `v2.0.0-internal.1` remained immutable at `f4fea87ffca5741065a96dc85773375871c9db56`; `docs/reports/assets/unrestricted-creative.zip` was verified byte-identical (`ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`) and never staged.

---

## 2. Product Flow Transformation (Before vs. After)

| Dimension | Before V2.1-03 (Conversation-First) | After V2.1-03 (Survey-Driven, Customer-Controlled) |
| :--- | :--- | :--- |
| **Primary Homepage & Nav Entry** | Prompted users straight into conversational AI chat (`/ai-planner`) or static cluster cards. | Top navigation places **`Khám phá`** (`/discover`) first; homepage primary CTA leads into **`Khám phá & Khảo sát hành trình`** while keeping **`Trợ lý AI`** as a secondary, clearly scoped assistant. |
| **Discovery & Preference Capture** | Freeform chat turns; users had to articulate preferences from scratch. | Structured 3-stage guided survey (`Giai đoạn A: Cảm xúc & Định hướng` → `Giai đoạn B: Danh mục trải nghiệm` → `Giai đoạn C: Hồ sơ chuyến đi`), with chip presets plus optional free text and explicit non-therapeutic & data-coverage disclosures. |
| **Destination Recommendation** | Often jumped directly into generating a draft itinerary. | **Hard backend gate:** completes survey first, produces ranked itinerary-ready recommendations (`match_score`, `match_reasons`, simulated travel subtotal, data limitations) alongside separate `discovery_only` national highlights and honest empty states when hard constraints yield 0 matches. **No itinerary is generated prior to confirmation.** |
| **Activity Selection & Control** | AI selected stops automatically. | Customer selects a destination, browses all verified grounded activities (`entity_id`, taxonomy, quality tier, estimated visit minutes, area, honest unverified-ticket/hours disclosure), explicitly picks stops, and confirms (`confirm_selections: true`). Overflow returns `409 Conflict` with explicit alternatives — never silently drops stops. |
| **AI Concierge Role** | Primary entry point; could directly mutate drafts. | Contextual refinement assistant attached to the confirmed journey (`POST /api/v1/concierge/conversations/{id}/messages`). For survey-composed journeys, AI itinerary edits are staged as a `PendingItineraryProposal` requiring explicit customer **`Xác nhận áp dụng`** (`/proposals/{proposal_id}/confirm`) or **`Bỏ qua`** (`/dismiss`). |
| **Commerce & Checkout** | Single flat planning demo SKU mixed visually with estimates. | Typed `adora-commercial-selection-v1` contract clearly separating simulated/estimated travel costs (flights/coaches/lodging/food, `0 VND` payable) from the chargeable `ADORA-PLANNING-DEMO` Travel Dossier fee (`100,000 VND`), while keeping historical orders and PDF generators intact. |

---

## 3. Survey Architecture (Stages A, B, C, D, E → Confirmed Composition)

Implemented as a dedicated backend module [`services/api/app/modules/discovery_survey/`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/discovery_survey/router.py) mounted at `/api/v1/discovery-surveys`, paired with Next.js BFF [`apps/web/src/app/api/customer/discovery-survey/route.ts`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/app/api/customer/discovery-survey/route.ts) and UI [`apps/web/src/components/discover/discovery-survey-experience.tsx`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/components/discover/discovery-survey-experience.tsx):

1. **Anonymous-First Ownership & Seamless Account Attachment:**
   - Guest sessions receive a cryptographically random token stored only as SHA-256 digest (`guest_token_hash`) in PostgreSQL and held browser-side in an `HttpOnly`, `SameSite=Lax` cookie (`adora_survey_guest`).
   - Authenticated travelers can attach an existing guest survey (`POST /api/v1/discovery-surveys/{id}/attach`) without losing progress.
   - Upon confirmed composition (`POST /api/v1/discovery-surveys/{id}/confirm-and-compose`), the BFF automatically sets `adora_concierge_guest` (`HttpOnly`) so navigating to `/journey/[id]` works immediately for both anonymous guests and signed-in travelers.
2. **Stage A — Emotional & Experiential Orientation (`emotional`):** Captures mood, desired outcome, and meaningful elements via suggestion chips and optional Vietnamese/English text, accompanied by an explicit non-therapeutic notice.
3. **Stage B — Audited Category Preferences (`preferences`):** Displays all 12 travel categories with live dataset counts, supported clusters, and explicit availability badges (`itinerary_ready`, `limited_editorial`, `unavailable_in_current_dataset`), plus an optional `strict_category_match` toggle.
4. **Stage C — Practical Travel Profile (`profile`):** Captures companions (`solo`, `couple`, `family`, `friends`, `group`), traveler count (`1–12`), departure hub (`SGN`, `HAN`, `DAD`), duration kind (`half_day`, `one_day`, `multi_day` 2–7 days), dates or flexible window, total or per-person budget in integer VND, community review importance (with explicit disclosure that verified ratings are not yet ingested), mobility preference (`standard` / `gentle`), pace (`slow` / `balanced` / `active`), and `avoid_flight`.
5. **Stage D — Ranked Recommendations (`recommendations`):** Triggered only via `POST /api/v1/discovery-surveys/{id}/complete`. Produces deterministic + optional Gemini-normalized interpretation, ranked itinerary-ready candidates, `filtered_out_reasons`, `suggested_relaxations`, and separate `discovery_only_highlights` from the 170-entry GeoNames nationwide catalog.
6. **Stage E — Customer Activity Selection & Confirmed Composition (`activities` → `/journey/[id]`):** Loads all grounded activities for the chosen cluster (`GET /{id}/activities`), persists customer selections (`PUT /{id}/select-activities`), enforces hard capacity validation (`validate_confirmed_selection`), and composes a locked journey only when `confirm_selections: true` is submitted (`POST /{id}/confirm-and-compose`).

---

## 4. Data Contract Audit (Live Coverage Against `coverage-20261126-final-v2`)

Every Stage B category is audited dynamically in [`services/api/app/modules/discovery_survey/taxonomy.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/discovery_survey/taxonomy.py) against the pinned workspace (`fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`, `170` national discovery refs, `407` activity refs across `dalat`, `hanoi`, and `danang-hoian`). Exported evidence: `verification/taxonomy-coverage-audit.json`.

| Category Code | Vietnamese Label | Audited Coverage Status | Itinerary-Ready Places (`407` pool) | National Discovery Refs (`170` pool) | Supported Pilot Clusters |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `mountains_highlands` | Núi & Cao nguyên | `itinerary_ready` | 25 | 13 | `dalat`, `danang-hoian`, `hanoi` |
| `beaches_islands` | Biển & Đảo | `limited_editorial` | 2 | 10 | `danang-hoian` |
| `forests_parks` | Rừng, Công viên & Khu bảo tồn | `itinerary_ready` | 16 | 48 | `dalat`, `danang-hoian`, `hanoi` |
| `waterfalls` | Thác nước | **`unavailable_in_current_dataset`** | **0** | **0** | `[]` |
| `traditional_villages` | Làng nghề & Bản làng | `itinerary_ready` | 3 | 0 | `dalat`, `danang-hoian` |
| `historical_sites` | Di tích lịch sử | `itinerary_ready` | 92 | 12 | `dalat`, `danang-hoian`, `hanoi` |
| `architecture_heritage` | Kiến trúc & Di sản | `itinerary_ready` | 92 | 30 | `dalat`, `danang-hoian`, `hanoi` |
| `art_culture` | Nghệ thuật, Bảo tàng & Văn hóa | `itinerary_ready` | 51 | 16 | `dalat`, `danang-hoian`, `hanoi` |
| `walking_streets_urban` | Phố đi bộ & Khám phá đô thị | `itinerary_ready` | 218 | 44 | `dalat`, `danang-hoian`, `hanoi` |
| `entertainment` | Giải trí & Công viên chủ đề | `itinerary_ready` | 10 | 0 | `dalat`, `danang-hoian`, `hanoi` |
| `camping` | Cắm trại & Glamping | **`unavailable_in_current_dataset`** | **0** | **0** | `[]` |
| `resort_relaxation` | Nghỉ dưỡng & Thư giãn | `itinerary_ready` | 40 | 55 | `dalat`, `danang-hoian`, `hanoi` |

**Honest data-boundary guarantees:**
- `waterfalls` and `camping` are explicitly badged **`Chưa có dữ liệu xác thực`** (`unavailable_in_current_dataset`) and never fabricate candidate venues.
- Community review scores, opening hours, live ticket prices, and field-verified wheelchair accessibility are explicitly disclosed as unverified in the current dataset — never guessed or synthesized.
- National discovery-only destinations (e.g., `geonames:10178226`) are cleanly separated from itinerary-ready clusters and blocked (`422`) from itinerary composition.

---

## 5. Matching & Ranking Methodology

Implemented in [`services/api/app/modules/discovery_survey/matching.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/discovery_survey/matching.py):

1. **Deterministic Intent Normalization (with Optional Gemini Assist):** Extracts intent weights from Stage A emotional tags + free text, Stage B categories, and Stage C profile. When Gemini operational profile is active and customer consent is given, Gemini may enrich intent normalization within strict JSON schema bounds while falling back deterministically whenever Gemini is unconfigured, disabled, or rate/budget-capped.
2. **Hard Constraint Filtering (No Silent Relaxation):**
   - **Duration & Hub Feasibility:** `half_day` / `one_day` trips filter out distant clusters requiring long-haul inter-regional transit when an in-region/local hub matches (e.g., `HAN` half-day keeps `cluster:hanoi` and filters out `dalat` and `danang-hoian` with explicit Vietnamese reasons).
   - **Budget Realism:** Evaluates simulated group travel + local estimate against `total_budget_vnd` (respecting `budget_scope`: `total_group` vs. `per_person`) and filters unaffordable long-haul options with transparent reasons.
   - **`avoid_flight`:** Disqualifies flight-dependent routes when no feasible ground alternative fits the duration.
   - **`strict_category_match`:** Requires verified places matching the selected Stage B categories; selecting `waterfalls` + `camping` with strict mode returns `0` candidates, explicit `filtered_out_reasons` for all 3 clusters, and actionable `suggested_relaxations`.
3. **Explainable Multi-Factor Scoring (`0–100`):** Combines audited category match density, emotional/pace affinity, companion fit (`couple` → quiet highlands, `family` → coastal + theme/entertainment breadth, `solo` → dense heritage/museum walkability), and transport practicality, emitting structured `match_reasons`, `provenance_summary`, and `data_limitations`.

---

## 6. Customer-Selection Workflow & Capacity Conflict Guard

Implemented in [`services/api/app/modules/discovery_survey/composer.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/discovery_survey/composer.py):

- **Hard Pre-Confirmation Gate:** Attempting `POST /confirm-and-compose` without completing the survey, selecting an itinerary-ready destination, selecting at least one verified activity, or passing `confirm_selections: true` is rejected (`422` / `400`).
- **Exact Entity Preservation:** Every selected `entity_id` is verified against the chosen cluster's grounded catalog (`407` places total; e.g., `54` verified Da Lat places) and placed into the composed itinerary without substitution or silent dropping.
- **Duration/Pace Capacity Check (`409 Conflict`):** Computes slot capacity from `duration_kind`/`days` (`half_day` → 1 day / 2–3 stops, `one_day` → 1 day / 3–4 stops, `multi_day` → `days × slots_per_day(pace, mobility)`). If selections exceed capacity (e.g., 6 stops in a 2-day `slow` trip with max 4 slots), the backend returns `409 Conflict` with a structured `CompositionConflictReport` offering explicit customer-controlled resolutions (`extend_days`, `switch_pace_active`, or `trim_selection`).
- **Half-Day / One-Day Support:** Relaxed `TravelPreferences.days` (`ge=1, le=7`) in [`services/api/app/modules/concierge/schemas.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/concierge/schemas.py) so `half_day` and `one_day` journeys compose cleanly into 1-day grounded itineraries (verified in both Mobile browser E2E and Scenario D automated test).

---

## 7. Journey Composer & Contextual Concierge Proposal Guard

- **Journey Workspace Integration ([`personal-journey-workspace.tsx`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/components/journey/personal-journey-workspace.tsx)):** Renders the composed itinerary, daily schedule, transport/accommodation reference layers, budget transparency (`adora-commercial-selection-v1`), and the contextual AI Concierge drawer.
- **Proposal Confirmation Guard ([`concierge/router.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/concierge/router.py)):** Survey-composed conversations carry `survey_selection_locked: true`. When the customer asks the AI Concierge to alter duration, pace, or stops (e.g., *"Đổi giúp mình sang lịch trình 4 ngày nhé"*), ADORA creates a persisted `PendingItineraryProposal` without mutating the confirmed journey. Only an explicit call to `POST /api/v1/concierge/conversations/{id}/proposals/{proposal_id}/confirm` applies the updated plan (verified in Scenario I: `days_before_confirm = 2`, `days_after_explicit_confirm = 4`), while `/dismiss` cleanly discards the suggestion.

---

## 8. Gemini Operational Integration & Durable Cost/Quota Controls

Implemented across [`services/api/app/core/config.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/core/config.py), [`services/api/app/modules/concierge/operational_budget.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/concierge/operational_budget.py), [`services/api/app/modules/admin/ops_router.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/admin/ops_router.py), and [`apps/web/src/app/admin/ai/page.tsx`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/app/admin/ai/page.tsx):

- **Dual Profile Architecture:** Preserves `bounded_verification` mode while introducing the production-ready `operational` profile (`ADORA_GEMINI_PROFILE_MODE=operational`, `ADORA_GEMINI_OPERATIONAL_ENABLED=true`).
- **Durable PostgreSQL Budget & Concurrency Enforcement:** All reservations execute inside a PostgreSQL transaction serialized via `pg_advisory_xact_lock(72049001)` against `public.ai_operational_usage`, preventing multi-worker race conditions under concurrent load (verified via concurrent PostgreSQL reservation test in `test_v2_1_03_gemini_operational_budget_and_concurrency`).
- **Fail-Closed Safeguards:** Enforces per-customer RPM (`gemini_customer_rpm_limit`), application-wide RPM (`gemini_app_rpm_limit`), daily request cap (`gemini_max_requests_per_day`), per-request token cap (`gemini_max_tokens_per_request`), daily USD budget (`gemini_daily_budget_usd`), monthly USD budget (`gemini_monthly_budget_usd`), and instant admin kill-switch (`admin_runtime_kill_switch_active`).
- **Admin Visibility:** `/api/v1/concierge/status`, `/api/v1/admin/ai/overview`, and `/admin/ai` surface the live operational profile, remaining daily/monthly budgets, request counts, RPM limits, and fail-closed fallback state (captured in `screenshots/11-desktop-admin-ai-operational.png`).

---

## 9. Remaining Paid Billing Prerequisites & Owner Activation Steps

Because paid Gemini operational billing has not yet been provisioned by the Product Owner, **zero live paid Gemini API calls were executed during V2.1-03 verification**, and the milestone verdict is honestly recorded as **`ADORA V2.1-03 — IMPLEMENTED / LIVE GEMINI OPERATIONAL ACCEPTANCE PENDING`**.

To activate the live paid Gemini Operational Profile when ready:

1. Provision a paid Google AI Studio / Vertex-backed Gemini API key with billing alerts set in Google Cloud Console.
2. Configure environment variables in the runtime host secret store (never commit values to Git):
   ```bash
   ADORA_GEMINI_API_KEY=<secret-paid-key>
   ADORA_GEMINI_ENABLED=true
   ADORA_GEMINI_PROFILE_MODE=operational
   ADORA_GEMINI_OPERATIONAL_ENABLED=true
   ADORA_CONCIERGE_AI_ENABLED=true
   ADORA_GEMINI_DAILY_BUDGET_USD=5.00
   ADORA_GEMINI_MONTHLY_BUDGET_USD=50.00
   ADORA_GEMINI_MAX_REQUESTS_PER_DAY=500
   ADORA_GEMINI_MAX_TOKENS_PER_REQUEST=4096
   ADORA_GEMINI_CUSTOMER_RPM_LIMIT=6
   ADORA_GEMINI_APP_RPM_LIMIT=40
   ```
3. Restart the FastAPI service and verify `/api/v1/admin/ai/overview` shows `operational_profile.profile_mode == "operational"` and `live_ready == true`.
4. Run a controlled 1–2 request live acceptance check through `/discover` + `/journey/[id]` and confirm measured token/USD reconciliation rows appear in `public.ai_operational_usage` and `/admin/ai`.

---

## 10. Database Changes (`0011_survey_discovery_ai`)

Additive SQL-first migration [`infrastructure/db/sql/0011_survey_discovery_and_operational_ai.sql`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/infrastructure/db/sql/0011_survey_discovery_and_operational_ai.sql) and Alembic revision [`services/api/alembic/versions/0011_survey_discovery_and_operational_ai.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/alembic/versions/0011_survey_discovery_and_operational_ai.py) (`down_revision = "0010_cloud_media_assets"`):

- **`public.discovery_surveys` (23 columns):** Stores survey lifecycle state (`in_progress`, `completed`, `destination_selected`, `activities_selected`, `composed`), anonymous `guest_token_hash` or authenticated `user_id`, Stage A/B/C JSONB payloads, `ai_interpreted_profile`, `recommendation_snapshot`, `selected_destination_id`, `selected_activity_ids`, `composed_conversation_id`, `composed_journey_id`, `selection_confirmed_at`, and `commercial_selection_snapshot`.
- **`public.ai_operational_usage` (17 columns):** Durable PostgreSQL operational AI accounting table tracking `request_id`, `profile_mode`, `feature_scope`, `actor_key`, `model_name`, `status` (`reserved`, `completed`, `failed`, `blocked`), `estimated_cost_usd`, `actual_cost_usd`, `input_tokens`, `output_tokens`, `block_reason`, and timestamps with composite indexes for fast RPM/daily/monthly aggregation.
- **ORM & Audit Verification:** Models defined in [`services/api/app/domain/models/discovery_survey.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/domain/models/discovery_survey.py) and exported through `app.domain.models`. Verified against PostgreSQL:
  - `alembic current` → `0011_survey_discovery_ai (head)` (exit `0`)
  - `alembic check` → `No new upgrade operations detected.` (exit `0`)
  - `python scripts/audit_schema.py` → `PASS: 55 tables, 662 columns, 9 critical composite foreign keys, 16 critical indexes, revision 0011_survey_discovery_ai` (exit `0`)

---

## 11. Commercial Selection Contract Preparation (`adora-commercial-selection-v1`)

Implemented in [`services/api/app/modules/service_commerce/selection_contract.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/service_commerce/selection_contract.py):

- Separates **non-chargeable estimated travel costs** (`estimated_travel_items`: simulated transport, indicative lodging/meal ranges, explicitly marked `payable_now_vnd: 0`) from the **chargeable ADORA service fee** (`chargeable_service`: SKU `ADORA-PLANNING-DEMO`, `service_fee_vnd: 100,000 VND`).
- Persisted on the survey snapshot and surfaced in the Journey Workspace budget tab (`screenshots/08-desktop-budget-commerce-contract.png`) and Checkout flow (`screenshots/10-desktop-checkout-handoff.png`) so future live booking/ticketing line items can be appended without breaking existing orders, simulated payment flows, Receipt PDFs (`demo-receipt-v2103.pdf`, `1,249` bytes), or Travel Pack PDFs (`demo-travel-pack-v2103.pdf`, `152,799` bytes).

---

## 12. Mandatory Acceptance Scenarios (A–L) Verification

Verified end-to-end against PostgreSQL via [`services/api/tests/test_v2_1_03_survey_discovery.py`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/tests/test_v2_1_03_survey_discovery.py) (`3 passed in 1.90s`; evidence JSON in `verification/mandatory-scenarios-a-to-l.json`):

| Scenario | Description | Verified Outcome |
| :--- | :--- | :--- |
| **A** | Couple seeking relaxation & nature | Top match `cluster:dalat` (`96/100`), `itinerary_generated_before_confirm: false` |
| **B** | Family seeking entertainment & coastal breadth | Top match `cluster:danang-hoian` (`98/100`), 5 entertainment + 2 beach places cited |
| **C** | Solo traveler interested in culture & museums | Top match `cluster:hanoi` (`93/100`), 64 historical + 18 museum + 63 heritage places cited |
| **D** | Budget-constrained half-day trip from `HAN` (`1,000,000 VND`) | Strictly returns `["cluster:hanoi"]` (2 clusters filtered out); confirmed 1-day composition succeeds (`200 OK`) preserving exact 2 selected stops |
| **E** | Discovery-only destination (`geonames:10178226`) | `itinerary_ready: false`, empty activity list, `/confirm-and-compose` rejected with `422` |
| **F** | Zero-match strict constraints (`waterfalls` + `camping`) | `0` candidates, honest Vietnamese empty state, `3` filtered-out reasons, no silent relaxation |
| **G** | Customer edits survey & re-completes | Recommendations update dynamically (`dalat`, `hanoi`, `danang-hoian`) |
| **H** | Multi-activity selection, overflow conflict & confirmed compose | 6 stops on 2-day slow trip rejected with `409 Conflict`; 4 valid stops compose preserving exact 4 `entity_id`s + `adora-commercial-selection-v1` |
| **I** | Contextual Concierge proposal confirmation guard | AI edit staged as `PendingItineraryProposal` (`days_before_confirm = 2`); applies (`days_after_explicit_confirm = 4`) only after explicit `/confirm` |
| **J** | Gemini unavailable / unconfigured fallback | Survey uses `deterministic_fallback`, Concierge uses `fallback` (`provider-unconfigured`) cleanly with zero errors |
| **K** | Anonymous-to-authenticated ownership & saved journey | Survey + composed conversation attached to authenticated traveler and saved as persistent journey |
| **L** | Checkout handoff & PDF document fulfillment | Order (`100,000 VND`), simulated payment completion, Receipt PDF (`1,249` bytes, `%PDF-`), Travel Pack PDF (`152,799` bytes, `%PDF-`) |

---

## 13. Browser Acceptance Evidence (Desktop `1440×900` & Mobile `390×844`)

Executed via headless Chrome CDP + FFmpeg H.264 MP4 harness [`scripts/verify_v2_1_03_browser.mjs`](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/scripts/verify_v2_1_03_browser.mjs) against the isolated V2.1-03 runtime (`http://127.0.0.1:3165` → `http://127.0.0.1:8165`, local email sink, local media storage, `gemini_enabled: false`):

- **Desktop Recording (`1440×900`):** `recordings/01-desktop-survey-to-checkout.mp4` (`17,404,767` bytes, `50.43s`, `1,401` frames, FFmpeg decode verified, SHA-256 `b7c7d6983150d401bb7feec6ec7bd996023a5b2b60999d1dd07adc73c280efbb`).
  - Covers Homepage → `/discover` Stages A/B/C → Da Lat recommendation (`96/100`) → activity selection → confirmed Journey Composer (`/journey/[id]`) → `adora-commercial-selection-v1` budget disclosure → Concierge Pending Proposal card & explicit confirm → Login/Save/Checkout handoff → Admin AI Operational Profile (`/admin/ai`).
  - **11 screenshots (`01`–`11`)**, `9` layout checks, **`0` console errors**, **`0` horizontal overflow**.
- **Mobile Recording (`390×844`):** `recordings/02-mobile-survey-to-journey.mp4` (`4,455,139` bytes, `11.69s`, `510` frames, FFmpeg decode verified, SHA-256 `a9a20b971db5baef5ef014be0e288d95589472f05a414ad81792a615d5f5b055`).
  - Covers Homepage → `/discover` half-day Hanoi survey → Hanoi recommendation → activity selection (verified clean search icon spacing) → confirmed 1-day Hanoi Journey Workspace (`/journey/[id]`).
  - **4 screenshots (`12`–`15`)**, `5` layout checks, **`0` console errors**, **`0` horizontal overflow**.
- **Global Browser Verdict:** `all_viewports_zero_overflow: true`, `total_console_errors: 0`, exit code `0`.

---

## 14. Full Technical & Security Regression Results

All verification commands were executed after the final code edit and raw logs are archived in `docs/reports/evidence/V2.1-03/logs/`:

| Check | Command / Target | Result | Exit Code | Raw Log |
| :--- | :--- | :--- | :---: | :--- |
| Backend Lint | `ruff check services/api/app services/api/tests` | `All checks passed!` | `0` | `logs/ruff.log` |
| Backend Typecheck | `mypy app` | `Success: no issues found in 137 source files` | `0` | `logs/mypy.log` |
| OpenAPI Sync | `pnpm api:generate` | Regenerated `openapi.json` & `packages/api-client/src/schema.d.ts` | `0` | `logs/api-generate.log` |
| Schema Head | `alembic current` | `0011_survey_discovery_ai (head)` | `0` | `logs/alembic-current.log` |
| Migration Drift | `alembic check` | `No new upgrade operations detected.` | `0` | `logs/alembic-check.log` |
| Schema Audit | `python scripts/audit_schema.py` | `PASS: 55 tables, 662 columns, 9 composite FKs, 16 indexes` | `0` | `logs/audit-schema.log` |
| Focused V2.1-03 Suite | `pytest tests/test_v2_1_03_survey_discovery.py -v` | `3 passed in 1.90s` | `0` | `logs/pytest-v2103-focused.log` |
| Full Backend Suite | `pytest -q` | **`578 passed, 15 skipped, 0 failed` in `64.05s`** (15 skips are explicit A2 cloud-bootstrap guards) | `0` | `logs/pytest-full.log` |
| Web Typecheck | `pnpm --filter @adora/web typecheck` | `tsc --noEmit` clean | `0` | `logs/web-typecheck.log` |
| Web Lint | `pnpm --filter @adora/web lint` | `0` errors (pre-existing `@next/next/no-img-element` warnings only) | `0` | `logs/web-lint.log` |
| Web Unit Tests | `pnpm --filter @adora/web test` | **`96 passed, 0 failed`** (`8` suites, incl. 3 new `discovery-survey.test.ts` tests) | `0` | `logs/web-test.log` |
| API Client Build | `pnpm --filter @adora/api-client build` | Compiled cleanly | `0` | `logs/api-client-build.log` |
| Web Production Build | `pnpm --filter @adora/web build` | **`69/69` routes compiled & prerendered** (incl. `/discover`, `/api/customer/discovery-survey`) | `0` | `logs/web-build.log` |
| Browser E2E (Desktop + Mobile) | `node scripts/verify_v2_1_03_browser.mjs` | `15` screenshots, `2` H.264 MP4 recordings, `0` errors, `0` overflow | `0` | `logs/browser-e2e.log` |

---

## 15. Hosted Production Portability & Remaining Limitations

### Production Portability Highlights
- **Zero local-machine coupling in application logic:** Survey state, AI operational usage accounting, and proposal confirmation guards are 100% PostgreSQL-backed (`public.discovery_surveys`, `public.ai_operational_usage`, `public.concierge_conversations`), compatible with stateless multi-replica container deployments (Cloud Run / Fly.io / ECS / Kubernetes + managed Postgres & Redis).
- **Cookie & Origin Discipline:** Both `adora_survey_guest` and `adora_concierge_guest` use `HttpOnly`, `SameSite=Lax`, and automatic `Secure` in production, while Next.js BFF routes enforce origin checks without leaking backend tokens to browser storage.
- **Clean Env Configuration:** Operational Gemini parameters, Brevo delivery mode, and Cloudflare R2 media provider are all cleanly toggleable via environment variables with fail-closed defaults.

### Known Remaining Limitations (Honest Scope)
1. **Live Gemini Operational Acceptance Pending:** Paid billing & live Gemini API key have not yet been configured by the Product Owner; all Gemini operational paths were verified deterministically and via concurrent PostgreSQL budget tests, not live paid Gemini calls.
2. **Dataset Geographic Depth:** Full itinerary composition remains backed by the `407` verified places across 3 pilot clusters (`dalat`, `hanoi`, `danang-hoian`), while the `170` nationwide GeoNames references across 34 provinces are honestly served as `discovery_only`.
3. **Unverified Operational Attributes:** Live venue opening hours, ticket prices, verified community ratings, and field-audited accessibility are not in `coverage-20261126-final-v2` and are explicitly disclosed as unverified.
4. **Waterfalls & Camping Categories:** Have `0` grounded records in the current dataset and are explicitly labeled `unavailable_in_current_dataset`.

---

## 16. Git Closure & Evidence Package Integrity

- **Target Branch:** `feature/adora-v2.1-commercial-integrations` (local commit only; **no remote push**, **no merge to `main`**, **no new release tag**).
- **Commit Subject:** `feat(v2.1): deliver survey-driven intelligent travel experience`
- **Excluded From Git Staging:** `docs/reports/evidence/` (contains large MP4 recordings and ZIP archive) and `docs/reports/assets/unrestricted-creative.zip` (protected archive).
- **Evidence Package Location:** `docs/reports/evidence/V2.1-03/ADORA_V2_1_03_SURVEY_DRIVEN_TRAVEL_REVIEW_PACKAGE.zip` containing `screenshots/`, `recordings/`, `verification/`, `logs/`, `documents/`, `manifest.json`, `final-git-state.json`, and a copy of this report.
- **Verification Invariants:** ZIP CRC (`testzip() is None`), full SHA-256 `manifest.json`, zero secret leaks across staged diff and evidence logs, and FFmpeg video decode checks on both MP4 recordings.
