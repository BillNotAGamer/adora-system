# ADORA V2-05C — Final Live Integration & Product Release Closure Report

**Date:** 2026-12-01  
**Branch:** `feature/adora-v2-commercial-product`  
**Prior V2-05 Baseline HEAD:** `5b7e6bc2c3e3e2f1eac2ee07d973b3df6d29a252` (`fix(v2): finalize integrated product experience and system hardening`)  
**Verified Stack:** PostgreSQL `17.5` + PostGIS `3.5.2` (Alembic `0007_admin_operations`, `47` tables / `505` columns), Redis `7.4.12`, FastAPI (`114` Python files across `10` modules, Python `3.12.3`), Next.js `16.4.6` (`64/64` routes, Node `v24.19.0`), Docker Engine `29.0.1`  
**Clean Live Runtime:** `F:\Coding\Adora System Mega Project\v2-05c-showcase-20261201` (`http://127.0.0.1:3139` Web · `http://127.0.0.1:8134` API · Postgres `55464` · Redis `56411`)  
**Protected Archive (`docs/reports/assets/unrestricted-creative.zip`):** Untouched, untracked, SHA-256 verified `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`  

## Final Acceptance Verdict

**`ADORA V2 — INTEGRATED PRODUCT READY FOR FINAL OWNER ACCEPTANCE`**

Every material acceptance gap identified during independent V2-05 review has been closed with live end-to-end verification, automated regression tests, reproducible evidence logs, and 5 real-time 30 FPS browser recordings while preserving `11/24` authorized Gemini calls for Product Owner review.

---

## 1. Workstream A — Authorized Live Gemini (`gemini-3.5-flash-lite`) Integration & Telemetry

### 1.1 Authorization & Budget Accounting (External to Git)
- **Model Verified Live on Google `/v1beta/models`:** `models/gemini-3.5-flash-lite` (version `3.5-flash-lite-07-2026`, `thinking: true`, zero silent model substitution).
- **External Owner Approval File:** `v2-05c-showcase-20261201/gemini-v2-05c-approval.json` (SHA-256 `09f0cf195d52e8f688e30b64c8aacebe621ad07b9157eb4c14cb83617f92b744`, valid 24h from `2026-12-01T06:24:29Z` to `2026-12-02T06:24:29Z`, `17` permitted minimized payload fields, no auto-renewal).
- **Dedicated V2-05C Budget Ledger:** `v2-05c-showcase-20261201/gemini-v2-05c-ledger.json` (historical V2-01C/V2-02C ledgers untouched).
- **Final Spend Summary:**
  - **Provider Calls Used:** **`13 / 24`** (**`11` calls remaining reserved for Product Owner testing**, exceeding the `>= 4` requirement).
  - **Cumulative Tokens:** **`40,188`** input tokens (limit `80,000`) · **`2,811`** output+thinking tokens (limit `16,000`).
  - **Estimated Cost:** **`\$0.0191`** (limit `\$2.00`, `0.95%` of hard cap).

