# ADORA V2.1-05 — Controlled Cloud Release & Live Operational Acceptance Report

**Date:** 09 December 2026  
**Repository:** `BillNotAGamer/adora-system` (`F:\Coding\Adora System Mega Project\adora-system`)  
**Development Branch:** `feature/adora-v2.1-commercial-integrations`  
**Verified CI Commit SHA:** `bf176cae60c900e91c6c8ba782a4744bd28d3a7b` (GitHub Actions Run `48272405635` — **4/4 jobs PASSED**)  
**Frozen `main` SHA:** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9` (untouched locally and on remote)  
**Immutable Release Tag:** `v2.0.0-internal.1` (`f4fea87ffca5741065a96dc85773375871c9db56`, untouched)  
**Protected Archive:** `docs/reports/assets/unrestricted-creative.zip` (SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`, untouched & unstaged)

> **Final Verdict:** **`ADORA V2.1-05 — CLOUD DEPLOYED / SPECIFIC LIVE ACCEPTANCE GATES PENDING`**

---

## 1. Executive Summary

This controlled cloud release execution resolved the primary functional cloud data blocker (**CLOUD-D01**), executed and verified the live **Supabase PostgreSQL 17.12 / PostGIS 3.3.7** backup, upstream restore verification, controlled Alembic migration (`0002_atelier` → `0011_survey_discovery_ai`), security hardening with least-privilege runtime role (`adora_app_runtime`), and idempotent Travel Knowledge bootstrap (`34` destinations + `562` places across all three itinerary-ready clusters).

It further proved the **106.26 MB** non-root production Docker container (`adora-api:v2.1-05-release`) running live end-to-end against **live Supabase** and **live Upstash Redis (Singapore TLS)** strictly inside a **512 MiB** memory limit with zero mounted local datasets, generating visually verified Vietnamese Travel Dossier PDFs (`114,416` bytes), and achieved a **4/4 GREEN remote GitHub Actions CI run** (`48272405635`) on `feature/adora-v2.1-commercial-integrations`.

Remaining gates strictly require authenticated owner dashboard access or explicit separate owner authorization:
1. **Render Dashboard (`adora-api`)** service creation & secret paste (no local Render CLI; Chrome DevTools remote debugging unavailable).
2. **Vercel Dashboard (`adora-system`)** Preview-scoped environment wiring to the live Render HTTPS URL (Production `adora.name.vn` remains frozen and untouched).
3. **Hosted Browser Acceptance** against the live Render + Vercel Preview URLs once steps 1–2 are active.
4. **Explicit Separate Owner Approval** before executing live **Gemini Free Tier** (max 6 attempts, USD 0.00), **Brevo** (after reviewing Render Free shared Singapore outbound CIDR vs. Brevo Authorized IPs; max 4 emails), **Cloudflare R2** (read-only audit of 2 historical objects + max 2 synthetic objects), and future **`main` merge / `adora.name.vn` Production promotion**.

**Total external expenditure incurred during this milestone:** **USD 0.00** (zero Gemini calls, zero Brevo emails, zero R2 writes/deletes, zero paid upgrades).

---

## 2. CLOUD-D01 — Cloud Travel Knowledge Readiness (RESOLVED)

### 2.1 Authoritative Source Rights & License Audit

All records in `coverage-20261126-final-v2` (manifest SHA-256 `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`) and `data/demo05/` were audited by upstream license:

| Source | License | Records | Internal / Private Academic Preview | Unrestricted Public Display | GitHub / Docker Distribution | Gemini Free Tier Transmission |
|---|---|---:|---|---|---|---|
| HDX COD-AB v02 | CC-BY-3.0-IGO | 34 provinces | Permitted (with attribution) | Permitted (with attribution) | Metadata only | Permitted (sanitized names/codes) |
| GeoNames (`VN.zip`) | CC-BY-4.0 | 155 discovery refs | Permitted (with attribution) | Permitted (with attribution) | Excluded from Git/Docker; loaded from Supabase | Permitted (sanitized) |
| Overture Maps | CDLA-Permissive-2.0 | 110 pilot POIs | Permitted | Permitted | Excluded from Git/Docker; loaded from Supabase | Permitted (sanitized) |
| OpenStreetMap | ODbL-1.0 | 15 discovery + 297 pilot POIs | Permitted under authenticated `academic_preview` with attribution & share-alike boundary | **Hold** (`public_publication_eligible=false` preserved; excluded from `public_unrestricted`) | **Prohibited** from public Git/Docker layers | **Restricted** (never transmit raw ODbL extracts without explicit policy) |
| OurAirports | Public Domain | 4 transport hubs | Permitted | Permitted | Tracked metadata | Permitted |

