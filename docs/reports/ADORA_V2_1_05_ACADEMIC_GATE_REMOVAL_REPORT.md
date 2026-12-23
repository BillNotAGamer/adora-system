# ADORA V2.1-05 — PERMANENT ACADEMIC ACCESS GATE REMOVAL REPORT

**Date:** 2026-12-13 (UTC)  
**Repository:** `F:\Coding\Adora System Mega Project\adora-system`  
**Branch:** `feature/adora-v2.1-commercial-integrations`  
**Implementation Commit:** `7beaed13f47ec30d7df25029ce25772fb0fd50f0` (`refactor(v2.1): permanently remove academic demonstration access gate`)  
**GitHub Actions CI Run:** `49106560234` (`4/4` jobs `success`: `api`, `javascript`, `docker-backend`, `database`)  
**Protected Archive Check (`docs/reports/assets/unrestricted-creative.zip`):** Untouched, untracked, verified SHA-256 `AB9BCD436EE8E65B314927DA3D822519279FDA9B2D5A69220881731EFE00408B`  

---

## Executive Verdict

**VERDICT: `ADORA — ACADEMIC ACCESS GATE REMOVED / DEPLOYMENT GATES PENDING`**

The Academic Demonstration Gate has been permanently removed at the source level, regression-tested offline and in CI (`49106560234`), pushed to `feature/adora-v2.1-commercial-integrations`, and verified live on the Vercel frontend (`https://adora-system-five.vercel.app/`), where anonymous incognito browsers now load `/` directly with HTTP `200`, `/demo-access` redirects safely to `/` (`307`), `/api/demo-access` returns `404`, and forged `adora_demo_gate` cookies have zero effect.

However, **unrestricted public launch gates remain open** because three owner-dashboard actions cannot be executed from this workstation (`vercel` / `render` CLIs are absent and dashboard sessions require owner credentials/MFA):

1. **Render Backend Redeployment Pending (`CRITICAL` — Public Data Eligibility):** Live probing of `https://adora-system-five.vercel.app/api/smart-travel?action=discovery` (`2026-12-13T12:01Z`) confirmed that Render (`https://adora-api-3baf.onrender.com`, `autoDeploy: false`) is still serving the prior build (`"target": 170`, including `ODbL-1.0` `"id": "osm:way/340128580"` under `academic_preview`). Commit `7beaed13f47ec30d7df25029ce25772fb0fd50f0` updated `render.yaml`, `render-deployment.env`, and backend enforcement so `ADORA_CLOUD_CATALOG_PROFILE=public_unrestricted` excludes all `osm:*` (`ODbL-1.0`) records, but Render must be manually redeployed to `7beaed13` with `ADORA_CLOUD_CATALOG_PROFILE=public_unrestricted`.
2. **Credential Rotation Blocker Pending (`CRITICAL`):** `docs/reports/evidence/V2.1-05-FINAL-LIVE/verification/credential-rotation-status.json` still records `"automated_provider_rotation_executed": false` and `"unrestricted_public_production_blocker": true` for secrets previously exported during cloud troubleshooting.
3. **Vercel Environment Cleanup:** Remove the obsolete preview variables (`ADORA_DEMO_ACCESS_GATE_ENABLED`, `ADORA_DEMO_ACCESS_PASSCODE`, `ADORA_DEMO_ACCESS_COOKIE_SECRET`) in the Vercel Project Settings dashboard (already removed from `F:\Coding\Adora System Mega Project\adora-local-secrets\vercel-preview.env` and `cloud-release-runtime.env`).

---

## 1. Permanent Source-Level Gate Removal

### Deleted Gate Files
- `apps/web/src/proxy.ts` — removed edge proxy enforcing `adora_demo_gate` cookie verification and `/demo-access` redirects.
- `apps/web/src/lib/demo-access-gate.ts` — removed timing-safe passcode hashing, cookie signing/parsing, and 6-hour expiration helpers.
- `apps/web/src/app/demo-access/page.tsx` — removed Academic Demonstration Gate login UI.
- `apps/web/src/app/api/demo-access/route.ts` — removed gate passcode verification and cookie issuance endpoints (`GET`/`POST`/`DELETE`).

