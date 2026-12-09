# ADORA V2.1-05 — FULLSTACK CLOUD DEPLOYMENT, CI/CD & GEMINI FREE OPERATIONAL MODE REPORT

**Milestone:** `V2.1-05` — Fullstack Cloud Deployment, CI/CD & Gemini Free Operational Mode  
**Date:** 09 December 2026  
**Repository:** `BillNotAGamer/adora-system`  
**Branch:** `feature/adora-v2.1-commercial-integrations`  
**Base Commit:** `e336c106d75f6f1009352b23b57ff4fda0b1f1c6`  
**Frozen `main`:** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9` (UNTOUCHED)  
**Immutable Tag:** `v2.0.0-internal.1` (`f4fea87ffca5741065a96dc85773375871c9db56`, UNTOUCHED)  
**Target Schema Revision:** `0011_survey_discovery_ai` (`55` tables, `662` columns)

---

## 1. Executive Verdict

**VERDICT: `ADORA V2.1-05 — CLOUD DEPLOYMENT READY / OWNER RELEASE AUTHORIZATION PENDING`**

All cloud portability engineering, Render Free Docker container hardening, Supabase `0002_atelier → 0011_survey_discovery_ai` migration & hardening tooling, idempotent cloud knowledge bootstrap, Upstash Redis TLS connection pooling, in-process PostgreSQL Transactional Outbox worker, persistent private R2 Travel Dossier archival, Gemini Free Operational Mode (`gemini-3.5-flash-lite`), Next.js BFF cloud origin hardening, CI/CD release workflows, isolated rehearsals, 512 MB Docker benchmarking, full technical regression, and real Chrome Desktop/Mobile E2E verification have **PASSED**.

Per the **External Action Authorization Gate**, **zero** unauthorized external mutations were executed:
- No `git push` was executed.
- No remote Supabase DDL/migrations or data imports were executed (strictly read-only inspection only).
- No Render services, Vercel environment variables, or DNS records were created or modified.
- No live Gemini inference calls, live Brevo emails, or new live Cloudflare R2 writes/deletes were executed.
- No Upstash Redis database flush occurred (only a scoped 7-command TLS connectivity/TTL/Lua probe with exact cleanup of 2 synthetic keys).
- Protected archive `docs/reports/assets/unrestricted-creative.zip` remains untouched and unstaged (`SHA-256: ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`).

---

## 2. Owner-Approved Cloud Architecture (100% Free-Tier Compliant)

| Layer | Approved Provider | Region / Endpoint | Plan / Tier | Status |
|---|---|---|---|---|
| **Frontend + BFF** | Vercel (`adora-system`) | Global Edge + Serverless | Existing Free | Hardened for Render HTTPS + `adora.name.vn` |
| **Backend API** | Render Web Service (`adora-api`) | Singapore | Docker · Free (`512 MB RAM`, `0.1 CPU`) | Built & benchmarked locally (`106.26 MB` image, `136 MiB` loaded RSS) |
| **PostgreSQL + PostGIS** | Existing Supabase Project | Singapore (`ap-southeast-1`, Session Pooler `:5432`) | Existing Free | Live read-only audit complete; isolated `0002 → 0011` rehearsal PASSED |
| **Redis** | Existing Upstash Redis | Singapore (`endless-collie-250499.upstash.io:6379`) | Existing Free | Scoped TLS/PING/TTL/Lua probe PASSED (`399.84 ms` from local PC) |
| **Object Storage** | Existing Cloudflare R2 (`adora-system`) | Private Bucket (`auto`) | Existing Free | Reuses existing `CloudflareR2MediaStorage` + private R2 PDF archival |
| **Transactional Email** | Existing Brevo REST API v3 | `https://api.brevo.com/v3/smtp/email` | Existing Free | In-process Outbox worker wired; starts in `local_sink` until owner reviews Render dynamic IP caveat |
| **Generative AI** | Google Gemini Free Tier | `gemini-3.5-flash-lite` | Free Tier (`$0.00`) | `free_operational` profile implemented & verified offline |
| **CI/CD** | GitHub Actions | `BillNotAGamer/adora-system` | Free | `ci.yml` + manual gated `cloud-release.yml` |

