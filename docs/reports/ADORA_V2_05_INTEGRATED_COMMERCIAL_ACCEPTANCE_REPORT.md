# ADORA V2-05 — Integrated Commercial Experience Acceptance Report

**Phase:** ADORA V2-05 — Final Integrated Commercial Experience Acceptance  
**Branch:** `feature/adora-v2-commercial-product`  
**Authoritative Baseline (V2-04 HEAD):** `6e065acd4b684cc8877115dffab7e47c060144d6`  
**Clean Showcase Runtime:** `F:\Coding\Adora System Mega Project\v2-05-showcase-20261201` (`http://127.0.0.1:3137` / `http://127.0.0.1:8132`)  
**Alembic Schema Head:** `0007_admin_operations` (47 tables, 505 columns)  
**Protected Archive SHA-256 (`docs/reports/assets/unrestricted-creative.zip`):** `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b` (verified untouched)

---

## 1. Executive Verdict & Readiness Separation

### Overall V2-05 Acceptance Verdict

> **`ADORA V2 — INTEGRATED / MATERIAL ACCEPTANCE GAPS REMAIN`**

**Why this exact honest verdict is issued:**
All offline engineering, multi-worker runtime hardening, full catalog coverage, security/RBAC verification (`196/196`), performance optimization (`8.0×` latency drop, `21.1×` burst throughput gain), backup/restore verification (`exact_match: true`), backend/frontend regression (`538` backend passed / `82` web unit tests passed / `64` Next.js production routes), 6-width responsive audit (`30/30`), and 10 live browser H.264 MP4 recordings **passed with zero failures, zero console errors, and zero uncaught page exceptions**.

However, **one material V2-05 acceptance gate intentionally remains open pending explicit Product Owner authorization**:
- **Fresh V2-05 Live Gemini External-API Verification:** Per Section 4 of the V2-05 charter, no new external Gemini spend budget was granted by the V2-05 prompt, and historical V2-01C/V2-02C live Gemini runs may not be substituted as V2-05 live proof. Consequently, `ADORA_GEMINI_ENABLED=false` and `ADORA_CONCIERGE_AI_ENABLED=false` were enforced throughout V2-05 (`0` external calls, `\$0.00` spend), and recordings `02`, `03`, and `07` exercised the deterministic fallback concierge path.

### Separate Environment Readiness Ratings

| Target Environment | Verdict | Rationale |
|---|---|---|
| **Internal Local Showcase & Product Owner Review** | **READY** | Clean disposable runtime (`v2-05-showcase-20261201`), zero synthetic test markers on public customer pages, verified end-to-end flows across Customer + Admin Operations Studio, 10 real-time H.264 MP4 recordings, and verified PostgreSQL backup/restore. |
| **Controlled External / Closed Pilot Trial** | **CONDITIONAL (Not Yet Ready)** | Requires: (1) explicit V2-05 live Gemini external-API acceptance run; (2) TLS + managed cloud PostgreSQL/Redis + real transactional email delivery (SPF/DKIM/DMARC); (3) client-hydration CLS elimination on `/destinations/[slug]` and `/journey`; (4) formal operator runbooks & alerting. |
| **Public Commercial Production** | **NOT READY** | Explicitly out of V2 local scope: requires real payment gateway integration (replacing `isolated-demo-payment-v1`), real carrier/hotel supply contracts (replacing simulated transport/accommodation), legal/tax invoicing, independent third-party penetration testing, KMS secret rotation, and production WAF/SLA operations. |

---

## 2. Proposed V2-05 Live Gemini Authorization Request (For Product Owner Approval)

If the Product Owner wishes to close the single remaining V2-05 live AI acceptance gate in a targeted follow-up pass:

- **Model:** `gemini-3.5-flash-lite` (or Owner-designated equivalent)
- **Max external calls:** `24` calls
- **Token caps:** `80,000` input tokens / `16,000` output + thinking tokens
- **Hard spend ceiling:** `\$2.00 USD`
- **Validity window:** `24 hours` from Owner grant
- **Ledger & verification scope:** Dedicated V2-05 ledger covering live Gemini multi-turn conversation -> native tool calling -> Personal Journey Workspace sync -> CMS-published editorial grounding -> prompt-injection resilience -> live budget telemetry in `/admin/ai`.

---

## 3. Concrete V2-05 Defects Audited, Remediated & Verified