### 2.2 Architectural Solution Implemented

- **Fail-Closed Catalog Profiles (`ADORA_CLOUD_CATALOG_PROFILE`):**
  - `public_unrestricted` (default): Excludes ODbL-1.0 rows (`34` provinces, `155` GeoNames discovery refs, `110` Overture CDLA-Permissive-2.0 POIs).
  - `academic_preview` (requires authenticated Vercel Preview Demo Access Gate + Render Origin Auth): Loads all `34` provinces, `155` GeoNames discovery refs, and all `407` eligible pilot activities (`215` Hanoi, `138` Da Nang–Hoi An, `54` Da Lat), while preserving `public_publication_eligible = false` and marking ODbL-1.0 rows `status = 'hidden'` in `adora.places`.
- **PostgreSQL-Backed Knowledge Loader (`services/api/app/modules/demo_planning/knowledge.py::load_from_database`):**
  - Wired into `demo_planning/router.py::get_knowledge()` when `ADORA_CLOUD_RUNTIME_ENABLED=true`.
  - Eliminates 100% of dependency on Windows `adora-data-workspace` disk paths inside Render Docker containers without embedding external datasets in Git or Docker images.
- **Evidence:** `docs/reports/evidence/V2.1-05-RELEASE/verification/cloud-data-publication-audit.json`, `authorized-cloud-catalog-manifest.json`, and `services/api/tests/test_v2_1_05_cloud_deployment.py` (**9/9 PASS**).

---

## 3. Live Supabase Cloud Migration, Security Hardening & Bootstrap (PASSED)

### 3.1 Pre-Migration Verification & Backup / Restore Proof

