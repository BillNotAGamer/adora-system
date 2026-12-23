# ADORA V2.1-05 — Final Cloud Operational Closure Report

**Date:** 09 December 2026  
**Repository:** `BillNotAGamer/adora-system` (`F:\Coding\Adora System Mega Project\adora-system`)  
**Development Branch:** `feature/adora-v2.1-commercial-integrations`  
**Verified Engineering Fix Commit:** `a65ba22b634a549ef4f23c78c4c40608fcdff4b1` (`fix(v2.1): close hosted operational integrations and cloud acceptance`)  
**Parent Commit:** `ee8518679f8bb3f4ec9de05cc1b94dfc196b074c`  
**Verified Remote GitHub Actions CI:** Run **`48303351325`** — **4/4 jobs `completed / success`** (`javascript`, `api`, `database`, `docker-backend`)  
**Frozen `main` SHA:** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9` (untouched)  
**Immutable Release Tag:** `v2.0.0-internal.1` (`f4fea87ffca5741065a96dc85773375871c9db56`, untouched)  
**Protected Archive:** `docs/reports/assets/unrestricted-creative.zip` (SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`, untouched & unstaged)

> **Final Verdict:** **`ADORA V2.1-05 — CLOUD OPERATIONAL / SPECIFIC OWNER ACCEPTANCE GATES PENDING`**

---

## 1. Executive Summary

ADORA's hosted fullstack cloud deployment (`https://adora-system-five.vercel.app` → deployed Render Free `adora-api` → live Supabase PostgreSQL 17.12 / PostGIS 3.3.7 at `0011_survey_discovery_ai` + live Upstash Redis Singapore TLS) is **live, connected, and verified end-to-end across Academic Access Gate, BFF proxy, CSRF, taxonomy/discovery, and Gemini Free Operational Mode status**.

This closure resolved four high-impact engineering and operational defects and achieved a **100% green regression baseline (`606/606` local backend tests with zero skips, `99/99` web unit tests, `0` ESLint errors, full Next.js build, and `4/4` green remote GitHub Actions CI Run `48303351325`)**:

1. **Hosted WOFF2 Font Decoding Defect Fixed & Verified Live (`a65ba22`):** Diagnosed the root cause of `OTS parsing error: invalid sfntVersion: 1008813135` (`apps/web/src/proxy.ts` redirected `/fonts/*.woff2` to `/demo-access` HTML before unlocking the Academic Access Gate). Exempted `/fonts/` in both runtime guard and `config.matcher`, added regression coverage, pushed to GitHub, and verified live on `https://adora-system-five.vercel.app/fonts/be-vietnam-pro-400-vietnamese.woff2` (**HTTP `200 font/woff2`**, valid `wOF2` header, `11,532` bytes pre-unlock) while keeping `/`, `/discover`, `/admin`, and all `/api/*` routes strictly gated.
2. **Critical Super Administrator Provisioning Defect Fixed:** `services/api/scripts/provision_admin.py` previously inserted only `adora.user_roles(role='admin')` without `adora.staff_role_assignments(role_code='super_admin')`, which caused `/api/v1/admin/auth/login` to reject provisioned admins with HTTP `403`. Fixed and verified on isolated disposable PG17 (`super_admin` + all **28/28** Operations Studio permissions, HTTP `200` on `/api/v1/admin/auth/login` and `/api/v1/admin/auth/me`).
3. **All Section 10 Regression & CI Discrepancies Closed:** Resolved `test_cloud_bootstrap.py::test_restricted_bootstrap` and executed all **39/39** cloud-bootstrap tests (including all **15** previously skipped A2 local-admin tests) with zero failures; resolved `test_demo03.py::test_history_survives_price_changes_and_catalog_failure`; kept `schema_audit.py` 100% strict on `0011_survey_discovery_ai` (`55` tables, `662` columns).
4. **Cloud Recovery Runbook Published:** Created `docs/operations/ADORA_V2_1_05_CLOUD_RECOVERY_RUNBOOK.md` covering Gemini fallback/kill-switch, Brevo outages & Render Free sleep pauses, R2 unavailability, Upstash Redis failures, Render cold starts, and rollback.

Remaining gates strictly require explicit owner authorization, owner credentials, or local Chrome remote debugging (`DevToolsActivePort` was unavailable):
- **Credential rotation** of the secrets previously shared in a troubleshooting export (blocker for unrestricted public production).
- **Live Supabase Super Administrator creation** with owner-chosen credentials.
- **Explicit owner authorization & Render env activation** for live **Gemini Free Tier** (max 6 attempts, USD 0.00), **Brevo** (after Render shared Singapore outbound IP review; max 4 emails), and **Cloudflare R2** (max 2 synthetic objects + restart persistence verification).
- **6 genuine hosted Chrome recordings** against `https://adora-system-five.vercel.app` once Chrome remote debugging and the above live services are enabled.

