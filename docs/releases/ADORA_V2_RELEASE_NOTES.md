# ADORA V2 — Internal Product Release Notes (`v2.0.0-internal.1`)

**Release Tag (Local Annotated):** `v2.0.0-internal.1`  
**Branch:** `feature/adora-v2-commercial-product`  
**Accepted Release Candidate Baseline:** `eec71e0dee7715acc1cffc0e042dbc63e1e563d9` (`fix(v2): close final live integration and product acceptance`)  
**Product Owner Acceptance (Owner-Reported Experiential):** `12/12 PASS` (03 December 2026)  
**Release Classification:** **Tier 1 — Internal Local Product Release (Simulated Commerce · Public Deployment Not Authorized)**

---

## 1. Executive Summary

ADORA V2 (`v2.0.0-internal.1`) finalizes the integrated customer travel platform and Operations Studio following successful Product Owner Acceptance (`12/12 PASS`, 03 December 2026) and completion of all four technical release Hard Gates (A–D).

This release delivers a unified, reproducible local product combining:
- **Customer Experience (`apps/web`, 64 Next.js 16.4.6 routes):** Cinematic Vietnamese editorial discovery (`34` provinces, `170` verified national discovery references, `3` planning-eligible clusters with `407` grounded activities), an immersive conversational AI Concierge modal (`<dialog>`, SSE streaming, native tool calling, bidirectional sync with the Personal Journey Workspace), dedicated customer authentication & membership pages (`/login`, `/register`, `/verify-email`, `/forgot-password`, `/reset-password`, `/account/*`), simulated demo checkout (`100,000 VND`), and Chromium-rendered Travel Dossier PDF generation.
- **Administration & Operations Studio (`/admin/*`, 17 operational surfaces):** Separate staff authentication and cookie/JWT scope isolation (`customer` vs `admin`), 4-role RBAC (`super_admin`, `operations_manager`, `content_editor`, `customer_support`), 2-step Travel Knowledge CMS with distinct author/reviewer enforcement and instant PostgreSQL watermark propagation, governed media lifecycle with immediate cross-worker withdrawal, AI Operations monitoring and kill-switch governance, simulated commerce reconciliation, and append-only redacted audit trails.
- **Backend Platform (`services/api`, 114 Python modules, 10 domain modules):** FastAPI modular monolith backed by PostgreSQL `17.5` + PostGIS `3.5.2` (Alembic head `0007_admin_operations`, `47` tables, `505` columns) and Redis `7.4.12` (fail-closed authentication and concierge rate limiting).

---

## 2. Release Closure Hardening (Since Accepted RC `eec71e0`)

No new features or UX redesigns were introduced after Product Owner Acceptance. Release engineering closed four targeted technical Hard Gates and two concurrency/build-reproducibility defects uncovered during live verification:

### Hard Gate A — Conservative Gemini Budget Enforcement (Offline / Zero External AI Calls)
- Replaced the underestimated local prompt token heuristic with `estimate_conservative_input_tokens()` in `services/api/app/modules/concierge/privacy.py`, accounting for `CONCIERGE_SYSTEM_INSTRUCTION`, serialized `build_concierge_tools()` declarations, conversation contents, function calls/responses, continuation rounds, and provider request framing (`3.7 bytes/token` conservative upper bound, explicitly documented as `"conservative_byte_upper_bound_not_exact_tokenizer"`).
- Validated locally against all `13` recorded sanitized V2-05C Gemini calls (`0` external calls made): `13/13` calls are now covered above actual prompt tokens with `+12.08%` to `+22.64%` safety margin, all within the `4,000`-token per-call ceiling.
- Removed silent input clamping: requests whose conservative estimate exceeds `max_input_tokens_per_call` now fail closed with `AIError("concierge_input_budget_exceeded")`.
- Added bounded cross-process atomic lock retries (`2.0s` window), unique temp pending writes, strict pre-transport release gating (`http_status is None` and `stage == "request_configuration"`), conservative worst-case budget retention on unknown/cancelled/failed usage, `actual_exceeded_estimate` tracking, and idempotent duplicate reconciliation.

### Hard Gate B — AI Telemetry Reconciliation & Scope Separation
- Documented the exact mathematical root cause of the V2-05C telemetry discrepancy (`40,188` ledger input / `2,811` output+thinking vs `34,243` / `2,397` completed-turn DB rows): the exact delta (`5,945 in / 414 out`) equals Call #1 (`2,884 in / 272 out`) + Call #2 (`3,061 in / 142 out`, cancelled mid-stream) from a client-disconnected streaming turn whose router exited before writing `AdminAiTelemetry`.
- Historical ledger and database rows are preserved untouched (never rewritten).
- Separated `AdminAiTelemetry` into distinct event scopes: `provider_invocation:*` (persisting completions, continuations, cancellations, and failures with explicit `measured` vs `reserved_conservative` accounting via `provider.py` + `router.py` `finally:` flush) and `turn:*` (recording customer turn outcomes with `0` duplicated tokens when invocation rows exist).
- Updated `GET /api/v1/admin/ai/overview` and `/admin/ai` to display `Authoritative External Ledger`, `Provider Invocations`, and `Customer Turns` distinctly without conflating scopes.