| ID | Area | Root Cause Discovered in Step 1 Audit | V2-05 Remediation | Verification Proof |
|---|---|---|---|---|
| **DEF-01** | Multi-Worker CMS Consistency | `services/api/app/modules/admin/runtime_catalog.py` cached `PublishedRuntimeOverlay` using process-local `_CACHE_GENERATION` globals; separate uvicorn workers served stale snapshots/media/kill-switch state indefinitely. | Replaced process-local generation check with a single PostgreSQL-authoritative watermark query (`_WATERMARK_QUERY`) hashing active publication, published media, transport templates, accommodation areas, active AI config, and `ai.runtime_kill_switch`. | `test_v2_05_multi_worker_cms_cache_consistency_and_workspace_overlay` + true two-process uvicorn test (`8138` -> `8139`): **1st-request** propagation in `116.38 ms` (publish) and `62.10 ms` (rollback). |
| **DEF-02** | CMS Knowledge Coverage Truncation | `apps/web/src/app/admin/knowledge/page.tsx` fetched `limit: 60` and rendered `.slice(0, 40)`, obscuring 110 of 170 national discovery entries and all 407 pilot activities from direct CMS browsing. | Added `GET /api/v1/admin/knowledge/coverage` and `GET /api/v1/admin/knowledge/pilot-places`, allowed `entity_scope="poi"` to inherit baseline ODbL-1.0 provenance for any of the 407 baseline activities, updated `/api/admin` static allowlist, and upgraded `/admin/knowledge` with 34-province filter, pagination over all 170 entries, and a dedicated **Hoạt động thí điểm (407)** tab. | `test_v2_05_full_catalog_coverage_and_cms_concurrency` + `cms-coverage-audit.json` (`34` units, `170` = `44` settlements + `126` attractions, `407` pilot = `215` Hanoi + `138` Da Nang–Hoi An + `54` Da Lat) + visual inspection of `06-admin-knowledge-170-baseline.png` & `06-admin-knowledge-407-pilot.png`. |
| **DEF-03** | Broken Hero Image on Governed Media Publish + Stale Media Cache | Next.js 16 `<Image>` rejected local query-string media URLs (`/api/customer/concierge?action=media&id=...`) with HTTP 400; media endpoints also sent `Cache-Control: public, max-age=300`, leaving archived media cached for 5 minutes. | Passed `unoptimized={hero.startsWith("/api/")}` in `editorial-destination-detail.tsx` & `national-destination-discovery.tsx`, surfaced governed attribution text, and changed both `/api/v1/concierge/media/{id}` and `/api/customer/concierge?action=media` to `Cache-Control: no-store`. | Recording `07` + `07-dalat-detail-after-cms-publish.png`: **0 broken images** on `/destinations` and `/destinations/da-lat` after live PNG upload/publish; immediate `404` on archive. |
| **DEF-04** | Workspace Missing Published CMS Transport & Accommodation Overlay | `mutate_journey_workspace` did not pass `PublishedRuntimeOverlay` to `apply_workspace_mutation`, so Workspace mutations could not validate/select CMS-published transport templates or reflect published CMS accommodation guidance. | Loaded `overlay = await load_published_runtime_overlay(session)` in `mutate_journey_workspace`, wired `overlay` into `apply_workspace_mutation` and `ConciergeToolRegistry`, validated `transport_id` via `_transport_options_with_overlay`, and ensured `canvas.selected_transport` honors `cms:` transport IDs. | `test_v2_05_multi_worker_cms_cache_consistency_and_workspace_overlay` verifies live Workspace selection of `cms:mw-coach-*:v1` and CMS accommodation area label application. |
| **DEF-05** | Newly Rendered Travel Dossier Labels & Small-Screen Account Density | Newly rendered `pack_html` displayed raw hub/place IDs (`hub:DLI`, `osm:way/...`) in leg references without Vietnamese names; mobile `<640px` Account filter chips/cards were slightly wide on `360px`. | Updated `pack_html` (affecting only newly rendered PDFs; historical stored `pdf_bytes` remain byte-immutable) to resolve human-readable Vietnamese hub/place names alongside exact source IDs (`{name} ({code} · {ref_id})`), and tightened `<640px` responsive rules in `v2-account.css`. | `test_presentation_refinement.py` + `test_v2_05_commerce_idempotency_idor_and_dossier_immutability` + visual inspection of `responsive-360-account.png` & `08-mobile-account.png` (`0px` overflow). |

---

## 4. Security, RBAC & Data Integrity Verification