### Modified Compatibility & Regression Guards
- `apps/web/next.config.ts` — added `async redirects()` redirecting legacy `/demo-access` and `/demo-access/:path*` browser navigation safely to `/` (`permanent: false`), while `/api/demo-access` is absent (`404`).
- `apps/web/src/lib/backend-origin.test.ts` — replaced obsolete gate cookie tests with regression tests asserting permanent removal of `proxy.ts`, `demo-access-gate.ts`, `demo-access/page.tsx`, `api/demo-access/route.ts`, plus verification of the `next.config.ts` redirect and remote HTTPS `ADORA_ORIGIN_AUTH_SECRET` requirement.
- `apps/web/src/lib/customer-contract.test.ts` — added regression test scanning `apps/web/src` (non-test files) for zero remaining references to `ADORA_DEMO_ACCESS_GATE_ENABLED`, `ADORA_DEMO_ACCESS_PASSCODE`, `ADORA_DEMO_ACCESS_COOKIE_SECRET`, or `adora_demo_gate`.

### Runtime Symbol Audit
- `git grep` across `apps/web/src` (excluding test files), `services/api/app`, `packages/api-client/src`, `.github/workflows`, `render.yaml`, `.env.example`, and `apps/web/next.config.ts` returned **0 matches** (`logs/runtime-gate-symbol-audit.log`).

### External Secrets Cleanup (`F:\Coding\Adora System Mega Project\adora-local-secrets`)
- `vercel-preview.env`: removed `ADORA_DEMO_ACCESS_GATE_ENABLED`, `ADORA_DEMO_ACCESS_PASSCODE`, and `ADORA_DEMO_ACCESS_COOKIE_SECRET`; retained `ADORA_BACKEND_BASE_URL` and `ADORA_ORIGIN_AUTH_SECRET`.
- `cloud-release-runtime.env`: removed `ADORA_DEMO_ACCESS_PASSCODE`; retained runtime DB/JWT/Origin/Email secrets.
- `render-deployment.env`: updated `ADORA_CLOUD_CATALOG_PROFILE=public_unrestricted`.

---

## 2. Preserved Security Architecture

Removal of the demonstration gate did not relax any customer, administrative, or infrastructure control:
- **Origin Authentication:** `ADORA_ORIGIN_AUTH_SECRET` (>= 32 chars) and `ADORA_ORIGIN_AUTH_REQUIRED` remain enforced between Vercel Next.js BFF and Render FastAPI (`apps/web/src/lib/backend-origin.ts`).
- **RBAC & Admin Isolation:** Live incognito `GET https://adora-system-five.vercel.app/admin` without credentials continues redirecting to `/admin/login?next=%2Fadmin` (`hosted-07-admin-unauthorized.png`).
- **Auth & Sessions:** Argon2id password hashing, pinned JWT validation, HttpOnly/Secure/SameSite=Strict refresh cookies with rotation, CSRF `Origin` checks on BFF mutations, fail-closed Redis rate limiting, and private R2 storage remain unchanged.

---

## 3. Public Data Eligibility (`public_unrestricted`) & Transactional Email Honesty

### ODbL-1.0 Exclusion (`public_unrestricted`)
- Configured `render.yaml` and `render-deployment.env` with `ADORA_CLOUD_CATALOG_PROFILE=public_unrestricted`.
- Updated `services/api/app/modules/demo_planning/knowledge.py`, `smart.py`, `services/api/app/modules/concierge/editorial_catalog.py`, `services/api/app/modules/discovery_survey/matching.py`, `composer.py`, `taxonomy.py`, `apps/web/src/lib/smart-travel.ts`, `apps/web/src/components/planner/smart-travel-panel.tsx`, and `apps/web/src/app/destinations/page.tsx`:
  - Under `public_unrestricted`, `discovery()` strictly excludes the 15 `osm:*` (`ODbL-1.0`) entries in `data/demo05/discovery.json` and replaces cluster anchors strictly from verified non-ODbL `Overture Maps` (`CDLA-Permissive-2.0`) places alongside the 155 `GeoNames` (`CC-BY-4.0`) discovery entries (total `169` entries, honest cluster shortfall recomputation, zero `osm:` IDs in `discovery`, `editorial_catalog`, `matching`, `composer`, or `taxonomy`).
  - Existing database rows, historical migrations, and `adora-data-workspace` datasets were preserved unmodified.
