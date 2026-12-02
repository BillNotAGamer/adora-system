# ADORA V2 — Final Release & Repository Closure Report

**Release Tag (Local Annotated):** `v2.0.0-internal.1`  
**Branch:** `feature/adora-v2-commercial-product`  
**Accepted Release Candidate Baseline:** `eec71e0dee7715acc1cffc0e042dbc63e1e563d9` (parent `5b7e6bc2c3e3e2f1eac2ee07d973b3df6d29a252`)  
**Release Classification:** **Tier 1 — Internal Local Product Release (Simulated Commerce · Public Deployment Not Authorized)**  
**External Gemini API Calls During Release Closure:** **`0`** (V2-05C authorization expired `2026-12-02 13:24:29 +07:00`, not renewed)

---

## 1. Evidence & Acceptance Attribution (Strict Separation)

To preserve full factual auditability, this closure report separates three distinct sources of verification:

1. **Product Owner Acceptance (Owner-Reported Experiential Acceptance):**
   - **Recorded Date:** `03 December 2026`
   - **Result:** **`12/12 PASS`** against accepted release candidate `eec71e0dee7715acc1cffc0e042dbc63e1e563d9`.
   - **Scope:** End-to-end customer editorial discovery, Personal Journey Workspace, AI Concierge, customer account & membership, simulated demo checkout (`100,000 VND`) & Travel Dossier PDF, and Operations Studio administration.
   - *(Recorded transparently as Product Owner-reported experiential acceptance, distinct from automated verification.)*
2. **Historical Live Gemini Verification (V2-05C Authorized Window):**
   - Executed strictly within the prior V2-05C authorized window on `gemini-3.5-flash-lite`: `13/24` calls used, `40,188` input tokens, `2,811` output+thinking tokens, `\$0.0191` estimated cost, kill-switch verified blocking `0` external calls. Authorization expired `2026-12-02 13:24:29 +07:00` and was NOT renewed or reused.
3. **Newly Executed Release Closure Automated Verification (Offline / Zero External AI Calls):**
   - Executed in full during this release closure across all static checks, OpenAPI contract generation, production build, full backend & web test suites, local runtime reproducibility lifecycle, true multi-transaction PostgreSQL concurrency, two-process media withdrawal, endpoint latency preservation, concise browser regression recording, and repository/dependency/merge-readiness audits.

---

## 2. Hard Gate Closure Summary (Gates A–D)

| Hard Gate | Objective | Implementation & Verification Result | Status |
|---|---|---|---|
| **Hard Gate A** | Conservative Gemini budget enforcement (offline, 0 external calls) | Implemented `estimate_conservative_input_tokens()` (`3.7 bytes/token` + `150` framing + `32` per tool call/response + `32` per continuation round over real `CONCIERGE_SYSTEM_INSTRUCTION` + `build_concierge_tools()` + `contents`), removed silent clamping (fail-closed `concierge_input_budget_exceeded`), added cross-process lock retry (`2.0s`), strict pre-transport release gating, worst-case retention on unknown/cancel/fail, `actual_exceeded_estimate` flag, and idempotent reconciliation. Re-evaluated against all `13` recorded V2-05C calls: **`13/13` covered above actuals (`+12.08%` to `+22.64%` margin, all `<= 4,000`)**. | **PASS** |
| **Hard Gate B** | AI telemetry reconciliation & truthful scope separation | Root-caused exact V2-05C delta (`40,188 - 34,243 = 5,945` input; `2,811 - 2,397 = 414` output+thinking) to Call #1 (`2,884/272`) + Call #2 (`3,061/142`, cancelled mid-stream) of an interrupted streaming turn. Preserved historical records untouched. Separated `provider_invocation:*` (persisted even on cancel/disconnect/failure via `finally:`) from `turn:*` (zero duplicated tokens when invocation rows exist). Updated `GET /api/v1/admin/ai/overview` and `/admin/ai` UI with explicit scope cards. | **PASS** |
| **Hard Gate C** | CMS grounding traceability & conversation continuity | Added privacy-safe execution metadata (`correlation_id`, `published_catalog_revision`, `journey_revision`, `execution_outcome`) to tool executions and messages. Verified published revision grounding, draft/archived exclusion, optimistic lock `409` guard, guest-to-customer attach, and native post-auth mutation (`test_gate_c_cms_grounding_metadata_and_post_auth_continuity`). | **PASS** |
| **Hard Gate D** | Customer Support least-privilege RBAC & true multi-transaction concurrency | Enforced conservative release policy (`ROLE_EXCLUDED_PERMISSIONS` + `CUSTOMER_SUSPENSION_AUTHORIZED_ROLES` without mutating applied migration `0007_admin_operations`): `customer_support` retains `customers.read` + `sessions.revoke`, is denied `customers.manage` (`403`) on direct API & role API, and Suspend/Reactivate buttons are hidden in `/admin/customers` (visually verified). Verified true multi-connection PostgreSQL concurrency & two-process media withdrawal, catching & fixing 3 real concurrency hazards. | **PASS** |