### 1.2 Scenario A — Continuous Integrated Lifecycle (Da Lat)
Recorded continuously in `recordings/01-final-live-integrated-lifecycle.mp4` (`1440×900`, `30 FPS`, `45.62s`, `17.6 MB`):
1. **CMS Two-Step Governance:** Content Editor (`content-editor.v205c@adora.example.com`) drafted and submitted a clean editorial refinement for `cluster:dalat`; distinct reviewer Operations Manager (`ops-manager.v205c@adora.example.com`) approved and published catalog release `v4`.
2. **Discovery & Live Gemini Vietnamese Composition:** Anonymous traveler confirmed the published editorial tagline on `/destinations/da-lat`, opened the `<dialog>` Concierge, granted explicit AI consent, and requested a 3-day Da Lat trip (`15/12/2026`, 2 travelers, SGN). Live `gemini-3.5-flash-lite` executed native function calling (`compose_itinerary`, `2` provider calls, `4,134 ms` total UI turn, `357 ms` first render) and streamed a grounded Vietnamese response.
3. **Personal Journey Workspace Bidirectional Edit:** Opened `/journey/c5058a9d-186a-49bc-91c1-cd012ab4cf31`, switched transport to simulated sleeper coach (`coach`, `ADORA Road Study`), and removed stop `osm:way/473547263`, advancing revision `1 -> 2 -> 3`.
4. **Resumed Same Gemini Conversation:** Reopened the same conversation via `[data-v2j-refine-with-ai]`; live `gemini-3.5-flash-lite` (`1` call, `2,148 ms`) received the latest authoritative Workspace revision and explicitly confirmed the simulated sleeper coach, overnight return span (`4` calendar days door-to-door for `3` days in Da Lat), and relaxed Day-1 pacing.
5. **Identity, Explicit Attach, Save & Checkout:** Registered `minh.thu.f3d4@adora.example.com` via `/register`, verified via Local Email Sink, signed in at `/login`, explicitly attached the anonymous draft via `[data-v2j-attach-btn]`, saved the journey, inspected `/account`, completed Checkout (`100,000 VND`, `ADORA-PLANNING-DEMO`, `paid_demo`, order `19baec70-6773-4241-b552-4641f0266cae`), downloaded the immutable Travel Dossier PDF (`146,532 bytes`, SHA-256 `596740fa8ddec5c6e91c4ae808d96901466a870adc2bd98e53358a6b5dac0efc`), logged out, and signed back in confirming persistence.
6. **Operations Studio & Telemetry Audit:** Super Admin inspected `/admin/customers`, `/admin/orders`, `/admin/documents` (audited admin PDF download matched SHA-256 `596740fa...` byte-for-byte), and `/admin/ai` telemetry reconciled 1:1 against the external ledger.

### 1.3 Scenario B — Second Destination (Hanoi) & Relative-Date Grounding
Recorded in `recordings/02-live-gemini-workspace-account-sync.mp4` (`1440×900`, `30 FPS`, `14.71s`, `3` provider calls) with distinct synthetic traveler `quang.minh.f3d4@adora.example.com`:
- **Turn 1 (`cuối tháng này`):** Live `gemini-3.5-flash-lite` (`3,241 ms`) recognized the ambiguous Vietnam-timezone date window (`25/12–31/12/2026`) and asked for an exact departure date instead of fabricating one.
- **Turn 2 (`20/12/2026` + opening-hours check):** Invoked `compose_itinerary` (`3,928 ms`), composed a 9-stop Hanoi heritage itinerary, and explicitly disclosed that ADORA does not guarantee real-world museum opening hours.
- Saved cleanly into Account B (`/account/journeys`).

### 1.4 Live AI Telemetry Wiring & Kill-Switch Verification
- Wired `TurnOutcome` (`orchestrator.py`), `AdminAiTelemetry` persistence (`concierge/router.py`), `/admin/ai/overview` (`ops_router.py`), and `/admin/ai/page.tsx` so real `input_tokens`, `output_tokens`, `estimated_cost_microusd`, `runtime_model`, `external_ai_spend_authorized`, and active ledger counters (`13 / 24`) display accurately without storing conversation PII.
- Verified live Admin Kill-Switch (`recordings/03-cms-publication-live-ai-telemetry.mp4`): toggling `ai.runtime_kill_switch = {"force_fallback_only": true}` immediately switched `/api/v1/concierge/status` to `admin_runtime_kill_switch_active`, forced a test turn into honest local fallback consuming **`0` Gemini provider calls**, and then restored `false` cleanly for Product Owner review.

---

## 2. Workstream B — Visual Stability (CLS Elimination) & Cold vs. Warm Transfer

**Root Cause Fixed:** Client-hydrated `/destinations/[slug]` and `/journey?destination=dalat` previously rendered short `<Suspense>` placeholders, causing `<SiteFooter />` and hero blocks to jump downward on hydration (`CLS 1.1351` and `0.8955`). Replaced with layout-matched `DestinationDetailSkeleton` and `JourneyWorkspaceSkeleton` plus `min-height: 100dvh` main containers (`v2-journey.css`, `editorial-destination-detail.tsx`, `personal-journey-workspace.tsx`, `journey/page.tsx`, `journey/[id]/page.tsx`, `destinations/[slug]/page.tsx`).

