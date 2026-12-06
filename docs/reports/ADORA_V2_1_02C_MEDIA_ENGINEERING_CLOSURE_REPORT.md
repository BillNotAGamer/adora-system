# ADORA V2.1-02C — Media Engineering Closure Report

**Milestone:** ADORA V2.1-02C — Media Engineering Closure  
**Scope:** Targeted engineering closure of the three independent review findings (`M-01`, `M-02`, `M-03`) from ADORA V2.1-02  
**Branch:** `feature/adora-v2.1-commercial-integrations`  
**Parent Commit:** `7451e86197daf53877f60d88b8f4297982c2ff93` (`feat(v2.1): integrate Cloudflare R2 and governed media library`)  
**Frozen `main` (untouched):** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9`  
**Immutable Release Tag (untouched):** `v2.0.0-internal.1` (`f4fea87ffca5741065a96dc85773375871c9db56`)  
**Schema Revision (unchanged):** `0010_cloud_media_assets` (`53` tables, `622` columns)  
**External Service Operations Executed in V2.1-02C:** **0 Cloudflare R2 · 0 Brevo Live Email · 0 Gemini AI**

---

## 1. Executive Verdict

> **VERDICT: `ADORA V2.1-02 — TECHNICALLY READY / R2 RECONCILIATION PENDING`**

All three engineering defects identified during independent review of V2.1-02 have been remediated and verified in code, automated tests, and local-storage browser execution:

- **M-01 (`CLOSED — PASS`):** Eliminated the `react-hooks/set-state-in-effect` ESLint error in `PersonalJourneyWorkspace` using idiomatic slug-derived render state plus `AbortController` and monotonic sequence cancellation (zero `eslint-disable` suppressions). `pnpm --filter @adora/web lint` now exits `0` with `0` errors and `16` pre-existing warnings (`0` new warnings), backed by `6` new lifecycle unit tests (`90/90` web tests passing).
- **M-02 (`CODE HARDENED — R2 RECONCILIATION PENDING`):** Forensically reconciled both historical V2.1-02 R2 campaigns without modifying the original ledgers or invoking Cloudflare R2. Hardened `campaign_ledger.py`, `storage.py`, `service.py`, `config.py`, and `scripts/v2_local_runtime.py` to separate reservation, confirmation, pre-transmission failure, and ambiguous outcomes; fixed a discovered botocore retry misconfiguration (`max_attempts=1` → `total_max_attempts=1`); eliminated the misleading Python `all([]) == True` cleanup bug; and added a file-locked single-campaign authorization registry. Because V2.1-02C strictly prohibits new R2 operations and persistent historical evidence does not prove `404` absence for the `2` failed/ambiguous `PutObject` attempts in Campaign 1, final R2 prefix cleanliness remains honestly pending a minimal `2`-call read-only `HeadObject` verification upon explicit authorization.
- **M-03 (`CLOSED — PASS`):** Closed the discovered `transport_local` (`mode:local`) customer delivery contract gap by exposing `local_transfer_media` in `editorial_catalog.py` and rendering it with illustrative disclosure in `EditorialDestinationDetail` and `PersonalJourneyWorkspace`. Verified distinct synthetic local-backed assets across all `6` entity types (`7` test slots covering both national discovery and pilot cluster destinations, activity, flight, coach, local transfer, and accommodation) across all `10` lifecycle/isolation checks, plus optimistic concurrency (`409` + loser orphan cleanup), cross-worker PostgreSQL watermark cache invalidation, partial batch upload handling, mid-upload storage fault rollback, and local runtime restart persistence.

---

## 2. Baseline & Governance Verification

| Invariant | Verified Value | Status |
|---|---|---|
| Development branch | `feature/adora-v2.1-commercial-integrations` | Preserved |
| Starting HEAD / parent commit | `7451e86197daf53877f60d88b8f4297982c2ff93` | Verified |
| Frozen `main` branch | `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9` | Untouched |
| Immutable release tag `v2.0.0-internal.1` | `f4fea87ffca5741065a96dc85773375871c9db56` | Untouched |
| Database migration head | `0010_cloud_media_assets` (`53` tables, `622` columns, `9` composite FKs, `16` critical indexes) | Unchanged (`alembic check` clean) |
| Protected archive `docs/reports/assets/unrestricted-creative.zip` | `1,029,524` bytes · SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b` | Untouched & unstaged |
| Cloudflare R2 operations in V2.1-02C | `0` (`MEDIA_STORAGE_PROVIDER=local`, `R2_ENABLED=false`, `R2_LIVE_TEST_ENABLED=false`) | Enforced |
| Brevo live emails in V2.1-02C | `0` (`EMAIL_DELIVERY_MODE=local_sink`, `BREVO_LIVE_TEST_ENABLED=false`) | Enforced |
| Gemini AI calls in V2.1-02C | `0` (`ADORA_GEMINI_ENABLED=false`) | Enforced |