**Total external expenditure incurred in this milestone:** **USD 0.00** (`0` Gemini calls, `0` Brevo emails, `0` R2 writes/deletes).

---

## 2. Hosted Connectivity, Security & Performance Evidence

Probed live against `https://adora-system-five.vercel.app` (evidence: `verification/hosted-connectivity-verification.json`, `verification/cloud-runtime-reliability.json`):

| Check | Endpoint / Route | Observed Live Result | Latency |
|---|---|---|---:|
| Academic Access Gate (Pre-Unlock Pages) | `/`, `/discover`, `/admin` | **HTTP 307 → `/demo-access`** | 252–898 ms |
| Academic Access Gate (Pre-Unlock APIs) | `/api/customer/discovery-survey`, `/api/admin`, `/api/smart-travel` | **HTTP 401** (`Vui lòng xác thực mã truy cập...`) | 241–266 ms |
| Pre-Unlock WOFF2 Font (Post-Fix `a65ba22`) | `/fonts/be-vietnam-pro-400-vietnamese.woff2` | **HTTP 200 `font/woff2` (`wOF2` valid, 11,532 B)** | Live verified |
| Gate Unlock (`POST /api/demo-access`) | Owner passcode (redacted) | **HTTP 200** + `Secure` `adora_demo_gate` cookie | 1,414.2 ms |
| Live Vercel BFF → Render → Supabase | `GET /api/customer/discovery-survey?action=taxonomy` | **HTTP 200** (`407` POIs, `dalat/hanoi/danang-hoian`, `fa7551ff...`) | 1,922 ms first; **792 / 822 ms** warm |
| Live Smart Travel Discovery | `GET /api/smart-travel?action=discovery` | **HTTP 200** (`170` verified entries, `backend-discovery-v2`) | 1,024.0 ms |
| Live Concierge AI Operational Status | `GET /api/customer/concierge?action=status` | **HTTP 200** (`free_operational`, `gemini-3.5-flash-lite`, `live_ai_authorized: false`) | 846.9 ms |
| CSRF Protection | `POST /api/smart-travel?action=recommend` (`Origin: https://evil.example.com`) | **HTTP 403** rejected | Verified |
| Unauthorized Admin Denial | `GET /api/admin?resource=overview` (unauthenticated) | **HTTP 404** denied | Verified |
| Render Hostname Discovery Note | `https://adora-api.onrender.com` | **HTTP 503 Service Suspended** (unrelated Render service; owner's actual Render URL is wired inside Vercel `ADORA_BACKEND_BASE_URL` and verified working via BFF) | Verified |

- **Historical HTTP 404 Incident Reconciliation:** Prior Vercel/Render deployment logs from the resolved 404 incident are not accessible from this workstation; the historical cause is honestly recorded as `UNRESOLVED_HISTORICAL_ROOT_CAUSE_RESOLVED_BY_OWNER` without fabrication.
- **Live Supabase Read-Only Audit (`adora_app_runtime`):** Revision `0011_survey_discovery_ai`, `55` tables, `662` columns, `34` destinations, `562` places (`265` active = `155` GeoNames + `110` Overture; `297` hidden = OSM ODbL-1.0), `1` traveler user, `0` staff role assignments, `1` terminal `local_sink` outbox row (`provider_accepted`, guaranteed never replayed under Brevo).

---

## 3. Regression, CI/CD & Data Governance Verification

- **Remote GitHub Actions CI (`feature/adora-v2.1-commercial-integrations`):**
  - Run **`48303351325`** on **`a65ba22b634a549ef4f23c78c4c40608fcdff4b1`**: **4/4 jobs `completed / success`** (`docker-backend` `148301198329`, `api` `148301198872`, `database` `148301198939`, `javascript` `148301199014`).
  - Prior Run **`48273019405`** on **`ee8518679f8bb3f4ec9de05cc1b94dfc196b074c`**: **`completed / success`**.
- **Full Local Verification (Isolated Disposable PG17 & Redis — Zero Writes to Live Supabase):**
  - Backend `pytest`: **`606 passed, 0 failed, 0 skipped`** (`99.48s`), including all **`39/39`** `test_cloud_bootstrap.py` tests (closing all 15 previously skipped A2 local-admin tests and `test_restricted_bootstrap`) and `test_demo03.py::test_history_survives_price_changes_and_catalog_failure`.
  - Backend `ruff check` & strict `mypy app` (`139` files): **PASS**.
  - `scripts/audit_schema.py`: **PASS** (`55` tables, `662` columns, `9` critical composite FKs, `16` critical indexes, `0011_survey_discovery_ai`).
  - Frontend: `@adora/api-client` build **PASS**, ESLint **`0` errors**, TypeScript **PASS**, `@adora/web` unit tests **`99/99` PASS**, full `pnpm build` **PASS**.
- **Honest Cloud Coverage Disclosure (Section 9):** Supabase holds `34` administrative provinces, `155` independent GeoNames discovery references, and `407` pilot activity references (`562` total rows; `15` OSM discovery entries overlap pilot activity records, `297` OSM ODbL-1.0 rows remain `status='hidden'` with `public_publication_eligible=false` under `academic_preview`).

---

## 4. Consolidated Owner Action & Authorization Handoff

No live provider calls, credential revocations, or admin creations were executed without explicit owner authorization. Execute in order:

1. **Redeploy Render (`adora-api`) to `a65ba22` (or latest branch HEAD)** so backend includes the updated `provision_admin.py` and schema audit fixes (Vercel already auto-deployed `a65ba22` and verified the font fix live).
2. **Provision Initial Super Administrator on Live Supabase** (zero hardcoded passwords):
   ```powershell
   # Load DATABASE_URL and JWT_SIGNING_KEY from F:\Coding\Adora System Mega Project\adora-local-secrets\cloud-release-runtime.env
   cd "F:\Coding\Adora System Mega Project\adora-system\services\api"
   .\.venv\Scripts\python.exe scripts/provision_admin.py --email <your-admin-email> --display-name "ADORA Super Admin" --role-code super_admin --confirm
   ```
3. **Authorize & Activate Remaining Live Services on Render (exact env vars verified from `config.py`):**
   - **Gemini Free Operational Mode (max 6 live verification attempts, USD 0.00, synthetic data only):** Add `GEMINI_API_KEY` + set `ADORA_GEMINI_ENABLED=true` (keep `ADORA_GEMINI_PROFILE_MODE=free_operational`, `ADORA_GEMINI_OPERATIONAL_ENABLED=false`, `ADORA_GEMINI_PLANNER_MODEL=gemini-3.5-flash-lite`, `ADORA_GEMINI_FAST_MODEL=gemini-3.5-flash-lite`).
   - **Brevo Live Transactional Email (max 4 live emails to `BREVO_TEST_RECIPIENT`):** Review Render Free Singapore outbound CIDRs (Render Dashboard → `adora-api` → Connect → Outbound) vs. Brevo Security → Authorized IPs, then set `EMAIL_DELIVERY_MODE=brevo`, `BREVO_LIVE_TEST_ENABLED=true`, `BREVO_LIVE_TEST_MAX_MESSAGES=4`.
   - **Cloudflare R2 Persistent Storage (max 2 synthetic objects + restart persistence check):** Set `R2_ENABLED=true`, `MEDIA_STORAGE_PROVIDER=r2`, `DOCUMENT_STORAGE_PROVIDER=r2` (keep `R2_PUBLIC_ACCESS=false` and normalized `R2_ENDPOINT_URL=https://b77695823dbafff8eb6d7f5d83836d0f.r2.cloudflarestorage.com`).
4. **Rotate Previously Shared Credentials (Required Before Any Unrestricted Public Release):** Follow the coordinated zero-downtime sequence in `verification/credential-security-status.json` across Supabase `adora_app_runtime`, Upstash Redis, `JWT_SIGNING_KEY`, `ADORA_ORIGIN_AUTH_SECRET` (Render + Vercel simultaneously), `EMAIL_OTP_HMAC_KEY`, `EMAIL_OUTBOX_ENCRYPTION_KEY`, `BREVO_API_KEY`, R2 S3 keys, `ADORA_DEMO_ACCESS_PASSCODE`, and `GEMINI_API_KEY` (if exposed).
5. **Enable Chrome Remote Debugging (`chrome://inspect/#remote-debugging`)** when ready to capture the 6 genuine hosted desktop/mobile Chrome recordings against `https://adora-system-five.vercel.app` and promote verdict to `FINAL CLOUD OPERATIONAL CLOSURE PASS / READY FOR V2.1-06`.

---

## 5. Evidence Package

All 12 verification JSONs, regression logs, verified cloud PDFs, and recovery runbook references are archived (outside Git staging) in:
`docs/reports/evidence/V2.1-05-FINAL/ADORA_V2_1_05_FINAL_CLOUD_OPERATIONAL_CLOSURE_REVIEW_PACKAGE.zip`