| Route & Profile | Repeat / Cache Mode | Before (V2-05) | After (V2-05C) | LCP (ms) | JS Transfer (KB) | Result |
|---|---|---:|---:|---:|---:|---|
| `/destinations/da-lat` (`1440×900`) | 5× Cold (cache disabled) | `1.1351` | **`0.0000`** (all 5) | `268–1108` | **`347.8`** | **PASS (`<= 0.1`)** |
| `/journey?destination=dalat` (`1440×900`) | 5× Cold (cache disabled) | `0.8955` | **`0.0000`** (all 5) | `420–740` | **`360.1`** | **PASS (`<= 0.1`)** |
| `/destinations/da-lat` (`1440×900`) | Warm (cache enabled) | — | **`0.0000`** | `424` | **`0.0`** (cached) | **PASS** |
| `/journey?destination=dalat` (`1440×900`) | Warm (cache enabled) | — | **`0.0000`** | `244` | **`0.0`** (cached) | **PASS** |
| `/destinations/da-lat` (`390×844` mobile) | Cold | — | **`0.0000`** (`0px` overflow) | — | `307.3` | **PASS** |
| `/journey?destination=dalat` (`390×844` mobile) | Cold | — | **`0.0000`** (`0px` overflow) | — | `285.6` | **PASS** |
| `/destinations/da-lat` (Fast 3G/4G throttled) | Cold | — | **`0.00014`** | `2536` | `198.8` | **PASS** |
| `/journey?destination=dalat` (Fast 3G/4G throttled) | Cold | — | **`0.00014`** | `5364` | `360.1` | **PASS** |
| `/`, `/destinations`, `/login`, `/admin/login` (`1440×900`) | Cold | `<= 0.0456` | **`0.0000–0.00032`** | `92–248` | `226.8–353.5` | **PASS** |

Evidence: `benchmarks/visual-stability-v2-05c.json`, `recordings/04-visual-stability-cold-navigation.mp4`, `recordings/05-final-mobile-product-experience.mp4`.

---

## 3. Workstream C — Populated Business Database Recovery Verification

Executed after Scenarios A & B populated `adora_pe01_v2_eaa83879`:
- **Nonzero Source Metrics Verified (15/15):** `users=7`, `staff_role_assignments=4`, `atelier_sessions_total=20` (`concierge=17`, `saved_journeys=3`), `atelier_messages=16`, `cms_editorial_entries=4`, `cms_catalog_publications=4`, `service_orders_total=1` (`paid_demo=1`, `100,000 VND`), `service_payment_events=1`, `service_order_journeys=1`, `audit_logs=55`, `admin_ai_telemetry=8` (`live-ai=7`).
- **Backup & Restore Execution:** `pg_dump -Fc` (`333,127 bytes`, SHA-256 `9a91b9c9...`, `479.0 ms`) restored cleanly via `pg_restore` (`965.0 ms`, exit `0`) into separate attested disposable DB `adora_pe01_v205c_restore_verify` (cleaned up afterward; original DB never overwritten). All 15 counts, customer ownership, order amounts, and `pdf_sha256` reconciled 1:1.
- **Isolated Application Recovery Proof:** Started a temporary FastAPI process (`127.0.0.1:8140`) connected solely to `adora_pe01_v205c_restore_verify`. Returning customer `minh.thu.f3d4@adora.example.com` authenticated cleanly, retrieved restored account counts (`saved_journeys=1`, `orders=1`, `paid_orders=1`, `documents=2`), and downloaded their Travel Dossier PDF with **byte-identical SHA-256 `596740fa8ddec5c6e91c4ae808d96901466a870adc2bd98e53358a6b5dac0efc`** (`pdfs/restored-db-dossier-19baec70.pdf`).
- **External Media Store Dependency (Explicitly Documented):** Admin-uploaded governed media files reside in external `ADORA_ADMIN_MEDIA_DIR` outside PostgreSQL; production disaster recovery must snapshot/replicate that directory/object store in lockstep with PostgreSQL backups.

---

## 4. Workstream D — Targeted Security, Mutation RBAC & Cache Integrity Closure