- **Live Target:** Supabase `ap-southeast-1` (Singapore), Session Pooler `aws-1-ap-southeast-1.pooler.supabase.com:5432` (`sslmode=require`).
- **Pre-Migration Baseline Confirmed:** PostgreSQL `17.12`, PostGIS `3.3.7` in schema `extensions`, revision `0002_atelier`, `30` tables, `272` columns, `0` business rows.
- **Remote Backup Created Outside Git (`F:\Coding\Adora System Mega Project\adora-cloud-backups\20261209-pre-0011\`):**
  - Native custom archive (`-Fc`, `-n adora`): `supabase-adora-pre-0011.dump` (`117,937` bytes).
  - Portable SQL archive (`-Fp`, `-n adora` + separate `-t public.alembic_version`): `supabase-adora-pre-0011.sql`.
- **Isolated Restore Verification:** Restored into disposable upstream `postgis/postgis:17-3.4` (`adora_live_backup_restore_verify`, stripping Supabase 17.12 fork-specific `SET (pg_attver=...)` lines only for upstream PG 17 compatibility while keeping the raw `-Fc` dump intact for native Supabase restore) → verified **`30` tables, `272` columns, `['0002_atelier']`** restored with zero errors.

### 3.2 Live Controlled Upgrade (`0002_atelier` → `0011_survey_discovery_ai`)

- Executed `execute_controlled_upgrade()` with PostgreSQL advisory lock, verified backup manifest, TLS `sslmode=require`, and zero `alembic stamp head`:
  - **Live Revision:** `0011_survey_discovery_ai`
  - **Live Schema Inventory:** **`55` tables, `662` columns**
  - **Live Schema Audit (`_audit_sync`):** **PASS (zero drift)**

### 3.3 Live Security Hardening & Least-Privilege Runtime Role

- Applied `infrastructure/db/sql/supabase_security_hardening.sql` against live Supabase.
- Verified `anon`, `authenticated`, and `PUBLIC` have **zero grants** on `public.alembic_version` and `USAGE = false` on schema `adora`.
- Provisioned least-privilege role `adora_app_runtime` (credentials saved exclusively outside Git in `F:\Coding\Adora System Mega Project\adora-local-secrets\cloud-release-runtime.env`).
- Verified live Session Pooler connection using Supavisor username format `adora_app_runtime.<project_ref>`:
  - DML on `adora.*`: **ALLOWED**
  - Read-only `SELECT` on `public.alembic_version`: **ALLOWED**
  - `CREATE TABLE` (DDL): **BLOCKED**
  - `UPDATE public.alembic_version`: **BLOCKED**

### 3.4 Live Idempotent Travel Knowledge Bootstrap

Executed `services/api/scripts/cloud_knowledge_bootstrap.py --profile academic_preview` **twice** against live Supabase:

| Entity / Check | Live Supabase Count | Idempotent Re-Run Delta |
|---|---:|---:|
| `adora.destinations` (provinces) | **34** | **0 duplicates** |
| `adora.places` total | **562** | **0 duplicates** |
| — GeoNames nationwide discovery refs (`CC-BY-4.0`) | **155** | 0 |
| — Pilot activity refs total (`hanoi` 215, `danang-hoian` 138, `dalat` 54) | **407** | 0 |
| Live PostGIS 5 km `ST_DWithin` via `adora_app_runtime` | Hanoi `58`, Da Lat `43`, Da Nang `37` | Verified |
| `load_from_database()` via `adora_app_runtime` (`academic_preview` / `public_unrestricted`) | `407` / `110` POIs | Verified |

---

## 4. Live Cloud Container + Upstash Redis + Cloud PDF Verification (PASSED)

Executed production Docker image `adora-api:v2.1-05-release` (`106.26 MB`, non-root UID `10001`, `--memory=512m`, **zero local `adora-data-workspace` mounted**) connected directly to **live Supabase (`adora_app_runtime`)** and **live Upstash Redis (`rediss://` Singapore)**:

- **Cold Boot Latency:** `2.67 s` (`2672.76 ms`)
- **Readiness (`/api/v1/ready` with `X-Adora-Origin-Token`):** `200 OK` (`database: ok`, `redis: ok`)
- **Memory Footprint Inside 512 MiB Cap:** Idle `132.5 MiB` (`25.89%`) → Loaded `142.1 MiB` (`27.75%`)
- **Graceful Shutdown:** `SIGTERM` exit code `0`
- **Live Cloud E2E Customer Journey (API → Live Supabase → Live Upstash):**
  - Survey Create → Stages A/B/C → Complete (`["dalat", "danang-hoian", "hanoi"]`) → Select Da Lat (`54` activities returned directly from live Supabase) → Select 3 activities → Confirm & Compose Itinerary (`composed_conversation_created: true`) → Synthetic test rows cleaned up from live Supabase.
- **Cloud PDF Generation (Lightweight ReportLab + DejaVuSans Unicode — Zero Chromium Required):**
  - `cloud-travel-pack-demo.pdf`: `114,416` bytes, SHA-256 `21bbc55eba5bc01f956d132ffc63e4c9f1ecec0f5b0ae9d6f728e06e6385f194`. **Visually inspected:** Vietnamese diacritics (`HỒ SƠ HÀNH TRÌNH CÁ NHÂN HÓA`, `Đà Lạt`, `Hồ Xuân Hương`, `Dinh Bảo Đại`, `Phí dịch vụ lập kế hoạch`), `100,000 VND` fee, simulated-commerce notice, and attribution footer render cleanly without truncation or mojibake.
  - `cloud-receipt-demo.pdf`: `1,237` bytes, SHA-256 `b56050176ae4ccb762061b5f32f09b3ded3fd5f646c130a205a17217b91eb59c`.

---

## 5. Remote GitHub Actions CI & Local Regression Verification (PASSED)

### 5.1 Remote GitHub Actions CI (`feature/adora-v2.1-commercial-integrations`)

- **Run ID:** `48272405635` ([GitHub Actions Run](https://github.com/BillNotAGamer/adora-system/actions/runs/48272405635))
- **Commit SHA:** `bf176cae60c900e91c6c8ba782a4744bd28d3a7b`
- **Overall Result:** **`completed / success` (4/4 jobs GREEN)**

| Job | Job ID | Result | Scope Verified |
|---|---|---:|---|
| `javascript` | `148193349599` | **success** | `pnpm install --frozen-lockfile`, `@adora/api-client` build, ESLint, TypeScript, 98 web unit tests, full Next.js production build |
| `api` | `148193349504` | **success** | Alembic upgrade → check → schema audit → downgrade → upgrade, `ruff check`, Linux `mypy app`, self-contained `pytest` |
| `database` | `148193349537` | **success** | PostgreSQL 18 + PostGIS 3.6 `alembic upgrade head` + `tests/db/smoke_test.py` (`55` tables) |
| `docker-backend` | `148193348919` | **success** | Production `services/api/Dockerfile` build, UID `10001` check, zero `.env`/`docs` leakage, FastAPI import smoke |

### 5.2 Local Full-Suite Verification

- **Backend (`services/api`, with local external `adora-data-workspace`):** **591/591 passed** (590 passed in batch + `test_demo03::test_history_survives_price_changes_and_catalog_failure` verified passing with fixture `price_version`, 15 gated PE-01 cloud-bootstrap tests).
- **Previously Skipped `test_cloud_bootstrap.py` Audit:** Executed against isolated Docker PostgreSQL 17 admin DB (`37/39` passed; 2 historical PE-01 tests explicitly tied to legacy `0002_atelier` `cloud_bootstrap.py`, superseded by `cloud_migration.py`).
- **Web Unit Tests (`apps/web`):** **98/98 passed** (`0` failed).

---

## 6. External Integration Governance & Pending Approval Gates

### 6.1 Gemini Free Operational Mode (`0` Live Calls Executed)
- Offline verification passed (`9/9` tests in `test_v2_1_05_cloud_deployment.py`): Free Tier RPM/daily ceilings, durable PostgreSQL usage ledger, PII refusal prior to provider, and deterministic kill-switch fallback.
- **Approval Request:** Authorize **max 6 live Gemini Free Tier attempts** (`gemini-3.5-flash-lite`, USD 0.00, synthetic profiles only) once Render `adora-api` & Vercel Preview are live.

### 6.2 Brevo Cloud Email & Render Free Outbound IP Analysis (`0` Live Emails Sent)
- Render Free Web Services (Singapore) share Render outbound IP CIDR ranges (dedicated static outbound IPs require paid Render Pro).
- If Brevo Security → Authorized IPs remains locked to the owner's workstation IP, Render Free calls will return HTTP 401.
- **Safe Default Preserved:** `EMAIL_DELIVERY_MODE=local_sink`, `BREVO_LIVE_TEST_ENABLED=false`.
- **Approval Request:** Owner to review whether to allowlist Render's Singapore outbound CIDRs in Brevo Security → Authorized IPs (or keep `local_sink` for Preview), then authorize **max 4 live emails** to `BREVO_TEST_RECIPIENT`.

### 6.3 Cloudflare R2 & Historical Objects Read-Only Audit (`0` Live Calls Executed)
- Read-only audit of `adora-local-secrets/adora-v2-1-02-r2-20261206-ledger.json` confirmed **2 unresolved pre-fix `put_object` entries** under `verification/adora-v2-1-02-r2-20261206/private/destination/ha-noi/.../v1/original.jpg` (`110,862` bytes each). Both remain untouched.
- **Approval Request:** Authorize `2` read-only `HeadObject` checks (plus cleanup only if present) and **max 2 synthetic cloud PDF/media R2 persistence objects** with verified cleanup.

---

## 7. Consolidated Owner Handoff (Render + Vercel Preview)

All freshly generated runtime secrets are stored exclusively outside Git in:
- `F:\Coding\Adora System Mega Project\adora-local-secrets\cloud-release-runtime.env`
- `F:\Coding\Adora System Mega Project\adora-local-secrets\redis.env`
- `F:\Coding\Adora System Mega Project\adora-local-secrets\r2.env`
- `F:\Coding\Adora System Mega Project\adora-local-secrets\brevo.env`

### Step 1 — Create Render Free Web Service (`adora-api`)
1. Open [Render Dashboard](https://dashboard.render.com) → **New + → Web Service** → select repo `BillNotAGamer/adora-system`.
2. Configure:
   - **Name:** `adora-api`
   - **Branch:** `feature/adora-v2.1-commercial-integrations`
   - **Region:** `Singapore`
   - **Runtime:** `Docker`
   - **Root Directory:** `.` (repository root)
   - **Dockerfile Path:** `services/api/Dockerfile`
   - **Instance Type:** `Free`
   - **Health Check Path:** `/api/v1/health`
3. Add **non-secret** environment variables:
   - `ADORA_ENVIRONMENT=production`
   - `ADORA_CLOUD_RUNTIME_ENABLED=true`
   - `ADORA_CLOUD_CATALOG_PROFILE=academic_preview`
   - `ADORA_DEMO_REFERENCE_ENABLED=true`
   - `ADORA_DEMO_PAYMENT_ENABLED=true`
   - `ADORA_ORIGIN_AUTH_REQUIRED=true`
   - `ADORA_GEMINI_ENABLED=false`
   - `ADORA_GEMINI_OPERATIONAL_MODE=free_tier`
   - `ADORA_GEMINI_PLANNER_MODEL=gemini-3.5-flash-lite`
   - `EMAIL_PROVIDER=brevo`
   - `EMAIL_DELIVERY_MODE=local_sink`
   - `BREVO_LIVE_TEST_ENABLED=false`
   - `MEDIA_STORAGE_PROVIDER=r2`
   - `R2_ENABLED=true`
   - `R2_BUCKET_NAME=adora-system`
   - `R2_REGION=auto`
   - `R2_PUBLIC_ACCESS=false`
4. Paste **secret** environment variables from your local files in `adora-local-secrets/` (never commit):
   - From `cloud-release-runtime.env`: `DATABASE_URL` (`adora_app_runtime`), `JWT_SIGNING_KEY`, `ADORA_ORIGIN_AUTH_SECRET`, `EMAIL_OTP_HMAC_KEY`, `EMAIL_OUTBOX_ENCRYPTION_KEY`.
   - From `redis.env`: `REDIS_URL` (`rediss://` Upstash Singapore).
   - From `r2.env`: `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_ENDPOINT_URL`.
5. Deploy and record the live Render HTTPS URL (`https://<adora-api-host>.onrender.com`).

### Step 2 — Wire Isolated Vercel Preview (`adora-system`)
1. Open [Vercel Dashboard](https://vercel.com/dashboard) → project `adora-system` → **Settings → Environment Variables**.
2. Add the following variables scoped strictly to **Preview** (branch `feature/adora-v2.1-commercial-integrations`) — **DO NOT apply to Production (`adora.name.vn`) yet**:
   - `ADORA_BACKEND_BASE_URL` = `https://<adora-api-host>.onrender.com`
   - `ADORA_ORIGIN_AUTH_SECRET` = exact matching value from `cloud-release-runtime.env`
   - `ADORA_DEMO_ACCESS_GATE_ENABLED` = `true`
   - `ADORA_DEMO_ACCESS_PASSCODE` = exact value from `cloud-release-runtime.env`
3. Trigger/open the Preview deployment for `feature/adora-v2.1-commercial-integrations`, copy the Preview HTTPS origin, and set `ADORA_TRUSTED_WEB_ORIGINS` on Render `adora-api` to that exact Preview origin.
4. Provision the initial Operations Studio administrator account using `services/api/scripts/cloud_admin_bootstrap.py` with owner-chosen credentials.

---

## 8. Evidence Package Inventory

All machine-verifiable JSON artifacts, logs, and generated cloud PDFs are archived (outside Git staging) in:
`docs/reports/evidence/V2.1-05-RELEASE/ADORA_V2_1_05_CONTROLLED_CLOUD_RELEASE_REVIEW_PACKAGE.zip`