Excluded per owner direction: Northflank, Railway, VNPAY, MoMo, VietQR, SePay, payOS, and paid cloud tiers.

---

## 3. Exact Render New Web Service Configuration Sheet (`adora-api`)

Use these exact values in **Render Dashboard → New → Web Service** after pushing `feature/adora-v2.1-commercial-integrations` (or merged release branch):

| Render UI Field | Exact Value |
|---|---|
| **Repository** | `BillNotAGamer/adora-system` |
| **Name** | `adora-api` |
| **Language / Runtime** | `Docker` |
| **Branch** | `feature/adora-v2.1-commercial-integrations` (or release branch once merged) |
| **Region** | `Singapore (Southeast Asia)` |
| **Root Directory** | `.` *(leave blank / repository root — required so `services/api/Dockerfile` can copy `infrastructure/db/sql` and `data/demo05`)* |
| **Dockerfile Path** | `services/api/Dockerfile` |
| **Docker Build Context Directory** | `.` |
| **Docker Command** | *(Leave blank — uses Dockerfile `CMD` binding `0.0.0.0:${PORT:-10000}` with 1 Uvicorn worker + `--proxy-headers`)* |
| **Instance Type** | `Free` (`512 MB RAM`, `0.1 CPU`, 15-min idle spin-down) |
| **Health Check Path** | `/api/v1/health` |
| **Auto-Deploy** | `Off` *(recommended until first Supabase migration completes; then `On Commit` if desired)* |

> **Optional Blueprint Note:** An optional validated reference [`render.yaml`](../../render.yaml) is included in the repository. **Do NOT** use Render Blueprint Auto-Sync if configuring `adora-api` manually in the Render Dashboard, to avoid creating duplicate services.

### Render Environment Variables — Non-Secret Values

| Key | Value |
|---|---|
| `ADORA_ENVIRONMENT` | `production` |
| `ADORA_CLOUD_RUNTIME_ENABLED` | `true` |
| `ADORA_DEMO_REFERENCE_ENABLED` | `true` |
| `ADORA_DEMO_PAYMENT_ENABLED` | `true` |
| `ADORA_DISABLE_API_DOCS` | `true` |
| `ADORA_ORIGIN_AUTH_REQUIRED` | `true` |
| `ADORA_AUTH_COOKIE_SECURE` | `true` |
| `ADORA_AUTH_COOKIE_SAMESITE` | `lax` |
| `ADORA_PUBLIC_WEB_ORIGIN` | `https://adora.name.vn` |
| `ADORA_CORS_ORIGINS` | `["https://adora.name.vn","https://www.adora.name.vn","https://adora-system-five.vercel.app"]` |
| `ADORA_DB_POOL_SIZE` | `5` |
| `ADORA_DB_MAX_OVERFLOW` | `5` |
| `ADORA_DB_POOL_RECYCLE_SECONDS` | `300` |
| `ADORA_GEMINI_ENABLED` | `true` *(set `false` initially if you want to verify API boot before enabling Free Tier AI)* |
| `ADORA_GEMINI_PROFILE_MODE` | `free_operational` |
| `ADORA_GEMINI_PLANNER_MODEL` | `gemini-3.5-flash-lite` |
| `ADORA_GEMINI_FAST_MODEL` | `gemini-3.5-flash-lite` |
| `ADORA_GEMINI_MAX_CONCURRENT_REQUESTS` | `3` |
| `ADORA_GEMINI_CUSTOMER_RPM_LIMIT` | `6` |
| `ADORA_GEMINI_APP_RPM_LIMIT` | `12` |
| `EMAIL_PROVIDER` | `brevo` |
| `EMAIL_DELIVERY_MODE` | `local_sink` *(keep `local_sink` until Brevo Authorized IP policy for Render dynamic IPs is reviewed by owner; then switch to `brevo`)* |
| `ADORA_EMAIL_SINK_DIR` | `/tmp/adora-runtime/email-sink` |
| `EMAIL_INPROCESS_WORKER_ENABLED` | `true` |
| `EMAIL_INPROCESS_WORKER_POLL_SECONDS` | `5` |
| `MEDIA_STORAGE_PROVIDER` | `r2` |
| `DOCUMENT_STORAGE_PROVIDER` | `r2` |
| `R2_ENABLED` | `true` |
| `R2_PUBLIC_ACCESS` | `false` |
| `R2_BUCKET_NAME` | `adora-system` |
| `R2_REGION` | `auto` |