---

## 3. Real Concurrency & Build-Reproducibility Defects Caught & Resolved

Executing live multi-connection PostgreSQL tests and clean proxy-aware builds surfaced real defects that sequential or mocked tests could not catch:

1. **Cross-User PostgreSQL `DeadlockDetected` (`500`) in Concurrent Super Admin Demotion/Suspension (`services/api/app/modules/admin/ops_router.py`):**
   - **Discovery:** Firing simultaneous `PATCH /admin/staff/{other}/roles` from two independent Super Admins over two separate HTTP/DB connections produced a PostgreSQL `DeadlockDetected` (`500`) because each transaction locked `adora.users` (`FOR UPDATE`) before locking `adora.admin_roles`, while inserting `staff_role_assignments(assigned_by=actor)` requested `FOR KEY SHARE` on the other actor's locked `adora.users` row.
   - **Fix:** Added canonical transaction-scoped advisory lock `SELECT pg_advisory_xact_lock(72041002)` as the first operation inside `update_staff_roles`, `update_staff_status`, and `revoke_staff_sessions`.
   - **Verified Result:** Both concurrent Super Admin role-removal race and concurrent Super Admin suspension race now return deterministic **`[200, 409]`** with zero `500` errors and `1` active Super Admin guaranteed.
2. **Sub-Second Editorial Optimistic-Lock Race Window (`services/api/app/modules/admin/cms_router.py`):**
   - **Discovery:** `PATCH /admin/knowledge/entries/{id}` used a 1-second tolerance (`abs(delta) > 1`), allowing sub-second stale overwrites to succeed with `200` instead of `409`.
   - **Fix:** Tightened comparison to exact UTC microsecond equality with monotonic `updated_at = max(now, prev + 1us)`.
   - **Verified Result:** Immediate sub-second stale overwrite now deterministically returns **`409 Conflict`**.
3. **Empty-Table CMS Publication Race (`services/api/app/modules/admin/cms_router.py`):**
   - **Fix:** Added `SELECT pg_advisory_xact_lock(72041001)` to `publish_catalog_release` and `rollback_catalog_publication`.
   - **Verified Result:** Simultaneous `POST /admin/knowledge/publications` requests over independent connections return deterministic **`[201, 409]`** with zero `500` errors.
4. **Offline & Proxy-Safe Production Build + Loopback Health Checks (`apps/web/src/app/fonts.css`, `scripts/v2_local_runtime.py`):**
   - **Discovery:** Next.js 16 Turbopack's Rust HTTP client failed fetching `next/font/google` behind TLS-inspecting host proxies, and `urllib.request.urlopen` routed `127.0.0.1` loopback health checks through host `http_proxy`.
   - **Fix:** Self-hosted the exact OFL `Be Vietnam Pro` (400/500/600/700) and `Playfair Display` (400–900 variable) `.woff2` files (`183 KB` total) in `apps/web/public/fonts/` and used `urllib.request.ProxyHandler({})` for loopback health probes.
   - **Verified Result:** `pnpm --filter @adora/web build` compiles all 64 routes cleanly offline/behind proxies; self-hosted `Be Vietnam Pro` and `Playfair Display` confirmed loaded in Chrome `document.fonts`.

---

## 4. Full Regression & Verification Matrix