- **Complete Role × Endpoint × Action Matrix (`verification/rbac-endpoint-verification.json`):** **`196 / 196` checks passed** across 21 protected admin read routes × 9 principals (`unauthenticated`, `customer`, `customer_scoped_admin`, `suspended_staff`, `revoked_session_staff`, `super_admin`, `operations_manager`, `content_editor`, `customer_support`) plus 7 mutation hard-gates (editor cannot publish `403`; support cannot draft CMS `403`; reserved `super_admin` role immutable `403`; ops cannot mutate roles `403`; `commerce.demo_boundary` & `email.delivery_boundary` locked `403`; `DELETE /api/v1/admin/audit` rejected `405`).
- **Financial & Document Immutability:** HMAC-signed server quotes (`ADORA-PLANNING-DEMO`, `100,000 VND`), tampered quote rejected (`422`), idempotent checkout confirmed, tampered payment event token rejected (`422`), payment replay on `paid_demo` rejected (`409`), Super Admin cancel on `paid_demo` rejected (`409`), IDOR order & PDF access rejected (`404`), PostgreSQL write-once trigger `adora.guard_order_journey()` enforced, and Customer vs. Admin audited Travel Dossier PDF download produced **byte-identical SHA-256** (`f40bf579f3f170d9046ec1e29962de00d43d26d715006d973e0fa70659c77518`, `145,366` bytes).
- **Static Secret Scan (`verification/security-findings.json`):** `395` source files scanned across `apps/`, `services/`, `packages/`, `scripts/`; **`0` secret pattern hits**.

---

## 5. Performance Engineering (Measured Before vs. After)

### Bottleneck Identified & Fixed (Workstream E)
Baseline profiling on `v2-05-showcase-20261201` revealed that V2 catalog endpoints re-invoked `demo_planning.router.get_knowledge()` on every HTTP request, re-reading and SHA-256 rehashing the external dataset (~190–220 ms/request) and rebuilding the 170-entry editorial catalog from scratch.

Without modifying any pinned `demo_planning/*.py` files, we added:
1. `get_cached_knowledge()` in `concierge/editorial_catalog.py` keyed by `(resolved_workspace_path, manifest_mtime_ns)` so cold loads and any workspace change still run full `demo_planning.knowledge.load()` integrity validation while warm requests avoid redundant disk I/O.
2. Watermark-keyed catalog caching in `build_editorial_catalog()` keyed by `(knowledge.manifest_sha256, overlay.watermark, publication_version, publication_sha256)` — preserving instant cross-worker invalidation on every CMS publish/rollback.

### Backend Latency & Throughput Comparison (`benchmarks/performance-baseline-and-final.json`)

| Endpoint / Workload | Baseline p50 / p95 (ms) | Optimized p50 / p95 (ms) | Improvement | Error Rate |
|---|---|---|---|---|
| `GET /api/v1/concierge/destinations` (170 / 34 units) | 211.89 / 289.46 | **25.71 / 36.31** | **8.0× faster p95** | 0.0% |
| `GET /api/v1/concierge/destinations/da-lat` | 217.06 / 291.05 | **22.39 / 33.95** | **8.6× faster p95** | 0.0% |
| `POST /api/v1/concierge/conversations/{id}/workspace` | 228.38 / 305.94 | **53.97 / 68.75** | **4.5× faster p95** | 0.0% |
| `GET /api/v1/concierge/status` | 209.31 / 263.41 | **28.08 / 46.13** | **5.7× faster p95** | 0.0% |
| `GET /api/v1/admin/knowledge/coverage` | 214.35 / 291.09 | **34.27 / 49.92** | **5.8× faster p95** | 0.0% |
| `GET /api/v1/admin/knowledge/catalog?limit=50` | 227.25 / 286.34 | **30.35 / 48.48** | **5.9× faster p95** | 0.0% |
| `GET /api/v1/admin/knowledge/pilot-places?limit=40` | 207.08 / 286.16 | **19.19 / 41.33** | **6.9× faster p95** | 0.0% |
| 10-Worker Concurrent Burst (50 requests) | `4.54 req/s` (p95 `2467.04 ms`) | **`95.66 req/s`** (p95 **`181.26 ms`**) | **21.1× throughput** | 0.0% |
| Two-Process Multi-Worker Publish Propagation (`8138` -> `8139`) | `254.87 ms` (1st req) | **`116.38 ms`** (1st req) | **2.2× faster** | 0.0% |
| Two-Process Multi-Worker Rollback Propagation (`8138` -> `8139`) | `244.02 ms` (1st req) | **`62.10 ms`** (1st req) | **3.9× faster** | 0.0% |

### Frontend Lab Metrics (8 Key Routes, Chromium `1440×900`)

| Route | TTFB (ms) | DCL (ms) | LCP (ms) | CLS | Long Tasks | Broken Images | Overflow |
|---|---:|---:|---:|---:|---:|---:|---:|
| `/` | 3.4 | 81.4 | 116 | 0.0003 | 0 | 0 | 0 px |
| `/destinations` | 2.7 | 26.2 | 60 | 0.0016 | 0 | 0 | 0 px |
| `/destinations/da-lat` | 3.1 | 40.2 | 404 | **1.1351*** | 0 | 0 | 0 px |
| `/journey?destination=dalat` | 1.8 | 13.7 | 324 | **0.8955*** | 0 | 0 | 0 px |
| `/login` | 1.2 | 9.4 | 44 | 0.0456 | 0 | 0 | 0 px |
| `/account` | 3.0 | 13.4 | 32 | 0.0456 | 0 | 0 | 0 px |
| `/admin/login` | 1.8 | 12.2 | 44 | 0.0000 | 0 | 0 | 0 px |
| `/admin` | 2.1 | 15.4 | 124 | 0.0001 | 0 | 0 | 0 px |