### Render Environment Variables — Secret Names Only (Zero Values Printed)

Enter these manually in **Render Dashboard → `adora-api` → Environment** (never commit to Git):

| Render Secret Key | Source / Provisioning Rule |
|---|---|
| `DATABASE_URL` | Supabase Session Pooler `:5432` URI using least-privilege `adora_app_runtime` role + `?sslmode=require` (NOT migration superuser; NOT `:6543`) |
| `REDIS_URL` | `rediss://...` from `adora-local-secrets/redis.env` |
| `JWT_SIGNING_KEY` | Fresh owner-generated `>= 48`-char cryptographically random secret |
| `ADORA_ORIGIN_AUTH_SECRET` | Fresh owner-generated `>= 48`-char secret (MUST match Vercel `ADORA_ORIGIN_AUTH_SECRET`) |
| `EMAIL_OTP_HMAC_KEY` | Fresh owner-generated `>= 48`-char secret (NEVER reuse `BREVO_API_KEY`) |
| `EMAIL_OUTBOX_ENCRYPTION_KEY` | Fresh owner-generated `>= 48`-char secret (NEVER reuse `BREVO_API_KEY` or `EMAIL_OTP_HMAC_KEY`) |
| `GEMINI_API_KEY` | Owner's Google AI Studio Free Tier key (billing disabled) |
| `BREVO_API_KEY` | From `adora-local-secrets/brevo.env` |
| `EMAIL_FROM_ADDRESS` | Verified sender from `adora-local-secrets/brevo.env` |
| `EMAIL_FROM_NAME` | `ADORA` (from `adora-local-secrets/brevo.env`) |
| `R2_ACCOUNT_ID` | From `adora-local-secrets/r2.env` |
| `R2_ENDPOINT_URL` | From `adora-local-secrets/r2.env` (`https://<account>.r2.cloudflarestorage.com`) |
| `R2_ACCESS_KEY_ID` | From `adora-local-secrets/r2.env` |
| `R2_SECRET_ACCESS_KEY` | From `adora-local-secrets/r2.env` |

---

## 4. Exact Vercel Frontend Configuration Sheet (`adora.name.vn`)

Preserve existing working Vercel monorepo settings:
- **Framework Preset:** `Next.js`
- **Root Directory:** `apps/web`
- **Include source files outside of the Root Directory:** `Enabled`
- **Build Command:** `pnpm --filter @adora/api-client build && pnpm run build`

### Vercel Environment Variables (Server-Side Only — Zero Secrets in `NEXT_PUBLIC_*`)

| Variable Name | Scope | Value / Source |
|---|---|---|
| `ADORA_BACKEND_BASE_URL` | Production / Preview | `https://adora-api.onrender.com` *(exact Render service URL once created)* |
| `ADORA_ORIGIN_AUTH_SECRET` | Production / Preview (Sensitive) | Exact matching `>= 48`-char secret set on Render `adora-api` |
| `ADORA_DEMO_ACCESS_GATE_ENABLED` | Production | `false` *(disable temporary instructor demo gate for normal hosted app)* |

> **Important BFF Changes Completed in V2.1-05:**
> - [`apps/web/src/lib/backend-origin.ts`](../../apps/web/src/lib/backend-origin.ts): `verifyAttestedBackend` now supports managed cloud HTTPS origins (`https://adora-api.onrender.com` + `ADORA_ORIGIN_AUTH_SECRET >= 32 chars`) without demanding `ADORA_CUSTOMER_LOCAL_ATTESTATION` (while preserving strict loopback attestation for local development). Legacy `ngrok-skip-browser-warning` tunnel handling has been removed.
> - [`apps/web/src/lib/api.ts`](../../apps/web/src/lib/api.ts): Eliminated fallback to `http://localhost:8000` when `NODE_ENV === "production"`.
> - SSE streaming route [`apps/web/src/app/api/customer/concierge/route.ts`](../../apps/web/src/app/api/customer/concierge/route.ts) preserves `maxDuration = 60`, `X-Accel-Buffering: no`, `Cache-Control: no-store, no-transform`, HttpOnly/Secure/SameSite cookies, and CSRF `Origin` checks.