- Offline & CI verification (`test_public_unrestricted_excludes_odbl_across_discovery_catalog_and_compose` in `services/api/tests/test_v2_1_05_cloud_deployment.py`): **PASSED**.

### Brevo `local_sink` Honest Registration / Recovery Behavior
- Added `GET /api/v1/auth/email-delivery-status`, `email_delivery_mode` + `external_email_delivered` fields on `RegistrationResponse` (reflected in regenerated `@adora/api-client/src/schema.d.ts`), `X-Adora-Email-Delivery-Mode` response header on auth notice endpoints, and truthful `local_sink` anti-enumeration copy in `services/api/app/modules/identity/router.py` (`test_local_sink_auth_endpoints_do_not_claim_external_inbox_delivery` **PASSED** in CI).
- Updated `apps/web/src/app/api/customer/route.ts` (`GET ?action=email-status` + `register`/`update-pending-email`), `register/page.tsx`, `verify-email/page.tsx`, and `forgot-password/page.tsx` so when external delivery is inactive (`local_sink`), the UI renders `[data-v2a-local-sink-notice]` explaining that OTP/reset emails are recorded in the internal outbox only and not sent to personal inboxes, switching the post-registration CTA to `"Tiếp tục đăng nhập"`. Verified visually in Chromium (`screenshots/desktop-06-register-local-sink-honesty.png`) and unit tests (`customer-contract.test.ts`).

---

## 4. Automated & Browser Verification Summary

| Check | Result | Scope & Notes |
|---|---|---|
| GitHub Actions CI (`49106560234`) `api` | **PASS** | Alembic `upgrade head`, `alembic check`, `audit_schema.py` (`55 tables, 662 columns`), `downgrade 0001` + `upgrade head`, `ruff`, `mypy`, `pytest`: **509 passed, 99 skipped** (skipped = external non-Git `adora-data-workspace` tests excluded by CI policy). |
| GitHub Actions CI (`49106560234`) `database` | **PASS** | `alembic upgrade head` + `tests/db/smoke_test.py` (`55 tables`, PostGIS, constraints). |
| GitHub Actions CI (`49106560234`) `docker-backend` | **PASS** | Non-root UID `10001` image (`adora-api:ci`), verified no `.env`/`docs/`, `app.main.app.title == "ADORA API"`. |
| GitHub Actions CI (`49106560234`) `javascript` | **PASS** | `eslint` (0 errors, 16 warnings), `tsc --noEmit` (0 errors), `@adora/web` tests (**100/100 passed**), Next.js `67` build routes (`/demo-access` and `/api/demo-access` absent). Note: `@adora/mobile` `expo-doctor` ran with `continue-on-error: true` reporting SDK minor package lag (`19/20`). |
| Local `next start` Production Smoke | **PASS** | `13/13` checks (`logs/local-prod-next-smoke.log`): `/` -> `200`, forged `adora_demo_gate` cookie -> `200`, `/demo-access` -> `307 /`, `/demo-access?next=/discover` -> `307 /?next=%2Fdiscover`, `GET`/`POST /api/demo-access` -> `404`, core routes `200`, `.woff2` `200`. |
| Hosted Playwright Desktop + Mobile (`12:01:39Z`) | **PARTIAL (Frontend PASS / Backend Redeploy Pending)** | `https://adora-system-five.vercel.app/` directly serves `/` (`200`), redirects `/demo-access` -> `/` (`307`), returns `404` on `/api/demo-access`, ignores forged `adora_demo_gate`, keeps `/admin` gated (`/admin/login?next=%2Fadmin`), mobile `390x844` overflow `0px`, zero asset errors, `.webm` (`3,910,439` bytes). **Live Render blocker observed:** `/api/smart-travel?action=discovery` on live site still returned Render's prior `170` dataset including `osm:way/340128580`. |

---

## 5. Actionable Owner Dashboard Handoff (Required Before Public Exposure)

