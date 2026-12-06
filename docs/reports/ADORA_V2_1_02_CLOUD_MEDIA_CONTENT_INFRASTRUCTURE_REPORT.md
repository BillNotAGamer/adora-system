# ADORA V2.1-02 — Cloud Media & Content Infrastructure Acceptance Report

**Verdict:** **`ADORA V2.1-02 — CLOUD MEDIA INTEGRATION VERIFIED / READY FOR OWNER ACCEPTANCE`**  
**Date:** 2026-12-06  
**Branch:** `feature/adora-v2.1-commercial-integrations`  
**Schema Revision:** `0010_cloud_media_assets` (`53` tables, `622` columns)

---

## 1. Baseline Verification & Housekeeping

- **Starting Baseline Verified:**
  - Branch: `feature/adora-v2.1-commercial-integrations`
  - Starting HEAD: `efd48292275e564c22073efdde6c33fce42ccbe2` (`fix(v2.1): close Brevo live delivery and email safety acceptance`)
  - Parent: `20ccaed7d93408eb465f8c70d6f2276908374b9f`
  - Frozen `main` (untouched): `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9`
  - Immutable release tag `v2.0.0-internal.1` (untouched): `f4fea87ffca5741065a96dc85773375871c9db56`
  - Protected archive `docs/reports/assets/unrestricted-creative.zip` (untouched & unstaged): SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`
- **Previous Brevo Live Campaign Closed Safely:**
  - External campaign ledger `adora-v2-1-01c-20261206` permanently closed (`closed_at: 2026-12-06T09:47:41.894312+00:00`) while preserving actual consumption history (`4 / 8` emails confirmed received by Product Owner). Brevo remained strictly in `local_sink` (`BREVO_LIVE_TEST_ENABLED=false`) throughout V2.1-02; zero live emails were sent.
- **Cloudflare R2 Connectivity Preflight:**
  - Verified read-only connectivity against private bucket `adora-system` (`region=auto`, `ListObjectsV2 MaxKeys=1`, `HTTP 200`, zero credentials or object inventories logged).
  - Identified and safely handled two real-world Cloudflare R2 S3 contract details without modifying `r2.env`:
    1. Normalized bucket-suffixed dashboard endpoint URLs (`https://<account>.r2.cloudflarestorage.com/adora-system` → `https://<account>.r2.cloudflarestorage.com`) while strictly enforcing HTTPS and account-host binding.
    2. Configured `boto3 >= 1.36` R2 compatibility (`request_checksum_calculation="when_required"`, `response_checksum_validation="when_required"`) and stripped `Expect: 100-continue` on `before-send.s3.*` so `PutObject` operates reliably through HTTPS proxies.

---

## 2. Implemented Architecture

### 2.1 Settings Contract (`services/api/app/core/config.py`)

All 23 owner-managed environment keys are supported with safe offline local defaults (`MEDIA_STORAGE_PROVIDER=local`, `R2_ENABLED=false`, `R2_PUBLIC_ACCESS=false`, `R2_LIVE_TEST_ENABLED=false`):