---

## 5. Sanitized Secrets Inventory (Zero Secret Values Disclosed)

| Local Source File / Key | Used By | Target Platform(s) | Rotation / Isolation Notes |
|---|---|---|---|
| `adora-local-secrets/redis.env` (`REDIS_URL`) | FastAPI rate limiter & readiness | Render (`REDIS_URL`) | TLS `rediss://`, `ssl_cert_reqs="required"` |
| `adora-local-secrets/r2.env` (`R2_*`) | Media CMS & private PDF archival | Render (`R2_*`) | S3 credentials only; private bucket `adora-system` |
| `adora-local-secrets/brevo.env` (`BREVO_*`, `EMAIL_FROM_*`) | Transactional Outbox worker | Render (`BREVO_API_KEY`, `EMAIL_FROM_*`) | Keep `EMAIL_DELIVERY_MODE=local_sink` until Render dynamic IP policy is reviewed |
| Supabase Session Pooler admin credential | Operator migration CLI & GitHub Env | GitHub Environment `production-approval` (`SUPABASE_MIGRATION_DATABASE_URL`) | **NEVER** put migration admin credentials on Render web runtime |
| Supabase `adora_app_runtime` credential | FastAPI runtime queries/DML | Render (`DATABASE_URL`) | Least-privilege role (no DDL, no `alembic_version` write) |
| `ADORA_ORIGIN_AUTH_SECRET` | Vercel BFF → Render API | Vercel + Render + GitHub `smoke-check` | High-entropy shared secret (`>= 48` chars), constant-time `hmac.compare_digest` |
| `JWT_SIGNING_KEY`, `EMAIL_OTP_HMAC_KEY`, `EMAIL_OUTBOX_ENCRYPTION_KEY` | FastAPI auth & email outbox | Render only | Three strictly independent keys; never derived from `BREVO_API_KEY` |
| `GEMINI_API_KEY` | Gemini Free Operational Mode | Render only | Google AI Studio Free Tier key (billing disabled) |

---

## 6. Cloud Infrastructure Preflight & Isolated Rehearsal Results

### 6.1 Live Supabase Read-Only Audit (`verification/supabase-readonly-audit.json`)
Executed strictly under `SET TRANSACTION READ ONLY` over Session Pooler `aws-1-ap-southeast-1.pooler.supabase.com:5432` (`sslmode=require`):
- **Server:** PostgreSQL `17.12` · **PostGIS:** `3.3.7` in schema `extensions` · **search_path:** `"$user", public, extensions` · **Size:** `20.13 MB`.
- **Schema State:** `public.alembic_version = ["0002_atelier"]`, `30` tables, `272` columns, **`0` total rows** across all 30 application tables.
- **Security Audit Finding:** Schema `adora` has `usage=false, create=false` for `anon`, `authenticated`, and `public` (properly isolated from PostgREST Data API). However, `anon` and `authenticated` currently inherit table grants on `public.alembic_version`, and no restricted `adora_app_runtime` role exists yet.
- **Remediation Prepared:** [`infrastructure/db/sql/supabase_security_hardening.sql`](../../infrastructure/db/sql/supabase_security_hardening.sql) revokes `PUBLIC`/`anon`/`authenticated` privileges on `public.alembic_version` and `adora`, creates least-privilege `adora_app_runtime` (DML only on `adora.*`, read-only `SELECT` on `public.alembic_version` for `/api/v1/ready`, zero DDL), and pins `ALTER ROLE adora_app_runtime SET search_path = pg_catalog, public, extensions`.