---

## 3. M-01 Closure — React Hook Lifecycle & Stale Media Prevention

### Root Cause
In `apps/web/src/components/journey/personal-journey-workspace.tsx` (line 394), `useEffect` previously called `setGovernedMedia(null)` synchronously whenever `activeClusterKey` resolved to `null`, triggering ESLint error `react-hooks/set-state-in-effect` (exit code `1`) and risking a brief stale-destination image flash while switching between destination clusters.

### Remediation
- Extracted pure parsing, slug-matching state selection, and abortable request control into [workspace-governed-media.ts](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/components/journey/workspace-governed-media.ts):
  - `resolveDestinationSlug(clusterKey)` maps pilot cluster keys to destination slugs cleanly.
  - `selectGovernedMediaForSlug(entry, activeSlug)` derives `governedMedia` during render so any destination switch or cleared cluster immediately yields `null` without calling `setState` synchronously inside `useEffect`.
  - `createGovernedMediaLoader(fetchFn)` pairs `AbortController` with a monotonic sequence counter (`latestRequestId`) so rapid destination switching and component unmount abort in-flight requests and ignore late/out-of-order responses.
- Updated [personal-journey-workspace.tsx](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/components/journey/personal-journey-workspace.tsx) to store slug-tagged `{ slug, data } | null` state and subscribe via `createGovernedMediaLoader` inside `useEffect` (`0` ESLint suppressions).
- Added `6` focused lifecycle regression tests in [workspace-governed-media.test.ts](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/components/journey/workspace-governed-media.test.ts) covering cluster resolution, immediate stale-media clearing, `transport_local` parsing, out-of-order completion rejection, rapid switching + unmount abort, and missing/withdrawn fallback.

### Verification Evidence
- `pnpm --filter @adora/web lint` (`logs/web-lint.log`): **exit `0`**, **`0` errors**, `16` pre-existing `@next/next/no-img-element` warnings in `creative-lab/` (`0` new warnings).
- `pnpm --filter @adora/web test` (`logs/web-test.log`): **`90` passed, `0` failed** (`84` prior + `6` new M-01 tests).
- Real Chrome verification (`verification/local-browser-closure-audit.json`): navigating Da Lat workspace → Ha Noi workspace confirmed zero Ha Noi leakage onto Da Lat (`dalat_no_hanoi_leak: true`), exact Ha Noi governed hero rendering (`hanoi_hero_matched: true`), and `0` console/page errors.

---

## 4. M-02 Closure — Forensic R2 Campaign Reconciliation & Accounting Hardening

### 4.1 Historical Ledgers Preserved Unmodified
Both original V2.1-02 ledger files outside the Git repository were audited read-only and remain bit-for-bit untouched:

| Campaign ID | Ledger File | Bytes | Last Modified (UTC) | SHA-256 | Modified in V2.1-02C |
|---|---|---:|---|---|---|
| `adora-v2-1-02-r2-20261206` | `adora-v2-1-02-r2-20261206-ledger.json` | `2,159` | `2026-12-06T10:28:08.3833934Z` | `455f5979f673d64f6e979a70307ac3c9cfb5ccb527efe00d9f1dfbf93d3dff92` | `false` |
| `adora-v2-1-02-r2-20261206-run2` | `adora-v2-1-02-r2-20261206-run2-ledger.json` | `20,164` | `2026-12-06T10:29:32.1470497Z` | `2252aa7c5e2e879c625191f718c437a77030d149a44a0ec1587026faf734d34d` | `false` |

### 4.2 Side-by-Side Campaign Accounting & Authorization Discrepancy
V2.1-02 authorized one bounded live verification campaign (`<= 3` source images, `<= 20` newly created objects, `<= 25 MiB` uploaded, `<= 100` API attempts). **Authorization Discrepancy Acknowledged:** after Campaign 1 stalled on HTTPS proxy `Expect: 100-continue` handling, a second campaign (`adora-v2-1-02-r2-20261206-run2`) plus `5` ad-hoc unlogged diagnostic calls (`1` `HeadObject` on Campaign 1 key #1 + `4` calls for `verification/adora-v2-1-02-r2-20261206/diag-probe.txt`) were executed without a separate written authorization. Combined usage remained under the raw `20`-object / `25 MiB` / `100`-attempt ceilings, but opening a second campaign under one authorization and running unlogged diagnostic calls violated single-campaign ledger discipline.

| Metric | Campaign 1 (`...-20261206`) | Campaign 2 (`...-20261206-run2`) | Unlogged V2.1-02 Diagnostics | Combined Total |
|---|---:|---:|---:|---:|
| Source image reservations | `2` (`1` distinct file `01-hanoi-heritage-v1.jpg`, `110,862 B`) | `2` (`2` distinct files: `v1` `110,862 B`, `v2` `128,774 B`) | `1` (`diag-probe.txt`, `12 B`) | `4` ledger reservations (`2` distinct images) + `1` probe |
| `PutObject` reservations | `2` | `8` | `2` (`1` failed + `1` succeeded) | `10` ledger (`12` incl. probe) |
| Confirmed created objects | `0` | `8` | `1` (`diag-probe.txt`) | `8` ledger (`9` incl. probe) |
| Failed / ambiguous `PutObject` keys | `2` (**UNRESOLVED**) | `0` | `0` | `2` (**UNRESOLVED**) |
| Deleted & `404`-verified objects | `0` | `8` | `1` (`diag-probe.txt` deleted, unlogged) | `8` ledger-verified |
| Reserved bytes | `221,724` | `357,024` | `12` | `578,748` ledger (`578,760` incl. probe) |
| Confirmed uploaded bytes | `0` | `357,024` | `12` | `357,024` ledger (`357,036` incl. probe) |
| Ledger-recorded API attempts | `4` (`2` preflight + `2` failed puts) | `42` (`1` preflight + `8` puts + `17` gets + `8` deletes + `8` heads) | `5` (`1` head + `2` puts + `1` get + `1` delete) | `46` ledger + `5` unlogged (+ up to `2` hidden botocore retries in Campaign 1 = `53` max wire attempts vs `100` cap) |
| Recomputed honest cleanup verdict | **`RECONCILIATION_REQUIRED`** | **`VERIFIED_CLEAN`** | Unlogged | **`RECONCILIATION_REQUIRED`** |

### 4.3 Forensic Root-Cause Findings & Code Hardening
1. **Botocore Retry Misconfiguration Found & Fixed (`storage.py`):** Offline unit testing revealed that `Config(retries={"max_attempts": 1, "mode": "standard"})` in botocore configures **1 retry after the initial attempt** (`total_max_attempts: 2`), which mathematically explains why both Campaign 1 `PutObject` failures lasted `~30.4 s` (`30,387 ms` and `30,417 ms`) against `read_timeout=15 s` (`2 × ~15.2 s`). Updated [storage.py](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/media/storage.py) to `Config(retries={"total_max_attempts": 1, "mode": "standard"})` and pinned this exact invariant in `test_v2_1_02c_media_closure.py`.
2. **Separated Ledger Lifecycle States (`campaign_ledger.py`, `storage.py`, `service.py`):** Upgraded [campaign_ledger.py](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/media/campaign_ledger.py) to schema v2, explicitly tracking `objects_reserved_count`, `objects_confirmed_created_count`, `objects_failed_before_send_count`, `objects_ambiguous_count`, `bytes_reserved`, `bytes_confirmed_uploaded`, `distinct_source_sha256s`, `ambiguous_objects`, and per-attempt outcomes (`reserved`, `confirmed_successful`, `failed_before_transmission`, `ambiguous`, `not_found`). `CloudflareR2MediaStorage` now classifies `NoCredentialsError` / `4xx` as `failed_before_transmission` and `ConnectionClosedError` / `ReadTimeoutError` / `EndpointConnectionError` / `5xx` as `ambiguous`.
3. **Eliminated Misleading `all([]) == True` Cleanup Reporting (`campaign_ledger.py`, `v2_local_runtime.py`):** Added `compute_cleanup_summary()` (also backward-compatible with v1 ledgers) so `all_cleaned_verified_absent` is strictly `False` whenever any confirmed or ambiguous write key lacks verified `404` absence or when zero writes were attempted (`NO_WRITES_ATTEMPTED` / `RECONCILIATION_REQUIRED` / `VERIFIED_CLEAN`). Updated `cmd_close_r2_campaign` in [v2_local_runtime.py](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/scripts/v2_local_runtime.py) to reconcile all unresolved keys (confirmed + ambiguous) and report `cleanup_verdict` and `unresolved_keys`.
4. **Single-Campaign Authorization Guard (`campaign_ledger.py`, `config.py`, `v2_local_runtime.py`):** Added optional `authorization_id` (`--r2-authorization-id` / `R2_LIVE_AUTHORIZATION_ID`) enforced via a file-locked external registry (`r2-campaign-registry.json`) that refuses to open a second `campaign_id` under an already-bound authorization.

### 4.4 Exact Unresolved R2 Objects & Proposed Minimal Reconciliation Plan (NOT Executed in V2.1-02C)
Because zero R2 operations were permitted in V2.1-02C, **`2` Campaign 1 object keys** remain conservatively **UNRESOLVED**:

| # | Sanitized R2 Object Key (Bucket `adora-system`) | Ledger Seq | Reserved Bytes | Historical Outcome | Persistent `404` Proof in Ledger? |
|---|---|---:|---:|---|---|
| 1 | `verification/adora-v2-1-02-r2-20261206/private/destination/ha-noi/ea658199c253465eb37b3f865e903ab2/v1/original.jpg` | `2` | `110,862` | Timed out after `30,387 ms` (`Expect: 100-continue` stall) | **No** (ad-hoc diagnostic `HeadObject` returned `404` during V2.1-02, but was not persisted to Campaign 1's ledger) |
| 2 | `verification/adora-v2-1-02-r2-20261206/private/destination/ha-noi/f0e2d8a705094196905e2da2cb186b27/v1/original.jpg` | `4` | `110,862` | Failed after `30,417 ms` (`ConnectionClosedError`) | **No** (never `HeadObject`-checked) |

**Proposed Minimal Reconciliation Allowance (awaiting explicit owner authorization):**
- **Minimum read-only verification:** **`2` `HeadObject` requests** (one per key above).
- **Conditional cleanup authorization needed?** **Yes, conditionally ONLY if either `HeadObject` returns `200 OK`:** up to `2` `DeleteObject` + `2` post-delete `HeadObject` requests (`2` total requests if both return `404`; maximum `6` total requests worst case).

---

## 5. M-03 Closure — Comprehensive 6-Entity Association & Consistency Matrix (Local Storage Only)

### 5.1 Contract Gap Closed (`transport_local`)
During M-03 audit, `get_destination_detail()` in [editorial_catalog.py](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/concierge/editorial_catalog.py) was found to attach `illustrative_media` only to `flight` and `coach` options in `transport_previews`, leaving published `transport_local` (`mode:local`) assets absent from customer detail payloads. This was closed by exposing `local_transfer_media` on `get_destination_detail()` and rendering it with explicit illustrative disclosure in [editorial-destination-detail.tsx](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/components/discovery/editorial-destination-detail.tsx) and [personal-journey-workspace.tsx](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/apps/web/src/components/journey/personal-journey-workspace.tsx). We also guarded duplicate indexing on `accommodation_area` in [runtime_catalog.py](file:///f:/Coding/Adora%20System%20Mega%20Project/adora-system/services/api/app/modules/admin/runtime_catalog.py).

### 5.2 Complete 6-Entity Verification Matrix (Local Storage + Disposable PostgreSQL)

| Entity Type | Entity ID / Slug | Distinct Image | Persist + Local Disk | Admin Draft `200` | Unauth Draft `404` | Publish + Customer Resolve | Variants (`thumb`/`card`/`hero` WebP) | Replace `v1→v2` | Withdraw `404` + Fallback | Zero Cross-Entity Leak | Browser Rendered |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `destination` (pilot cluster) | `ha-noi` | Unique `v1` + `v2` | PASS | PASS | PASS | PASS | PASS | PASS | PASS (SVG art) | PASS | PASS (+ restart) |
| `destination` (national discovery) | `gn-8476903` | Unique `v1` + `v2` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `activity` | `osm:node/5070808921` | Unique `v1` + `v2` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `transport_flight` | `mode:flight` | Unique `v1` + `v2` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `transport_coach` | `mode:coach` | Unique `v1` + `v2` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `transport_local` | `mode:local` | Unique `v1` + `v2` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `accommodation_area` | `cluster:hanoi` | Unique `v1` + `v2` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |

- **Invalid/mismatched entity rejections (`422`):** Verified `6` negative cases (`activity/nonexistent-poi-xyz-999`, `transport_flight/mode:coach`, `transport_coach/unknown-coach-template`, `transport_local/mode:flight`, `accommodation_area/cluster:nonexistent`, `destination/../traversal`).
- **Consistency, Concurrency & Orphan Recovery (`test_m03_concurrency_stale_revision_cross_worker_and_orphan_consistency`):**
  - Stale metadata revision `PATCH` → `409 Conflict`.
  - Competing replacement from same `revision_no` → winner `200` (`version_no=2`, `3` active variants matching disk), loser `409` with `0` orphan files left on disk.
  - Cross-worker overlay cache consistency → stale Worker A in-process cache immediately invalidated via PostgreSQL `media_wm` MD5 watermark without calling `invalidate_runtime_overlay_cache()`.
  - Partial multi-upload batch (`2` valid + `1` SVG) → `uploaded_count=2`, `failed_count=1`, `partial_failure=True`.
  - Mid-upload storage fault (simulated write error on 3rd object) → `503`, `0` orphan files left on disk, `0` DB rows committed.
  - Local runtime restart persistence (`stop` → `start --media-storage-provider local`) → replaced `v2` hero persisted and rendered with `0` broken images.

---

## 6. Full Technical Regression Matrix

| Check | Command | Exit Code | Raw Measured Result | Raw Log |
|---|---|---:|---|---|
| Backend lint | `ruff check services/api scripts/v2_local_runtime.py` | `0` | `All checks passed!` | `logs/ruff.log` |
| Backend typecheck | `mypy app` | `0` | `Success: no issues found in 128 source files` | `logs/mypy.log` |
| Schema & Alembic audit | `alembic current`, `alembic check`, `audit_schema.py` | `0` | `0010_cloud_media_assets (head)`, `No new upgrade operations detected`, `PASS: 53 tables, 622 columns, 9 critical composite foreign keys, 16 critical indexes` | `logs/alembic-check.log` |
| Media closure tests | `pytest tests/test_v2_1_02_cloud_media.py tests/test_v2_1_02c_media_closure.py -v` | `0` | **`8` passed, `0` failed** | `logs/pytest-media-closure.log` |
| Full backend suite | `pytest -q` | `0` | **`573` passed, `0` failed, `15` skipped** (baseline `569` + `4` new closure tests) | `logs/pytest-full.log` |
| OpenAPI contract generation | `pnpm api:generate` | `0` | `Wrote services/api/openapi.json` & `src/schema.d.ts` | `logs/api-generate.log` |
| API client build | `pnpm --filter @adora/api-client build` | `0` | Clean TypeScript build | `logs/api-client-build.log` |
| Web typecheck | `pnpm --filter @adora/web typecheck` | `0` | `tsc --noEmit` passed (`0` errors) | `logs/web-typecheck.log` |
| Web ESLint | `pnpm --filter @adora/web lint` | `0` | **`0` errors**, `16` pre-existing warnings (`0` new warnings) | `logs/web-lint.log` |
| Web unit tests | `pnpm --filter @adora/web test` | `0` | **`90` passed, `0` failed** (baseline `84` + `6` new M-01 tests) | `logs/web-test.log` |
| Web production build | `pnpm --filter @adora/web build` | `0` | **`65/65` routes** compiled & prerendered | `logs/web-build.log` |

---

## 7. Focused Local-Storage Browser Acceptance & Visual Evidence

Executed against isolated local runtime `F:\Coding\Adora System Mega Project\v2-1-02c-closure-20261206` (`127.0.0.1:8162` API / `127.0.0.1:3167` Web, `MEDIA_STORAGE_PROVIDER=local`, `R2_ENABLED=false`, `EMAIL_DELIVERY_MODE=local_sink`, `ADORA_GEMINI_ENABLED=false`):

- **Console errors:** `0` · **Uncaught page errors:** `0` · **Broken images across all views:** `0`
- **Desktop (`1440×900`) & Mobile (`390×844`) horizontal overflow:** `0 px`
- **Screenshots (`7` PNG files under `docs/reports/evidence/V2.1-02C/screenshots/`):**
  1. `01-admin-media-6-entities.png` (`110,511 B`) — Admin Media Library showing all local-backed entity types (`0` broken thumbnails)
  2. `02-destination-hanoi-all-entities.png` (`93,744 B`) — `/destinations/ha-noi` displaying destination, activity, accommodation, flight, and local transfer media
  3. `03-destination-national-discovery.png` (`102,886 B`) — National discovery entry `/destinations/gn-8476903` with distinct governed hero
  4. `04-journey-workspace-hanoi-transport.png` (`113,222 B`) — Customer Journey Workspace after Da Lat → Ha Noi switch (no stale media; Transport tab verified)
  5. `05-hanoi-v2-replaced.png` (`89,991 B`) — `/destinations/ha-noi` reflecting replaced `v2` hero (`?v=2`)
  6. `06-mobile-hanoi-responsive.png` (`58,155 B`) — Mobile `390×844` responsive check (`0 px` overflow, `0` broken images)
  7. `07-hanoi-withdrawn-fallback.png` (`139,821 B`) — Post-withdrawal `404` + graceful `EditorialDestinationArt` SVG fallback
- **Continuous 30 FPS H.264 Recording (`recordings/01-v2-1-02c-local-media-closure.mp4`):**
  - `23,090,049` bytes · `1440×900` · `30 FPS` (`1,233` captured frames over `35.65 s`) · FFmpeg decode exit `0` · SHA-256 `414863ea7dc48e5d9f1e20ec77946d92e85d05f4ab0e4e57d9abc27b7c47f50b`.

---

## 8. Security & Hygiene Summary

- Automated zero-secret scan across all evidence logs, verification JSONs, and this report verified **zero** exposure of Cloudflare credentials, R2 access keys, account IDs, signed URLs, Brevo API keys, or local secret paths.
- Local runtime containers and Node/FastAPI processes were stopped cleanly (`containers_stopped: true`, ports `8162` and `3167` released).
- All edits stay confined to local branch `feature/adora-v2.1-commercial-integrations` with zero push, zero merge, and zero new release tag.
