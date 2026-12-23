# ADORA V2.1-05 — Authorized Live Activation & Final Closure Report

**Date:** 09 December 2026  
**Repository:** `BillNotAGamer/adora-system` (`F:\Coding\Adora System Mega Project\adora-system`)  
**Branch:** `feature/adora-v2.1-commercial-integrations`  
**Verified Engineering & Reliability Commit:** `7e194fca27e411efb6db2be5071fd9a1a0d11f66` (`fix(v2.1): raise BFF cold-start timeouts, make admin provisioning idempotent, and harden email outage runbook`)  
**Verified Remote GitHub Actions CI:** Run **`48308609261`** — **4/4 jobs `completed / success`** (`docker-backend`, `api`, `database`, `javascript`)  
**Hosted Frontend URL:** `https://adora-system-five.vercel.app`  
**Actual Working Render Backend URL:** `https://adora-api-3baf.onrender.com`  
**Frozen `main`:** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9` (untouched) · **Tag `v2.0.0-internal.1`:** `f4fea87ffca5741065a96dc85773375871c9db56` (untouched) · **Protected Archive:** `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b` (untouched & unstaged)

> **Final Verdict:** **`ADORA V2.1-05 — OPERATIONAL / SPECIFIC OWNER ACTIONS PENDING`**

---

## 1. Executive Summary

All seven operational scopes authorized by the Product Owner were executed up to the exact technical boundary accessible from this workstation (without bypassing provider dashboard MFA/login, inventing owner admin credentials, or incurring charges):

1. **Live Render Backend Discovered & Directly Verified (`https://adora-api-3baf.onrender.com`):**
   - `GET /api/v1/health`: **HTTP 200** (`831.7 ms` first, `403.0 ms` warm) `{"status":"ok","service":"adora-api"}`.
   - `GET /api/v1/ready`: **HTTP 403** unauthorized (`origin_auth_required`), **HTTP 403** wrong token (`origin_auth_invalid`), **HTTP 200** with valid `X-Adora-Origin-Token` (`316.2 ms`, `{"status":"ready","checks":{"database":{"status":"ok"},"redis":{"status":"ok"}}}`).
   - `GET /docs`: **HTTP 404** (hidden in production).