| Check | Command / Harness | Result | Evidence Log / Artifact |
|---|---|---|---|
| Backend Lint | `ruff check services/api/app services/api/tests` | **PASS (exit 0)** | `logs/backend-ruff.log` |
| Backend Strict Types | `mypy services/api/app` (114 source files) | **PASS (0 issues)** | `logs/backend-mypy.log` |
| Hard-Gate Pytest | `pytest tests/test_v2_release_hard_gates.py -v` | **PASS (6 passed, 0 failed)** | `logs/backend-pytest-release-gates.log` |
| Full Backend Pytest | `pytest -q` (attested disposable PG 17.5 + PostGIS + Redis) | **PASS (547 passed, 15 A2-gated skipped, 0 failed)** | `logs/backend-pytest-full.log` |
| OpenAPI Contract Gen | `pnpm api:generate` + `@adora/api-client build` | **PASS (exit 0)** | `logs/api-generate.log`, `logs/api-client-build.log` |
| Web Typecheck & Lint | `@adora/web typecheck` + `@adora/web lint` | **PASS (exit 0)** | `logs/web-typecheck.log`, `logs/web-lint.log` |
| Web Unit Tests | `@adora/web test` | **PASS (82/82 passed)** | `logs/web-test.log` |
| Web Production Build | `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8136 pnpm --filter @adora/web build` | **PASS (64 routes, exit 0)** | `logs/web-production-build.log` |
| Runtime Reproducibility | `scripts/v2_local_runtime.py` (`prepare` -> `start` -> `check` -> `status` -> `bootstrap-admin` -> `stop` -> `start`) | **PASS (zero brain-dir dependency, Gemini disabled default, Local Email Sink, 170/34 catalog, DB persistence verified)** | `verification/runtime-reproducibility.json` |
| True Multi-Tx Concurrency | Live PostgreSQL + FastAPI (`scripts/verify_v2_release_closure.py`) | **PASS (SA demotion `[200, 409]`, SA suspension `[200, 409]`, role reassign -> `401`, stale CMS `409`, concurrent publish `[201, 409]`, 8/8 concurrent audits persisted)** | `verification/concurrency-and-two-process-verification.json` |
| Two-Process Media Withdrawal | Worker 1 (`:8136`) + Worker 2 (`:8142`) | **PASS (W2 `200` + `Cache-Control: no-store` -> W1 archive `200` -> W2 immediate `404`)** | `verification/concurrency-and-two-process-verification.json` |
| Endpoint Latency Preservation | 15 samples/endpoint + 20-concurrent burst (1 Uvicorn worker, loopback) | **PASS (`health` p50 `2.05 ms`, `destinations` p50 `12.98 ms`, `concierge/status` p50 `21.95 ms`, `admin/overview` p50 `31.83 ms`, `admin/ai/overview` p50 `14.10 ms`; 20-burst `260.39 ms` / `76.8 rps`, all `200`)** | `verification/performance-preservation.json` |
| Browser Regression Recording | `scripts/verify_v2_release_browser.mjs` against `:3141` | **PASS (`01-v2-release-regression-verification.mp4`, 1440x900, 30 FPS H.264, `6.60 MB`, FFmpeg decode-verified, 0 console errors, 0 failed requests, Support UI hides Suspend/Reactivate, Admin AI cards verified)** | `verification/browser-regression-verification.json`, `recordings/01-v2-release-regression-verification.mp4` |
| Repo & Dependency Audit | Secret scan, `pip check`, lockfile SHA-256, external workspace manifests, protected archive | **PASS (`0` secrets, `pip check` exit `0`, protected archive SHA-256 untouched)** | `verification/repository-and-dependency-audit.json` |

---

## 5. Repository Governance, Protected Archive & Merge-Readiness Assessment

- **Protected Archive (`docs/reports/assets/unrestricted-creative.zip`):** Untouched, unstaged, untracked; verified SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`.
- **Database Migration Immutability:** Zero modifications to `0001_adora_baseline.sql` through `0007_admin_operations_platform.sql`; Alembic head remains `0007_admin_operations` (`47` tables, `505` columns).
- **Merge-Readiness vs `main` (Read-Only Assessment — NO Merge or Push Executed):**
  - Source branch: `feature/adora-v2-commercial-product`
  - Target branch: `main`
  - Divergence before final release commit: **`39` commits ahead of `main`, `0` commits behind `main`**
  - Dry-run `git merge-tree --write-tree main HEAD`: **exit `0` (zero merge conflicts predicted)**.
  - **Recommendation:** After Product Owner review of local tag `v2.0.0-internal.1` and evidence package `ADORA_V2_FINAL_RELEASE_REVIEW_PACKAGE.zip`, merge via reviewed pull request (`--no-ff`) to preserve complete V1/V2 milestone history.
- **Post-Commit Git State & Tag Verification:** Recorded outside Git (avoiding circular self-reference) in `docs/reports/evidence/V2-RELEASE/final-git-state.json` and `docs/reports/evidence/V2-RELEASE/release-tag-verification.json`.

---

## 6. Release Verdict

All technical Hard Gates (A, B, C, D), full offline regression suites, local runtime reproducibility checks, true multi-transaction PostgreSQL concurrency checks, two-process media withdrawal verification, concise browser regression recording, repository/dependency audits, and release documentation are complete and verified.

**Verdict:** **`ADORA V2 — INTERNAL RELEASE FINALIZED`** (Local Tag: `v2.0.0-internal.1` · Tier 1 Internal Local Product · Simulated Commerce · Public Deployment Not Authorized)