*\*Honest Frontend CLS Disclosure:* `/destinations/da-lat` (`CLS 1.1351`) and `/journey?destination=dalat` (`CLS 0.8955`) show elevated Cumulative Layout Shift because both pages render a short client-side loading skeleton (`h-80`) before hydrating fetched API data into full editorial layouts. Moving initial detail/workspace data fetches to Next.js Server Components or matching skeleton aspect heights is documented as a concrete post-V2 frontend optimization before external pilot launch.

---

## 6. Backup & Restore Verification (`verification/backup-restore-verification.json`)

- **Command Path:** `pg_dump -U adora -d adora_pe01_v2_5ca94686 -Fc` (`166,661` bytes in `276.69 ms`) -> `pg_restore --no-owner --no-privileges --exit-on-error` into isolated disposable DB `adora_pe01_v205_restore_verify` (`545.78 ms`) -> schema/row/SHA-256 reconciliation -> temporary restore DB dropped cleanly.
- **Reconciliation Result:** **`exact_match: true`** (`47` tables, `505` columns, `0007_admin_operations`, exact row counts and `pdf_sha256_manifest` match).

---

## 7. Automated Regression & 10 Live Browser Recordings Summary

### Regression Suite Results (Raw Logs under `docs/reports/evidence/V2-05/logs/`)
- **Backend `ruff check app tests`:** `All checks passed!`
- **Backend `mypy app`:** `Success: no issues found in 114 source files`
- **Backend `pytest -q`:** **`538 passed, 0 failed, 15 skipped`** (15 skipped = explicitly gated cloud-bootstrap A2 tests)
- **Web `typecheck`:** `0 errors`
- **Web `lint`:** `0 errors` (16 pre-existing `no-img-element` warnings in V1 creative-lab)
- **Web `test`:** **`82 passed, 0 failed`**
- **Web `build`:** **`64 / 64` routes compiled cleanly**
- **6-Width Responsive Matrix (`360, 390, 768, 1024, 1440, 1920 px` × 5 routes):** **`30 / 30` passed** (`0 px` overflow, `0` broken images, `0` console errors, `0` uncaught exceptions).

### 10 Live Browser Recordings (`docs/reports/evidence/V2-05/recordings/`)
All 10 recordings were captured live via Chrome DevTools Protocol (`Page.startScreencast` + JPEG polling), encoded at **1:1 real-time wall-clock pacing** (zero artificial acceleration) to `24 fps` CFR H.264 MP4 (`h264_mf`, `yuv420p`, `+faststart`), and decode-verified via `ffmpeg -v error -i <file> -f null -`.

| # | Filename | Resolution | Real Duration | Measured Capture FPS | Stream FPS | AI Mode Disclosure |
|---|---|---|---:|---:|---:|---|
| 01 | `01-cinematic-homepage-and-concierge.mp4` | `1440×900` | 13.01 s | 39.58 fps | 24 fps | UI / Modal launch |
| 02 | `02-live-gemini-to-journey-workspace.mp4` | `1440×900` | 9.73 s | 35.03 fps | 24 fps | **Fallback** (no V2-05 live Gemini grant) |
| 03 | `03-workspace-edit-and-ai-resume.mp4` | `1440×900` | 9.85 s | 32.80 fps | 24 fps | **Fallback** (no V2-05 live Gemini grant) |
| 04 | `04-authentication-and-personal-account.mp4` | `1440×900` | 19.65 s | 30.94 fps | 24 fps | Local Email Sink |
| 05 | `05-checkout-payment-and-travel-dossier.mp4` | `1440×900` | 7.32 s | 28.81 fps | 24 fps | Simulated payment (`paid_demo`) + real PDF |
| 06 | `06-admin-operations-and-rbac.mp4` | `1440×900` | 16.79 s | 24.59 fps | 24 fps | Super Admin + Support RBAC |
| 07 | `07-cms-publication-to-customer-and-ai.mp4` | `1440×900` | 12.94 s | 18.54 fps | 24 fps | Live CMS + Media publish/archive (**Fallback** AI) |
| 08 | `08-mobile-customer-experience.mp4` | `390×844` | 12.47 s | 31.61 fps | 24 fps | Mobile `0px` overflow |
| 09 | `09-full-integrated-customer-lifecycle.mp4` | `1440×900` | 13.03 s | 22.65 fps | 24 fps | End-to-end persistence across re-login |
| 10 | `10-final-product-motion-showcase.mp4` | `1440×900` | 18.17 s | 24.54 fps | 24 fps | Clean final showcase tour |