### 6.2 Isolated Supabase `0002_atelier → 0011_survey_discovery_ai` Rehearsal (`verification/migration-rehearsal.json`)
Executed on isolated Docker `postgis/postgis:17-3.4` mirroring Supabase (`extensions` PostGIS + `anon`/`authenticated` roles + `0002_atelier` baseline):
- **Pre-Upgrade State:** `0002_atelier`, `30` tables, `272` columns.
- **Backup & Restore Verified:** `pg_dump -Fc` (`86,580` bytes) restored cleanly via `pg_restore` into disposable `adora_supabase_restore_check` (`30` tables, `272` columns, `0002_atelier`).
- **Controlled Transactional Upgrade (`execute_controlled_upgrade`):** Applied all 9 sequential revisions (`0003_service_commerce` through `0011_survey_discovery_ai`) under advisory lock (`7549210831711`) without `alembic stamp head`. Post-upgrade `_audit_sync` **PASSED**: `55` tables, `662` columns, revision `0011_survey_discovery_ai`.
- **Security Hardening Verified:** Post-hardening `public.alembic_version` grants for `anon`/`authenticated`/`PUBLIC` = `[]`; `adora_app_runtime` verified `SELECT`/`INSERT`/`DELETE` on `adora.*` and `SELECT` on `public.alembic_version`, while both DDL (`CREATE TABLE adora.forbidden_ddl_probe`) and `UPDATE public.alembic_version` were **BLOCKED** by PostgreSQL `InsufficientPrivilege`.

### 6.3 Idempotent Cloud Knowledge Bootstrap & Source-Policy Matrix (`verification/cloud-bootstrap-verification.json`)
Executed [`services/api/scripts/cloud_knowledge_bootstrap.py`](../../services/api/scripts/cloud_knowledge_bootstrap.py) twice against the upgraded rehearsal DB:
- **Run 1:** Verified 4 canonical RBAC roles, inserted 2 system settings (`ai_runtime_profile`, `cloud_catalog_manifest`), inserted 34 Vietnam administrative discovery destinations with PostGIS `SRID=4326` centroids, excluded `170` records marked `public_publication_eligible=false` per source policy (`places_inserted=0`), and created 1 initial `super_admin` account (Argon2id).
- **Run 2 (Repeat Idempotency):** `destinations_inserted=0` (`destinations_existing=34`), `policies_inserted=0`, `places_inserted=0`, `admin_created=false` (`admin_existing=true`) — **ZERO duplicates**.
- **Source Permission Matrix:**

| Dataset / Artifact | Storage | Public Publication | Redistribution in Git / Docker | Gemini Transmission |
|---|---|---|---|---|
| `data/demo05/discovery.json` (`170` refs) | Permitted internally | Restricted (`public_publication_eligible: false`) | Already committed compact fixture; restricted rows excluded from public DB bootstrap | **BLOCKED** (raw `osm:`, `overture:`, `geonames:` IDs rejected by `audit_outbound_payload`) |
| `adora-data-workspace` (`coverage-20261126-final-v2`, `407` POIs) | External workspace / private R2 only | Internal reference only (`license_eligible_internal: true`) | **NEVER** committed to Git or baked into Docker image | **BLOCKED** (only opaque tool signals/names permitted via allowlisted tools) |
| Canonical Service Catalog (`ADORA-PLANNING-DEMO`, `100,000 VND`) | Permitted | Permitted with simulated-commerce disclosure | Permitted | Summary metadata only |

### 6.4 Upstash Redis Scoped Cloud Verification (`verification/upstash-redis-verification.json`)
Executed directly against `adora-local-secrets/redis.env` (`rediss://`, `ssl_cert_reqs="required"`):
- **Endpoint:** `endless-collie-250499.upstash.io:6379` (Singapore)
- **Results:** `ping_ok=true` (`399.84 ms` from local PC), `expiring_key_ok=true` (`TTL=30s`), `atomic_lua_rate_limit_ok=true` (`INCREMENT_SCRIPT` returned `[1, 2]`), `test_keys_deleted=2`, `cleanup_verified=true`, `database_flushed=false`, `commands_consumed=7`.
- **Client Hardening:** [`services/api/app/infrastructure/cache.py`](../../services/api/app/infrastructure/cache.py) and [`rate_limit.py`](../../services/api/app/infrastructure/rate_limit.py) upgraded from per-request connections to event-loop-scoped pooled async clients (`max_connections=10`, `socket_connect_timeout=5.0`, `socket_timeout=5.0`, `health_check_interval=30`, `ssl_cert_reqs="required"` for `rediss://`, graceful `close_redis_clients()` on shutdown).