1. **Render (`adora-api` / `https://adora-api-3baf.onrender.com`):**
   - Set environment variable `ADORA_CLOUD_CATALOG_PROFILE=public_unrestricted` (matching `render.yaml` and `render-deployment.env`).
   - Trigger **Manual Deploy** of commit `7beaed13f47ec30d7df25029ce25772fb0fd50f0` from `feature/adora-v2.1-commercial-integrations`.
   - Re-verify `GET https://adora-system-five.vercel.app/api/smart-travel?action=discovery` returns **zero `osm:` IDs** and `"target": 169`.
2. **Vercel (`adora-system` Project Settings):**
   - Remove the three obsolete environment variables `ADORA_DEMO_ACCESS_GATE_ENABLED`, `ADORA_DEMO_ACCESS_PASSCODE`, and `ADORA_DEMO_ACCESS_COOKIE_SECRET` from Preview/Production environment settings (keep `ADORA_BACKEND_BASE_URL` and `ADORA_ORIGIN_AUTH_SECRET` untouched).
3. **Credential Rotation:**
   - Complete provider-dashboard rotation for the exposed troubleshooting credentials tracked in `docs/reports/evidence/V2.1-05-FINAL-LIVE/verification/credential-rotation-status.json` and update `render-deployment.env`, `vercel-preview.env`, and `cloud-release-runtime.env`.

---

## 6. Lưu ý cập nhật tài liệu báo cáo / thuyết trình (`report docs for presentation`)

*(Không chỉnh sửa trực tiếp các file trong `F:\Coding\Adora System Mega Project\report docs for presentation` theo phạm vi bàn giao; mục này ghi nhận danh sách các tài liệu hiện vẫn mô tả trạng thái lịch sử có Cổng truy cập học thuật `/demo-access` trước commit `7beaed13f47ec30d7df25029ce25772fb0fd50f0`:)*

- **Tài liệu Word bị ảnh hưởng mô tả luồng `/demo-access` / ảnh minh họa cũ:**
  - `01_Kiem_thu_he_thong.docx`
  - `02_Ket_qua_xay_dung_cac_module.docx`
  - `04_Moi_truong_va_cai_dat_thuc_nghiem.docx`
  - `05_Danh_muc_hinh_anh_minh_hoa.docx`
  - `06_Bang_tong_hop_thanh_tuu_ky_thuat.docx`
  - `README.md`
- **Ảnh chụp màn hình lịch sử thuộc cổng học thuật (`/demo-access`):**
  - `07_Hinh_anh_giao_dien/01_Trang_chu_va_nhan_dien/Hinh_001_cong_truy_cap_hoc_thuat.png`
  - `07_Hinh_anh_giao_dien/11_Admin_Operations_Studio/Hinh_045_admin_dang_nhap_hosted.png`
  - `07_Hinh_anh_giao_dien/12_Giao_dien_mobile/Hinh_063_mobile_cong_truy_cap_390.png`
- **Sơ đồ kỹ thuật có nút/lớp kiểm soát Cổng truy cập trình diễn (`08_So_do_ky_thuat/`):**
  - `SD_01_Kien_truc_tong_the_he_thong` (`.mmd`, `.png`, `.svg`)
  - `SD_04_UML_Use_Case_Tong_quat` (`.mmd`, `.png`, `.svg`)
  - `SD_23_Activity_Hanh_trinh_Khach_hang_EndToEnd` (`.mmd`, `.png`, `.svg`)
  - `SD_25_Bao_mat_va_Kiem_soat_Truy_cap` (`.mmd`, `.png`, `.svg`)

Khi hoàn tất 3 bước dashboard ở Mục 5, đội ngũ thuyết trình có thể thay thế `Hinh_001` và `Hinh_063` bằng các ảnh trực tiếp trang chủ (`hosted-01-direct-homepage.png`, `hosted-mobile-01-direct-homepage.png`) trong gói bằng chứng `docs/reports/evidence/V2.1-05-GATE-REMOVAL/`.

---

## 7. Evidence Inventory

All raw logs, Playwright verification JSON, PNG screenshots, and WebM video recording are archived under `docs/reports/evidence/V2.1-05-GATE-REMOVAL/` and packaged in `ADORA_V2_1_05_ACADEMIC_GATE_REMOVAL_REVIEW_PACKAGE.zip`.