2. **Real Render Free Cold-Start Timeout Incident Caught Live & Fixed (`7e194fc`, CI Run `48308609261` 4/4 GREEN):**
   - Observed live HTTP `503` after ~30s while `adora-api-3baf.onrender.com` was waking from Render Free sleep because BFF routes used `5000–25000 ms` `AbortSignal.timeout` values shorter than cold-start latency.
   - Raised `CLOUD_BACKEND_TIMEOUT_MS` to **`50000 ms`** (safely inside Vercel's `maxDuration = 60` platform ceiling) and applied `maxDuration = 60` + `CLOUD_BACKEND_TIMEOUT_MS` uniformly across all 8 Next.js BFF routes with **zero automatic retries on non-idempotent mutations** and regression coverage (`99/99` web unit tests, `0` ESLint errors, `4/4` GitHub Actions CI).
3. **Authorized Live Cloudflare R2 Persistence & Historical Reconciliation PASSED (`2/2` Objects, Zero Orphans):**
   - **Historical V2.1-02 Audit (Read-Only):** Both unresolved historical keys from `adora-v2-1-02-r2-20261206-ledger.json` returned **`HTTP 404`** on read-only `HeadObject` (confirmed absent — zero orphan objects in bucket `adora-system`!).
   - **Live 2-Object Persistence Test (strictly within max-2 allowance):** Uploaded `1` WebP media object (`106` bytes) + `1` private PDF document (`322` bytes) under `verification/v2-1-05-final-live/` via account-level endpoint `https://b77695823dbafff8eb6d7f5d83836d0f.r2.cloudflarestorage.com`. Verified `PutObject` 200, independent fresh-client `HeadObject`/`GetObject` SHA-256 roundtrip, private-bucket unauthenticated denial (`HTTP 400`), 60-second presigned GET (`HTTP 200` + SHA-256 match), and scoped `DeleteObject` (`HTTP 204`) + post-cleanup `404` absence.
4. **Genuine Hosted Google Chrome Playwright E2E Acceptance & Recordings Against `https://adora-system-five.vercel.app` → `https://adora-api-3baf.onrender.com`:**
   - Captured **3 genuine hosted `.webm` Chrome recordings** (`6.14 MB`, `5.59 MB`, `0.94 MB`) + **10 hosted screenshots** at **Desktop `1440×900`** and **Mobile `390×844`**.
   - **Typography & Responsive Integrity:** All 10 WOFF2 fonts loaded **`200 font/woff2` / `304`** with **zero font console errors** and **zero horizontal overflow** across Desktop (`1440×900`) and Mobile (`390×844`: `/`, `/discover`, `/destinations`).
   - **Full Hosted Customer & Simulated Commerce Lifecycle Verified Live:** Synthetic registration (`202`) → login (`200`) → 3-day Hanoi itinerary compose (`200`) → save journey (`201`) → quote (`200`) → order (`201`, `100,000 VND`) → simulated payment start (`201`) & completion (`200`, `succeeded_demo`) → **fresh hosted Travel Dossier PDF (`1,149,510` bytes, 5 visually verified Vietnamese pages, SHA-256 `9a25c24f...`) + fresh hosted Receipt PDF (`1,267` bytes, SHA-256 `35d4ac4a...` with `NO REAL PAYMENT COLLECTED` & `100,000 VND`)** downloaded directly from live Render via Vercel BFF → logout (`200`) → re-login (`200`) confirming persistence (`saved_journeys=1`, `orders=1`, `paid_orders=1`, `documents=2`) → ordinary customer denied from `/api/admin` (`404`).
5. **Runbook & Admin Idempotency Hardened (`7e194fc`):**
   - Corrected `docs/operations/ADORA_V2_1_05_CLOUD_RECOVERY_RUNBOOK.md` so Brevo outages use **`EMAIL_DELIVERY_MODE=disabled`** (never `local_sink`) to retain pending events durably in PostgreSQL without marking them externally delivered.
   - Made `services/api/scripts/provision_admin.py` **idempotent** for existing matching Super Admins while still strictly refusing to elevate ordinary customer accounts.
   - Resolved `ADORA_GEMINI_OPERATIONAL_ENABLED` directly from source (`orchestrator.py:590-607`): stays **`false`** in `free_operational` mode (only governs paid `operational` billing).

**Total external expenditure incurred:** **USD 0.00** (`0/6` Gemini live calls, `0/4` Brevo live emails, `2/2` R2 synthetic objects cleaned up).

---

## 2. Remaining Owner-Dashboard Actions (Consolidated Handoff)

Because provider CLIs (`render`, `vercel`, `supabase`, `wrangler`) and authenticated owner dashboard/MFA sessions are not present on this workstation (and owner admin credentials are not stored in `adora-local-secrets`), only these 5 owner-controlled actions remain to promote from `OPERATIONAL / SPECIFIC OWNER ACTIONS PENDING` to `FINAL CLOUD OPERATIONAL CLOSURE PASS / READY FOR V2.1-06`:

1. **Render Dashboard (`adora-api-3baf`) — Redeploy & Activate Live Flags:**
   - Redeploy `adora-api-3baf` to latest commit (`7e194fc` / final HEAD).
   - **Gemini Free Mode:** Add `GEMINI_API_KEY` + set `ADORA_GEMINI_ENABLED=true` (keep `ADORA_GEMINI_PROFILE_MODE=free_operational`, `ADORA_GEMINI_OPERATIONAL_ENABLED=false`, `ADORA_GEMINI_PLANNER_MODEL=gemini-3.5-flash-lite`, `ADORA_GEMINI_FAST_MODEL=gemini-3.5-flash-lite`). Verify `/api/customer/concierge?action=status` reports `live_ai_authorized: true`.
   - **Cloudflare R2:** Set `R2_ENABLED=true`, `MEDIA_STORAGE_PROVIDER=r2`, `DOCUMENT_STORAGE_PROVIDER=r2` (keep `R2_PUBLIC_ACCESS=false` and normalized `R2_ENDPOINT_URL=https://b77695823dbafff8eb6d7f5d83836d0f.r2.cloudflarestorage.com`).
2. **Brevo Security → Authorized IPs + Render Email Switch:**
   - Copy Render Singapore outbound CIDRs from **Render Dashboard → `adora-api-3baf` → Connect → Outbound** and add them in **Brevo Security → Authorized IPs** (keep IP protection enabled).
   - Set `EMAIL_DELIVERY_MODE=brevo`, `BREVO_LIVE_TEST_ENABLED=true`, `BREVO_LIVE_TEST_MAX_MESSAGES=4` on Render for the 4-email acceptance (OTP, password recovery, order confirmation, payment confirmation with PDFs), then transition to normal operational delivery settings.
3. **Provision Owner Super Administrator on Live Supabase (Interactive Password):**
   ```powershell
   # Load DATABASE_URL and JWT_SIGNING_KEY from F:\Coding\Adora System Mega Project\adora-local-secrets\cloud-release-runtime.env
   cd "F:\Coding\Adora System Mega Project\adora-system\services\api"
   .\.venv\Scripts\python.exe scripts/provision_admin.py --email <owner-admin-email> --display-name "ADORA Super Admin" --role-code super_admin --confirm
   ```
4. **Coordinated Rotation of Previously Exposed Credentials:** Execute provider resets in Supabase (`adora_app_runtime`), Upstash Redis, Brevo, Cloudflare R2, Google AI Studio, and synchronized Render + Vercel secrets (`JWT_SIGNING_KEY`, `ADORA_ORIGIN_AUTH_SECRET`, `EMAIL_OTP_HMAC_KEY`, `EMAIL_OUTBOX_ENCRYPTION_KEY`, `ADORA_DEMO_ACCESS_PASSCODE`) per `verification/credential-rotation-status.json`.
5. **Final 3 Hosted Live Recordings (Post-Activation):** Once steps 1–3 are live on `adora-api-3baf.onrender.com`, execute the remaining live Gemini (max 6), Brevo (max 4), and Super Admin Operations Studio hosted recordings.

---

## 3. Evidence Package

Archived (outside Git staging) in:
`docs/reports/evidence/V2.1-05-FINAL-LIVE/ADORA_V2_1_05_AUTHORIZED_LIVE_ACTIVATION_CLOSURE_REVIEW_PACKAGE.zip`