---

## 7. Real 512 MB Render Free Docker Runtime Benchmark (`verification/docker-runtime-benchmark.json`)

Built and benchmarked [`services/api/Dockerfile`](../../services/api/Dockerfile) locally with `--memory=512m --memory-swap=512m`:

| Metric | Measured Result | Render Free Limit / Gate |
|---|---|---|
| **Docker Image Size** | `106.26 MB` (`111,419,484 bytes`) | Lean multi-stage `python:3.12-slim` (excluded offline dev/acquisition libs) |
| **Non-Root Runtime User** | UID `10001` (`adora`) | Non-root mandatory — **PASS** |
| **Image Secret / Dataset Leak Check** | Zero `.env`, zero `docs/`, zero `adora-data-workspace` | **PASS** |
| **Cold Boot to `/api/v1/health` 200 OK** | `2,715.29 ms` (`2.72s`) | Well within Render health timeout — **PASS** |
| **Idle Memory Footprint** | `132.1 MiB / 512 MiB` (`25.80%`) | ~380 MiB headroom — **PASS** |
| **Loaded Memory (15× `/ready` + Pillow PDF)** | `136.0 MiB / 512 MiB` (`26.57%`) | ~376 MiB headroom (no Chromium OOM risk) — **PASS** |
| **Origin Auth Protection** | `/api/v1/health` → `200`; `/api/v1/ready` without token → `403`; with token → `200 ready` | **PASS** |
| **Production API Docs Disabled** | `/docs` → `404`, `/openapi.json` → `404` | **PASS** |
| **In-Process Email Outbox Worker** | Started cleanly in FastAPI lifespan; `SIGTERM` exit code `0` | Free-tier single-service compatible — **PASS** |
| **Lightweight Vietnamese Unicode PDF** | `56,934 bytes` (`%PDF-1.4`, DejaVuSans, deterministic hash) | Zero Chromium binary required — **PASS** |
| **Schema-Mismatch Readiness Guard** | Against unmigrated `0002_atelier` DB → **`503 not_ready`** (`database: unavailable`) | Fail-closed before migration — **PASS** |

> **Important Operational Caveats for Render Free:**
> 1. **15-Minute Idle Spin-Down:** After 15 minutes of inactivity, Render Free spins down `adora-api`; the next request incurs a ~30–60s cold start (BFF routes use bounded timeouts and graceful fallback messaging).
> 2. **Brevo Authorized IP Policy:** Render Free uses shared dynamic outbound IP addresses (static outbound IPs require paid Render tiers). Therefore `EMAIL_DELIVERY_MODE` defaults to `local_sink` on Render until the owner explicitly reviews Brevo's Authorized IP settings before enabling live `EMAIL_DELIVERY_MODE=brevo`.
> 3. **Cloud PDF Renderer:** On Render Free (`ADORA_CLOUD_RUNTIME_ENABLED=true`, no Chromium binary), Travel Dossier PDFs are generated via Pillow + `DejaVuSans` (<20 MB RSS), stored durably in PostgreSQL `service_order_journeys.pdf_bytes` (preserving the immutable `0005_travel_pack_snapshots` trigger & SHA-256 contract), and archived privately to Cloudflare R2 (`private/documents/orders/{order_id}/travel-pack-{sha[:16]}.pdf`) when `DOCUMENT_STORAGE_PROVIDER=r2`.
> 4. **Broken `requirements.lock` Fix:** Fixed a pre-existing Windows-generated editable line (`-e git+...&subdirectory=services\api`) in `services/api/requirements.lock` that would have failed Linux Docker and GitHub Actions builds.