| Key | Default | Governance Enforcement |
|---|---|---|
| `MEDIA_STORAGE_PROVIDER` | `local` | `local` or `r2`; `r2` requires `R2_ENABLED=true` and valid endpoint/credentials |
| `R2_ENABLED` | `false` | Explicit opt-in only; never silently falls back to local on R2 write failure |
| `R2_ACCOUNT_ID`, `R2_ENDPOINT_URL`, `R2_BUCKET_NAME` | `""`, `""`, `adora-system` | Strict HTTPS + `<account_id>(.<jurisdiction>)?.r2.cloudflarestorage.com` host validation |
| `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | `None` (`SecretStr`) | Never persisted to `v2-runtime.json`, never logged, never returned to Admin UI |
| `R2_REGION` | `auto` | Official Cloudflare R2 S3 region |
| `R2_PRIVATE_PREFIX`, `R2_PUBLISHED_PREFIX`, `R2_TEST_PREFIX` | `private/`, `published/`, `verification/` | Traversal, leading `/`, and backslash blocked |
| `R2_PUBLIC_ACCESS`, `R2_PUBLIC_BASE_URL` | `false`, `""` | Hard validator rejects `R2_PUBLIC_ACCESS=true` (private bucket invariant) |
| `R2_PRESIGNED_URL_EXPIRY_SECONDS` | `300` | Bounded `30..900` seconds |
| `R2_LIVE_TEST_ENABLED`, `R2_LIVE_CAMPAIGN_ID`, `R2_LIVE_CAMPAIGN_LEDGER_FILE` | `false`, `None`, `None` | Requires external file-locked ledger outside Git |
| `MEDIA_MAX_UPLOAD_MB`, `MEDIA_MAX_BATCH_FILES`, `MEDIA_MAX_IMAGE_PIXELS` | `15`, `10`, `40000000` | Enforced on magic-byte & Pillow decode |
| `MEDIA_OPTIMIZED_FORMAT`, `MEDIA_WEBP_QUALITY` | `webp`, `85` | WebP quality `50..95` |
| `MEDIA_THUMBNAIL_WIDTH`, `MEDIA_CARD_WIDTH`, `MEDIA_HERO_WIDTH` | `480`, `960`, `1920` | Aspect ratio preserved; never upscaled |

### 2.2 Additive Database Changes (`0010_cloud_media_assets`)

- **Migration files:** `infrastructure/db/sql/0010_cloud_media_assets.sql` & `services/api/alembic/versions/0010_cloud_media_assets.py` (`down_revision = "0009_email_live_campaign_quota"`).
- **Extended `adora.cms_media_assets`:** Raised max byte check to 15 MB (`15728640`), added `withdrawn` status, persisted `storage_provider`, `storage_bucket`, `storage_key`, `entity_type`, `entity_id`, `category`, `is_representative`, `source_reference`, `width`, `height`, `processing_status`, `processing_error`, `version_no`, `revision_no` (optimistic concurrency lock), `replaced_by_asset_id`, `published_at`, `withdrawn_at`, `withdrawn_by`, `withdrawal_reason`, and `campaign_id`.
- **Added `adora.cms_media_variants`:** Immutable versioned variant records (`thumbnail`, `card`, `hero`) storing `storage_provider`, `storage_bucket`, `storage_key`, `mime_type`, `byte_size`, `width`, `height`, `sha256`, and `is_active`.
- **Added `adora.cms_media_revisions`:** Immutable audit/version timeline (`uploaded`, `replaced`, `metadata_updated`, `submitted`, `approved`, `published`, `withdrawn`, `rejected`, `archived`, `cleanup_orphan`) with `operation_id`, `original_storage_key`, `original_sha256`, and `variant_manifest`.
- **Schema Audit Verified:** `PASS: 53 tables, 622 columns, 9 critical composite foreign keys, 16 critical indexes, revision 0010_cloud_media_assets`.

### 2.3 Storage Adapter, Image Pipeline & Governed Lifecycle

- **Storage Abstraction (`services/api/app/modules/media/storage.py`):**
  - `LocalFilesystemMediaStorage` and `CloudflareR2MediaStorage` implement a single async `MediaStorageBackend` protocol.
  - All synchronous boto3 and filesystem I/O execute via `asyncio.to_thread(...)` so FastAPI's event loop is never blocked.
  - Explicit failure classification (`authentication_error`, `permission_error`, `not_found`, `network_error`, `configuration_error`, `integrity_mismatch`) with zero silent R2-to-local fallback.
  - Compensating orphan cleanup tags newly written objects with `operation-id` and verifies ownership metadata via `HeadObject` before removing failed-operation keys.
- **Image Pipeline (`services/api/app/modules/media/image_pipeline.py`):**
  - Bounded concurrency (`asyncio.Semaphore(4)`), magic-byte validation (`JPEG`/`PNG`/`WebP`), Pillow decompression-bomb guard (`Image.MAX_IMAGE_PIXELS`), `ImageOps.exif_transpose` orientation normalization, complete EXIF/GPS/XMP/IPTC stripping via clean pixel-buffer reconstruction, alpha preservation, and WebP Q85 generation (`480px`, `960px`, `1920px`).
- **Publication, RBAC & Cross-Worker Consistency:**
  - Lifecycle `Draft → Review (in_review) → Approved → Published → Withdrawn`.
  - `content_editor` can upload drafts, edit drafts, and submit for review, but cannot approve, publish, withdraw, or modify published assets (`403`). `customer_support` has zero media privileges (`403`). Unlicensed (`unknown`/`restricted`) or `internal_only` assets are blocked from publication (`422`).
  - PostgreSQL watermark query in `services/api/app/modules/admin/runtime_catalog.py` propagates publications, versioned replacements (`?v=2`), and withdrawals immediately across independent uvicorn workers.
  - Customer delivery (`/api/customer/concierge?action=media&id=<uuid>&variant=<kind>&v=<ver>`) enforces PostgreSQL publication state on every request, serves only optimized WebP variants (or legacy pre-V2.1-02 local rows), sets `Cache-Control: private, no-store, must-revalidate` and `X-Content-Type-Options: nosniff`, and uses `unoptimized` in `GovernedMediaFrame` so Next.js image caching never serves stale or withdrawn assets.

---

## 3. Controlled Live Cloudflare R2 Integration & Cleanup Results

### 3.1 Campaign Execution (`adora-v2-1-02-r2-20261206-run2`)

*(Note: An initial pre-fix attempt `adora-v2-1-02-r2-20261206` diagnosed the `botocore` `Expect: 100-continue` proxy stall, created `0` objects in R2 verified via `404 HeadObject`, and was permanently closed without resetting its audit history before executing `adora-v2-1-02-r2-20261206-run2`.)*

- **Namespace:** `verification/adora-v2-1-02-r2-20261206-run2/` inside private bucket `adora-system`
- **Actual Consumption vs. Authorized Ceilings:**
  - Source images used: **`2 / 3`** (Source #1 multi-upload batch with 1 valid EXIF/GPS JPEG + 1 rejected SVG proving partial failure; Source #2 replacement JPEG `v2`)
  - Objects created: **`8 / 20`** (`v1` original + 3 WebP variants, `v2` original + 3 WebP variants)
  - Cumulative bytes uploaded: **`357,024` bytes (`0.34 MiB`) / `25 MiB`**
  - Total S3 API attempts (including preflight, puts, gets, restart check, deletes, and post-delete 404 heads): **`42 / 100`**

### 3.2 Measured Image Optimization & SHA-256 Byte Integrity

| Asset Version | Original Input | `thumbnail` (≤480px WebP) | `card` (≤960px WebP) | `hero` (≤1920px WebP) | R2 Downloaded SHA-256 Verified |
|---|---|---|---|---|---|
| `ha-noi` v1 (EXIF+GPS stripped) | `1600×1000` JPEG · `110,862` B | `480×300` · `6,720` B (`-93.9%`) | `960×600` · `16,940` B (`-84.7%`) | `1600×1000` · `34,136` B (`-69.2%`) | Admin preview `card` matched (`2ae59542...`) |
| `ha-noi` v2 (Replacement) | `1920×1080` JPEG · `128,774` B | `480×270` · `5,894` B (`-95.4%`) | `960×540` · `14,996` B (`-88.4%`) | `1920×1080` · `38,702` B (`-69.9%`) | All 3 variants byte-verified (`1e9ce644...`, `18168149...`, `2c91fedb...`) |

### 3.3 End-to-End Live Verification Gates

- Draft unauthorized customer retrieval: **`404 Not Found`**
- Authorized Admin preview of Draft from R2: **`200 OK`**, `image/webp`, `X-Adora-Media-Provider: r2`, SHA-256 matched
- Published customer retrieval on `/destinations/ha-noi` (Destination Hero + Gallery, Activity thumbnail, Illustrative Flight Transport thumbnail): **`200 OK`**, `image/webp`, `X-Adora-Media-Provider: r2`, `Cache-Control: private, no-store, must-revalidate`
- Versioned replacement (`v1 → v2`) & full dedicated runtime restart (`stop` → `start`): **`200 OK`**, `X-Adora-Media-Version: 2`, SHA-256 verified post-restart
- Withdrawal: immediate **`404 Not Found`** on customer endpoint + graceful `EditorialDestinationArt` fallback on `/destinations/ha-noi` (`0` broken images)
- Exact Manifest Cleanup (`verification/r2-cleanup-verification.json`): **`8 / 8`** created keys deleted and **`8 / 8`** verified absent (`404 HeadObject`); ledger permanently closed at `2026-12-06T10:29:32.141044+00:00`
- Safe Rollback to Offline Local Defaults (`logs/rollback-local-check.log`): verified `media_storage_provider=local`, `r2_enabled=false`, `r2_live_test_enabled=false`, `email_delivery_mode=local_sink`, `gemini_disabled_verified=true`, `ok=true`

---

## 4. Browser Acceptance & Web Vitals Measurements

| Route & Context | Viewport | CLS | LCP (ms) | Image Transfer | Requested Variants | Broken / Failed | Horizontal Overflow |
|---|---|---|---|---|---|---|---|
| `/destinations/ha-noi` (R2 v1) | `1440×900` | `0.0009` | `836` | `51,676 B` | `hero`, `card` | `0 / 0` | `0 px` |
| `/destinations` (Mobile R2 card) | `390×844` | `0.0000` | `72` | `15,296 B` | `card` | `0 / 0` | `0 px` |
| `/destinations/ha-noi` (Mobile R2 v2) | `390×844` | `0.0000` | `604` | `54,298 B` | `hero`, `card` | `0 / 0` | `0 px` |
| `/destinations/ha-noi` (Post-Withdrawal Fallback) | `1440×900` | `0.0063` | `396` | `0 B` | fallback art | `0 / 0` | `0 px` |

- Browser console errors: **`0`** | Page runtime errors: **`0`**
- **Real 30 FPS H.264 Screen Recordings (FFmpeg decode-verified):**
  - `recordings/01-admin-r2-upload-preview-publish.mp4` (`1440×900`, `30 fps`, `218` frames, `10.95 s`, `3,055,379 B`, SHA-256 `8814ed0c605e73d0f3476e0ee2b2deaa68936516ee00393f8448797a43c9efd6`)
  - `recordings/02-customer-r2-media-replace-withdraw.mp4` (`1440×900`, `30 fps`, `285` frames, `25.64 s`, `5,813,919 B`, SHA-256 `26e389c85a35ccad0fda5275bcc7ed641d30668def1d7e32ebe914a6ff36ef12`)
  - `recordings/03-mobile-r2-media-experience.mp4` (`390×844`, `30 fps`, `95` frames, `4.65 s`, `881,317 B`, SHA-256 `5eb3feefc2971fd5f42df15d2267d8d709671b9fd4acd8d6e6360cd19a330148`)
- **Visually Reviewed Screenshots (`6`):** `01-admin-media-r2-library-upload.png`, `02-admin-media-preview-inspector.png`, `03-customer-destination-detail-r2-hero.png`, `04-customer-activity-transport-r2.png`, `05-admin-replace-withdraw-and-fallback.png`, `06-mobile-media-experience.png`.

---

## 5. Full Regression Results

| Suite / Gate | Raw Log | Result | Exit Code |
|---|---|---|---|
| Ruff lint (`services/api` + `scripts/v2_local_runtime.py`) | `logs/ruff.log` | All checks passed | `0` |
| Strict mypy (`app`, 128 source files) | `logs/mypy.log` | Success: 0 issues | `0` |
| Alembic upgrade + check + `audit_schema.py` | `logs/alembic-check.log` | `53` tables, `622` columns, `0010_cloud_media_assets` | `0` |
| Focused Cloud Media & Security Tests (Checks A–N) | `logs/pytest-v2-1-02-media.log` | `4 passed, 0 failed` | `0` |
| Complete Backend Regression Suite | `logs/pytest-full.log` | **`569 passed, 0 failed, 15 skipped`** *(15 gated A2 `test_cloud_bootstrap.py` tests)* | `0` |
| OpenAPI export & `@adora/api-client` generate | `logs/api-generate.log` | Generated `schema.d.ts` | `0` |
| `@adora/api-client` build | `logs/api-client-build.log` | Built cleanly | `0` |
| `@adora/web` TypeScript check | `logs/web-typecheck.log` | `0` errors | `0` |
| `@adora/web` ESLint | `logs/web-lint.log` | `0` errors | `0` |
| `@adora/web` Unit Tests | `logs/web-test.log` | **`84 passed, 0 failed`** | `0` |
| `@adora/web` Production Build | `logs/web-build.log` | **`65/65` routes compiled** | `0` |

---

## 6. Remaining Limitations & Operational Notes

- Nationwide photo coverage across all 170 discovery references is intentionally **not claimed**; destinations without published photography continue displaying honest `EditorialDestinationArt` plates rather than mislabeling photos from other provinces.
- Historical local assets remain intact in `storage_provider='local'` and are not automatically migrated to R2 without a separately approved migration manifest.
- Customer media delivery currently uses backend/BFF governed proxy endpoints with `no-store` to preserve strict instant withdrawal guarantees; future CDN/edge caching should only be added with signed-cookie or short-TTL edge purge integration.

---

## 7. Owner Operation & Runtime Handoff

Full operational commands (offline local media, R2-enabled mode, controlled verification, rollback, key rotation, and backup coordination) are documented in `docs/releases/ADORA_V2_LOCAL_RUNBOOK.md` (Section 9).

- **Customer Platform URL (isolated runtime):** `http://127.0.0.1:3157` (Discovery `/destinations`, Detail `/destinations/ha-noi`, Journey `/journey`)
- **Operations Studio Media Library URL:** `http://127.0.0.1:3157/admin/media` (login at `http://127.0.0.1:3157/admin/login`)
- **Evidence & Review Package:** `docs/reports/evidence/V2.1-02/` (`manifest.json`, `final-git-state.json`, `ADORA_V2_1_02_REVIEW_PACKAGE.zip`)