### Hard Gate C — CMS Grounding Traceability & Conversation Continuity
- Added privacy-safe execution metadata (`correlation_id`, `published_catalog_revision`, `journey_revision`, `execution_outcome`) to tool execution records and concierge messages.
- Verified consistent published CMS revision grounding, exclusion of unpublished drafts/archived entries, optimistic locking (`409 Conflict` on stale `expected_revision`), guest-to-customer conversation attachment, and native post-auth workspace mutation.

### Hard Gate D — Conservative RBAC Tightening & True Multi-Transaction PostgreSQL Concurrency
- **Customer Support Least-Privilege Policy:** Restricted customer suspension/reactivation (`customers.manage`) to `super_admin` and `operations_manager` via `ROLE_EXCLUDED_PERMISSIONS` and defense-in-depth role validation without modifying immutable applied migration `0007_admin_operations`. `customer_support` retains read inspection (`customers.read`) and session-revocation assistance (`sessions.revoke`), is denied `customers.manage` (`403`) via direct API and role-management API, and no longer sees Suspend/Reactivate controls in `/admin/customers`.
- **Live PostgreSQL Concurrency Defects Caught & Fixed:**
  1. **Cross-User Super Admin Lock-Inversion Deadlock (`ops_router.py`):** True concurrent two-connection testing of `SA1` demoting `SA2` while `SA2` demotes `SA1` exposed a PostgreSQL `DeadlockDetected` (`500`) caused by locking `adora.users` before `adora.admin_roles` while FK `assigned_by` acquired `FOR KEY SHARE`. Fixed via canonical transaction-scoped advisory lock `SELECT pg_advisory_xact_lock(72041002)` before row locking — both concurrent role-removal and suspension races now return deterministic `[200, 409]` with `>= 1` active Super Admin guaranteed.
  2. **Sub-Second Editorial Optimistic-Lock Race (`cms_router.py`):** Tightened `PATCH /admin/knowledge/entries/{id}` from a 1-second timestamp tolerance (`> 1s`) to exact UTC microsecond equality with monotonic `updated_at`, guaranteeing deterministic `409 Conflict` on sub-second concurrent overwrites.
  3. **Empty-Table CMS Publication Race (`cms_router.py`):** Added `SELECT pg_advisory_xact_lock(72041001)` to `publish_catalog_release` and `rollback_catalog_publication` so simultaneous publications serialize deterministically (`[201, 409]`, zero `500` errors).
- **Two-Process Media Withdrawal Verified:** Across two live independent Uvicorn processes (`:8136` and `:8142`), publishing on Worker 1 serves `200 OK` (`Cache-Control: no-store`) on Worker 2, and archiving on Worker 1 immediately returns `404 Not Found` on Worker 2 without clearing local caches.

### Reproducibility Hardening
- Self-hosted the exact OFL `Be Vietnam Pro` (400/500/600/700, Vietnamese + Latin) and `Playfair Display` (400–900 variable, Vietnamese + Latin) `.woff2` fonts (`183 KB` total) in `apps/web/public/fonts/` with `apps/web/src/app/fonts.css`, eliminating external Google Fonts network/TLS failures during `next build` while preserving pixel-identical typography.
- Hardened `scripts/v2_local_runtime.py` loopback health probes (`ProxyHandler({})`) so local startup and health checks succeed cleanly behind host HTTP/HTTPS proxies.

---

## 3. Intentional Boundaries & Known Limitations

- **External AI Disabled by Default:** `ADORA_GEMINI_ENABLED=false` and `ADORA_CONCIERGE_AI_ENABLED=false` by default. The V2-05C temporary Gemini authorization expired on `2026-12-02 13:24:29 +07:00` and was NOT renewed; **0 external Gemini calls** were made during release closure.
- **Simulated Commerce Only:** Demo checkout (`isolated-demo-payment-v1`, `100,000 VND`) is strictly simulated. It is not a real payment gateway, tax invoice, or airline/hotel booking system.
- **Reference Accommodation & Simulated Transport:** Accommodation guidance is editorial area reference only (no room rates or live availability). Transport options are simulated illustrative schedules/fares (`DEMO — NOT VALID FOR TRAVEL`).
- **Local Email Sink Only:** Account verification and password-reset emails are written to an external `email-sink/` directory; external SMTP is intentionally unconfigured.
- **Single-Host Media Storage:** Governed CMS media files live in external `ADORA_ADMIN_MEDIA_DIR`; multi-host deployments require shared object storage (see `ADORA_V2_DEPLOYMENT_PREREQUISITES.md`).
- **Public Deployment Not Authorized:** This release is authorized for **local/internal review and operation only**.