1. **Administrative Mutation RBAC Matrix (`38/38` checks passed):** Added `test_v2_05c_admin_mutation_authorization_matrix` (exported to `verification/admin-mutation-rbac-matrix.json`) proving positive & negative authorization for staff creation, role reassignment, immediate `401` revocation of prior staff JWTs (`tokens_valid_after`), self-escalation prevention (`403`), serialized `FOR UPDATE` last-Super-Admin lock (`409` on `ops_router.py:_count_other_active_super_admins`), customer suspend/reactivate + token rejection, CMS optimistic concurrency (`409`), distinct-reviewer self-approval rejection (`403`), governed media publish/withdraw RBAC, AI config/kill-switch/protected settings, `paid_demo` immutability (`409`), least-privilege admin PDF downloads (`content_editor` & `customer_support` `403`, `operations_manager` `200` + SHA match), and append-only audit logs (`405`).
2. **Immutable Dataset Cache Integrity Audit (`test_v2_05c_immutable_dataset_cache_integrity`):** Upgraded `get_cached_knowledge()` and `build_editorial_catalog()` (`editorial_catalog.py`) from a single path check to a thread-safe multi-file `(mtime_ns, ctime_ns, size, ino)` fingerprint across all 5 pinned batch/parent files plus 2 discovery fixture files. Verified on an isolated disposable copy outside Git that tampering with `curated/entities.json` while keeping `manifests/batch.json` untouched immediately triggers fail-closed SHA-256 revalidation (`HTTP 503`), while atomic `os.replace` recovers cleanly and concurrent multi-thread reads remain tear-free.
3. **Two-Process Multi-Worker Consistency (`8134` vs `8141`):** Re-verified live CMS publish, rollback, and kill-switch propagation across two separate OS processes (`verification/multi-worker-consistency-v2-05c.json`).

---

## 5. Workstream E — Performance & Full Offline Regression Summary

- **Dataset Cache Microbenchmark:** Cold `get_cached_knowledge()` `106.67 ms` -> Warm multi-file fingerprinted hit **`0.19 ms`** (**`561.4×` speedup**); warm `build_editorial_catalog()` **`0.13 ms`** (`benchmarks/performance-v2-05c.json`).
- **Live Single-Worker Endpoints (`8134`, local Windows Docker Desktop WSL2 loopback):** `/api/v1/health` p50 `1.72 ms`; pooled 60-request concurrent burst (`concurrency=10`) on `/api/v1/concierge/destinations/da-lat` completed `60/60` `200 OK` at `35.17 req/s` (`0%` error rate).
- **Full Regression Suite (All Executed & Raw Logs Saved in `docs/reports/evidence/V2-05C/logs/`):**
  - `ruff check services/api/app services/api/tests`: **PASS** (`0` errors)
  - `mypy services/api/app`: **PASS** (`0` issues across `114` source files)
  - `pytest tests/test_v2_05c_closure.py -v`: **PASS** (`3/3` passed)
  - `pytest -q` (full backend suite): **PASS** (`541 passed, 0 failed, 15 cloud-bootstrap skipped`)
  - `pnpm api:generate` & `@adora/api-client build`: **PASS**
  - `@adora/web typecheck` & `@adora/web lint`: **PASS** (`0` errors)
  - `@adora/web test`: **PASS** (`82/82` passed)
  - `pnpm --filter @adora/web build`: **PASS** (`64/64` routes compiled, raw log saved in `logs/web-production-build.log`)

---

## 6. Focused Live Browser Recordings & Review Package

All 5 real-time 30 FPS H.264 MP4 recordings (`+faststart`, FFmpeg decode-verified) are packaged in `docs/reports/evidence/V2-05C/ADORA_V2_05C_FINAL_REVIEW_PACKAGE.zip`:
1. `recordings/01-final-live-integrated-lifecycle.mp4` (`1440×900`, `45.62s`, `17.6 MB`) — Continuous Scenario A live Gemini lifecycle.
2. `recordings/02-live-gemini-workspace-account-sync.mp4` (`1440×900`, `14.71s`, `5.8 MB`) — Scenario B Hanoi relative-date clarification, native tool call, grounding honesty & account sync.
3. `recordings/03-cms-publication-live-ai-telemetry.mp4` (`1440×900`, `7.59s`, `2.3 MB`) — Operations Studio live AI telemetry reconciled against V2-05C ledger & live kill-switch verification.
4. `recordings/04-visual-stability-cold-navigation.mp4` (`1440×900`, `30 FPS`) — Cache-disabled cold navigation demonstrating zero-jump `CLS = 0.0000` across `/destinations/da-lat` and `/journey?destination=dalat`.
5. `recordings/05-final-mobile-product-experience.mp4` (`390×844`, `30 FPS`) — Responsive mobile experience with `0px` horizontal overflow and `CLS = 0.0000`.