---

## 8. Gemini Free Operational Mode (`free_operational`)

Implemented across [`config.py`](../../services/api/app/core/config.py), [`operational_budget.py`](../../services/api/app/modules/concierge/operational_budget.py), [`provider.py`](../../services/api/app/modules/concierge/provider.py), [`orchestrator.py`](../../services/api/app/modules/concierge/orchestrator.py), [`matching.py`](../../services/api/app/modules/discovery_survey/matching.py), and [`apps/web/src/app/admin/ai/page.tsx`](../../apps/web/src/app/admin/ai/page.tsx):

- **Model Locked to Free Tier:** `gemini-3.5-flash-lite` (`FREE_TIER_VERIFIED_MODELS`); unverified/paid models (e.g., `gemini-3.8-flash`) fail closed with `unverified_free_tier_model`.
- **Verification Blockers Removed for Operational Free Mode:** Zero 24-call cap, zero 6-hour expiration, zero mandatory USD daily/monthly billing budgets, zero artificial daily request cap below Google's native Free Tier quota.
- **Operational Safeguards Enforced:**
  1. Process-wide concurrency semaphore (`ADORA_GEMINI_MAX_CONCURRENT_REQUESTS=3`).
  2. PostgreSQL-backed per-customer (`6 RPM`) & application-level (`12 RPM`) abuse limits under `pg_advisory_xact_lock`.
  3. 15-second short-lived request deduplication cache on Survey intent normalization.
  4. Instant Operations Studio kill-switch (`overlay.ai_force_fallback_only`).
  5. Strict Free-Tier PII protection (`free_tier_pii_blocked`): blocks outbound Free Tier calls if user free text contains email, phone, CCCD/passport, payment card, API token/JWT, or precise GPS coordinates (`fallback_reason="free_tier_pii_blocked"`).
  6. Graceful HTTP `429 RESOURCE_EXHAUSTED` handling returning honest deterministic Vietnamese fallback with zero crash and zero raw provider error exposure.
  7. Zero Google Search or Maps grounding tools enabled (strictly ADORA's 8 internal grounded function declarations).
  8. Full telemetry recorded in `adora.ai_operational_usage` (`free_op:` prefix, `$0.00` cost, actual tokens, HTTP status, latency).

---

## 9. Full Technical Regression & Browser Acceptance Summary

| Check | Command / Scope | Exit Code | Result | Raw Log |
|---|---|---:|---|---|
| **Backend Lint** | `ruff check app tests scripts` | `0` | All checks passed | `logs/ruff.log` |
| **Backend Typecheck** | `mypy app` (strict, 139 files) | `0` | Success: 0 issues | `logs/mypy.log` |
| **Alembic Upgrade & Check** | `alembic upgrade head && alembic check` | `0` | `0011_survey_discovery_ai`, no new ops | `logs/alembic-upgrade.log`, `logs/alembic-check.log` |
| **Schema Compatibility Audit** | `scripts/audit_schema.py` | `0` | `55` tables, `662` cols, `9` FKs, `16` indexes | `logs/audit-schema.log` |
| **V2.1-05 Cloud Unit/Integration** | `pytest tests/test_v2_1_05_cloud_deployment.py -v` | `0` | **`8 passed`** (`0.66s`) | `logs/pytest-v2105.log` |
| **Full Backend Regression** | `pytest -q` | `0` | **`590 passed, 15 skipped, 0 failed`** | `logs/pytest-full.log` |
| **OpenAPI & Client Sync** | `pnpm api:generate && pnpm --filter @adora/api-client build` | `0` | Synced & compiled | `logs/api-generate.log`, `logs/api-client-build.log` |
| **Web TypeScript** | `pnpm --filter @adora/web typecheck` | `0` | 0 errors | `logs/web-typecheck.log` |
| **Web ESLint** | `pnpm --filter @adora/web lint` | `0` | **0 errors** | `logs/web-lint.log` |
| **Web Unit Tests** | `pnpm --filter @adora/web test` | `0` | **`98 passed, 0 failed`** | `logs/web-test.log` |
| **Web Production Build** | `pnpm --filter @adora/web build` | `0` | **`69/69` routes generated** | `logs/web-build.log` |
| **Real Chrome Desktop & Mobile E2E** | `node scripts/verify_v2_1_04_browser.mjs` | `0` | **5 H.264 MP4s + 16 PNGs**, `0` overflow, `0` broken images, `0` console errors | `logs/browser-e2e.log` |

---

## 10. Owner Release Authorization Gate Checklist (Exact Go-Live Order)

Execute the following steps **strictly in order** once the Product Owner approves cloud release:

1. **Review & Push Git Branch:**
   ```bash
   git push -u origin feature/adora-v2.1-commercial-integrations
   ```
   Confirm GitHub Actions `CI` (`javascript`, `api`, `database`, `docker-backend`) passes green on GitHub.
2. **Backup Supabase Before Any Remote DDL:**
   Take an external `pg_dump -Fc` backup of Supabase (`0002_atelier`) over Session Pooler `:5432` outside Git, verify restore onto a disposable local DB, and write the external `backup-manifest.json`.
3. **Execute Controlled Supabase Schema Upgrade (`0002_atelier → 0011_survey_discovery_ai`):**
   ```bash
   cd services/api
   python scripts/supabase_upgrade.py --mode plan
   python scripts/supabase_upgrade.py --mode apply \
     --backup-manifest "<path-outside-git>/backup-manifest.json" \
     --i-confirm-owner-approval
   ```
4. **Apply Supabase Security Hardening & Set `adora_app_runtime` Password:**
   Run `infrastructure/db/sql/supabase_security_hardening.sql` via `psql` (admin session), then set a strong unique password:
   ```sql
   ALTER ROLE adora_app_runtime WITH LOGIN PASSWORD '<owner-generated-strong-password>';
   ```
5. **Run Idempotent Cloud Knowledge Bootstrap:**
   ```bash
   cd services/api
   python scripts/cloud_knowledge_bootstrap.py --admin-email "<owner-admin-email>"
   ```
   *(Supply `ADORA_INITIAL_ADMIN_PASSWORD` in environment; never commit.)*
6. **Create Render Web Service (`adora-api`):**
   Configure using the exact table in **Section 3** (`DATABASE_URL` using `adora_app_runtime`, `REDIS_URL` from `redis.env`, `R2_*` from `r2.env`, `GEMINI_API_KEY`, `ADORA_GEMINI_PROFILE_MODE=free_operational`, `EMAIL_DELIVERY_MODE=local_sink`, generated `JWT_SIGNING_KEY`, `ADORA_ORIGIN_AUTH_SECRET`, `EMAIL_OTP_HMAC_KEY`, `EMAIL_OUTBOX_ENCRYPTION_KEY`).
   Verify `GET https://adora-api.onrender.com/api/v1/health` returns `200` and `GET /api/v1/ready` (with `X-Adora-Origin-Token`) returns `200 {"status":"ready"}`.
7. **Update Vercel Environment Variables & Deploy `adora.name.vn`:**
   Set `ADORA_BACKEND_BASE_URL=https://adora-api.onrender.com`, matching `ADORA_ORIGIN_AUTH_SECRET`, and `ADORA_DEMO_ACCESS_GATE_ENABLED=false` in Vercel Project Settings, then deploy and run GitHub Action `ADORA Cloud Release & Smoke Verification` (`action=smoke-check`).
8. **Optional — Enable Live Brevo Sending on Render:**
   Only after reviewing Brevo's Authorized IP settings for Render's dynamic shared outbound IPs, switch `EMAIL_DELIVERY_MODE=brevo` on Render and send 1 owner-supervised verification email.
9. **Rollback Procedure:**
   - **Frontend rollback:** Instant one-click rollback to prior Vercel deployment.
   - **Backend rollback:** Roll back Render deploy image / commit; set `ADORA_GEMINI_ENABLED=false` or enable Operations Studio AI kill-switch for instant AI isolation.
   - **Database rollback:** Restore the pre-upgrade `pg_dump -Fc` backup archive verified in Step 2 (never run destructive resets blindly).
