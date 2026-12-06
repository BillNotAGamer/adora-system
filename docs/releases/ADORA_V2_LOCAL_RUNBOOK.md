# ADORA V2 — Reproducible Local Operations Runbook (`v2.0.0-internal.1`)

This runbook provides exact, self-contained instructions to provision, start, verify, operate, back up, restore, and stop ADORA V2 on a local workstation using repository-owned tooling (`scripts/v2_local_runtime.py`). There is **zero dependency** on any AI agent scratch or brain directory.

---

## 1. Prerequisites

| Requirement | Verified Version | Purpose |
|---|---|---|
| Docker Engine / Docker Desktop | `29.0.1` | Isolated local PostgreSQL 17.5 + PostGIS 3.5.2 and Redis 7.4.12 containers |
| Python (`.venv` at `services/api/.venv`) | `3.12.3` | FastAPI modular monolith, Alembic migrations, verification scripts |
| Node.js + pnpm | Node `24.19.0`, pnpm workspace | Next.js `16.4.6` customer + admin web application, OpenAPI TypeScript client |
| External Data Workspace | `../adora-data-workspace` | Pinned immutable geospatial/discovery datasets (`export-manifest.json`, `batch-manifest.json`) |
| Google Chrome / Chromium | Installed locally | Travel Dossier PDF generation (and optional browser checks) |

> **Important:** All runtime state, secrets, PID files, logs, governed media uploads, and Local Email Sink envelopes MUST live in a dedicated directory **outside** the Git repository (e.g., `F:\Coding\Adora System Mega Project\adora-local-runtime`). `scripts/v2_local_runtime.py` rejects any path inside the repository.

---

## 2. Clean Build & First-Time Provisioning

1. **Install dependencies (only if starting from a fresh clone):**
   ```powershell
   pnpm install --frozen-lockfile
   pnpm api:generate
   pnpm --filter @adora/api-client build
   ```

2. **Build the Next.js production bundle (offline & proxy-safe via self-hosted fonts):**
   ```powershell
   $env:NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:8136"
   pnpm --filter @adora/web build
   ```

3. **Provision fresh local PostgreSQL + Redis containers, run Alembic to `0009_email_live_campaign_quota`, and generate isolated local runtime metadata:**
   ```powershell
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py prepare `
     --run "F:\Coding\Adora System Mega Project\adora-local-runtime" `
     --ports 15466 16386 8136 3141 `
     --brevo-env "F:\Coding\Adora System Mega Project\adora-local-secrets\brevo.env" `
     --use-existing-build
   ```
   *(Choose any four free loopback ports `PG REDIS API WEB` outside Windows Hyper-V excluded ranges. `--brevo-env` is optional; secret values are never copied into `v2-runtime.json`, and delivery stays safely pinned to `local_sink` with `BREVO_LIVE_TEST_ENABLED=false`.)*

4. **Start FastAPI, PostgreSQL Email Outbox Worker, and Next.js production servers:**
   ```powershell
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py start `
     --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
   ```

5. **Run automated health, migration, email worker, and safety verification:**
   ```powershell
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py check `
     --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py status `
     --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
   ```
   Verify the JSON output shows `"ok": true`, `"alembic_current": "0009_email_live_campaign_quota (head)"`, `"email_worker_alive": true`, `"email_delivery_mode": "local_sink"`, `"brevo_live_test_enabled": false`, `"gemini_disabled_verified": true`, and `"admin_email_unauth_fail_closed_status": 401`.

---

## 3. Bootstrapping Local Staff Accounts (RBAC)

Staff accounts are never seeded with default credentials. Bootstrap accounts explicitly via CLI (passing passwords via environment variable or stdin, never CLI arguments):

```powershell
$env:ADORA_BOOT_PW = "ReplaceWithStrongLocalPass!2026"
& "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py bootstrap-admin `
  --run "F:\Coding\Adora System Mega Project\adora-local-runtime" `
  --email "superadmin@adora.example.com" `
  --display-name "ADORA Super Admin" `
  --role super_admin `
  --password-env ADORA_BOOT_PW
Remove-Item Env:ADORA_BOOT_PW
```

Available `--role` values:
- `super_admin` — Full platform governance, staff/role management, AI controls, audit logs.
- `operations_manager` — CMS publication/rollback, customer status management (`customers.manage`), orders, documents, AI kill-switch.
- `content_editor` — Editorial drafts, media upload, transport/accommodation proposals (cannot self-approve or publish).
- `customer_support` — Read-only customer/order/journey inspection (`customers.read`) and session-revocation assistance (`sessions.revoke`). **Cannot suspend or reactivate customers** (`customers.manage` excluded by release least-privilege policy).

---

## 4. Accessing the Local Application

- **Customer Storefront:** `http://127.0.0.1:3141`
- **Operations Studio (Admin):** `http://127.0.0.1:3141/admin/login`
- **FastAPI OpenAPI / Health:** `http://127.0.0.1:8136/api/v1/health`
- **Local Email Sink:** `<run-dir>/email-sink/*.json` (inspect 6-digit OTP verification codes, password-reset URLs, and fulfilled PDF attachments locally; external Brevo live delivery stays disabled by default)
- **Email Operations Studio:** `http://127.0.0.1:3141/admin/email` (`super_admin` and `operations_manager` have full view/retry/reconcile permissions; `customer_support` is read-only; `content_editor` is denied)

---

## 4B. Transactional Email Worker & Controlled Brevo Live Testing (V2.1-01)

- **Async PostgreSQL Outbox Worker:** Started automatically by `v2_local_runtime.py start` (`python -m app.modules.email.worker --poll-interval 0.5`). Uses `SELECT ... FOR UPDATE SKIP LOCKED`, AES-256-GCM payload encryption at rest (`EMAIL_OUTBOX_ENCRYPTION_KEY`), and independent `EMAIL_OTP_HMAC_KEY` (never reusing `BREVO_API_KEY`).
- **Safe Default:** `EMAIL_DELIVERY_MODE=local_sink`, `BREVO_LIVE_TEST_ENABLED=false`.
- **Controlled Live Verification (ONLY with explicit owner authorization):**
  1. Ensure the external secrets file (e.g., `F:\Coding\Adora System Mega Project\adora-local-secrets\brevo.env`) has `BREVO_API_KEY`, verified sender `EMAIL_FROM_ADDRESS`, and exact `BREVO_TEST_RECIPIENT`.
  2. Authorize the current workstation outbound IPv4/IPv6 address in Brevo Security → Authorized IPs if IP restriction is enabled.
  3. Restart the runtime explicitly with `--enable-controlled-live-test` and a bounded campaign ID (max `1..8` requests, `<= 24h` expiry, backed by both PostgreSQL `adora.email_live_quota_ledger` and an OS-locked external campaign ledger):
     ```powershell
     & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py stop --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
     & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py start `
       --run "F:\Coding\Adora System Mega Project\adora-local-runtime" `
       --brevo-env "F:\Coding\Adora System Mega Project\adora-local-secrets\brevo.env" `
       --enable-controlled-live-test `
       --live-max-messages 8 `
       --live-campaign-id "adora-live-campaign-id" `
       --live-campaign-hours 24
     ```
  4. **Hard Guardrails Active in Live Test Mode:** Only messages created **after** live activation AND addressed strictly to exact `BREVO_TEST_RECIPIENT` are transmitted, capped durably across runtimes at `<= 8` requests maximum. Messages for any other address are never rerouted and are cancelled cleanly.
  5. **Permanent Campaign Closure & Rollback to Offline Mode:** Run `close-live-campaign` (permanently closing both DB and external campaign ledgers without resetting usage history and cancelling any leftover pending messages), then `stop` and `start` WITHOUT `--enable-controlled-live-test`:
     ```powershell
     & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py close-live-campaign --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
     ```

---

## 5. Safe Stop, Restart & Data Persistence

- **Stop web + API processes (preserves PostgreSQL & Redis data):**
  ```powershell
  & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py stop `
    --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
  ```
- **Stop containers as well (volumes preserved — NEVER delete Docker volumes automatically):**
  ```powershell
  & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py stop `
    --run "F:\Coding\Adora System Mega Project\adora-local-runtime" `
    --stop-containers
  ```
- **Restart cleanly:** Re-run `v2_local_runtime.py start --run ...` and `check --run ...`. All registered accounts, conversations, saved journeys, published CMS revisions, and demo orders persist intact.

---

## 6. Database Backup & Verified Restore Procedure

Before any maintenance or migration work, back up the local PostgreSQL database inside the runtime's container (read container and DB names from `<run-dir>/v2-runtime.json`):

```powershell
$state = Get-Content "F:\Coding\Adora System Mega Project\adora-local-runtime\v2-runtime.json" -Raw | ConvertFrom-Json
$pg = $state.containers.postgres
$db = $state.database
docker exec $pg pg_dump -U adora -Fc $db > "F:\Coding\Adora System Mega Project\adora-local-runtime\backup.dump"
```

To verify restore into an isolated verification database:
```powershell
docker exec $pg psql -U adora -d postgres -c "CREATE DATABASE adora_restore_verify;"
Get-Content -Encoding Byte -Raw "F:\Coding\Adora System Mega Project\adora-local-runtime\backup.dump" |
  docker exec -i $pg pg_restore -U adora -d adora_restore_verify --no-owner --no-privileges
```

Also back up `<run-dir>/admin-media/` and `<run-dir>/documents/` alongside PostgreSQL dumps so governed media files and issued Travel Dossier PDFs remain consistent with DB records.

---

## 7. External AI Safety Boundary

- `v2_local_runtime.py start` explicitly pins `ADORA_GEMINI_ENABLED=false` and `ADORA_CONCIERGE_AI_ENABLED=false`.
- Concierge operates in honest grounded local planning mode (`Chế độ lập kế hoạch tham chiếu`) with **zero external API spend** unless an operator explicitly provisions an external authorization contract, active time window, budget caps, and ledger file outside Git.
- Admin AI Operations (`/admin/ai`) can only enforce stricter ceilings or activate the fallback kill-switch; it can never enable external Gemini spend or raise budget limits.

---

## 9. Cloudflare R2 Cloud Media & Governed Content Operations (V2.1-02)

### Safe Offline Defaults vs. R2-Enabled Mode

- Normal local development defaults to **`MEDIA_STORAGE_PROVIDER=local`**, **`R2_ENABLED=false`**, **`R2_PUBLIC_ACCESS=false`**, **`R2_LIVE_TEST_ENABLED=false`**, **`EMAIL_DELIVERY_MODE=local_sink`**, and **`ADORA_GEMINI_ENABLED=false`**.
- External Cloudflare R2 credentials reside exclusively outside Git (e.g. `F:\Coding\Adora System Mega Project\adora-local-secrets\r2.env`). `scripts/v2_local_runtime.py` injects credentials into child processes at launch time and never writes secrets into `v2-runtime.json`, logs, or Admin API responses.
- The single private bucket `adora-system` uses logical prefixes `private/` (raw unprocessed originals), `published/` (optimized WebP variants `thumbnail` / `card` / `hero`), and `verification/` (isolated live-verification campaigns). Prefixes are never relied on for access control: PostgreSQL (`adora.cms_media_assets`, `adora.cms_media_variants`, `adora.cms_media_revisions`) enforces `status = 'published'` and `allowed_scope = 'customer_presentation'` on every customer request.

### Required Credentials & Least-Privilege Permissions

- Bucket-scoped Cloudflare R2 S3 API credentials only (`R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME=adora-system`, `R2_ENDPOINT_URL`, `R2_REGION=auto`).
- Required permissions: `Object Read & Write` scoped strictly to bucket `adora-system` (`ListObjectsV2 MaxKeys=1`, `PutObject`, `GetObject`, `HeadObject`, `DeleteObject`). Account-wide `ListBuckets`, bucket creation/deletion, public-bucket changes, and Cloudflare REST API tokens are **not required** and must not be granted.
- Note on `boto3 >= 1.36` and HTTPS proxies: ADORA's `CloudflareR2MediaStorage` explicitly configures `request_checksum_calculation="when_required"`, `response_checksum_validation="when_required"`, `signature_version="s3v4"`, `addressing_style="path"`, `retries={"max_attempts": 1}`, normalizes bucket-suffixed dashboard endpoints (`https://<account>.r2.cloudflarestorage.com/adora-system` → `https://<account>.r2.cloudflarestorage.com`), and strips `Expect: 100-continue` for proxy reliability.

### Image Processing Limits & Cost Profile

- Accepted inputs: verified JPEG, PNG, and WebP magic bytes + Pillow decode (SVG, HTML, GIF, BMP, polyglots rejected with `422`).
- Limits: `MEDIA_MAX_UPLOAD_MB=15`, `MEDIA_MAX_BATCH_FILES=10`, `MEDIA_MAX_IMAGE_PIXELS=40000000` (decompression-bomb guard).
- Processing: EXIF orientation applied before stripping all EXIF/GPS/XMP/IPTC metadata; alpha transparency preserved; WebP Q85 variants generated (`thumbnail <= 480px`, `card <= 960px`, `hero <= 1920px`, never upscaled). Original unprocessed uploads are retained privately and never served directly to customers.
- Cost profile: Cloudflare R2 charges zero egress fees; storage (~$0.015/GB-month above free 10 GB) and Class A/B operations remain minimal due to WebP compression (~70–95% size reduction) and bounded single-attempt S3 calls.

### Exact Launcher Commands

1. **Read-only Cloudflare R2 connectivity check (`ListObjectsV2 MaxKeys=1`, zero writes):**
   ```powershell
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py check-r2 `
     --r2-env "F:\Coding\Adora System Mega Project\adora-local-secrets\r2.env"
   ```
2. **Prepare an isolated local runtime (schema `0010_cloud_media_assets`, offline defaults):**
   ```powershell
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py prepare `
     --run "F:\Coding\Adora System Mega Project\v2-1-02-owner-run" `
     --ports 15482 16402 8152 3157 `
     --use-existing-build `
     --r2-env "F:\Coding\Adora System Mega Project\adora-local-secrets\r2.env"
   ```
3. **Start in Local Offline Media + Local Sink mode (default):**
   ```powershell
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py start `
     --run "F:\Coding\Adora System Mega Project\v2-1-02-owner-run"
   ```
4. **Start in R2-Enabled Operations mode (Customer & Admin media backed by `adora-system`):**
   ```powershell
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py start `
     --run "F:\Coding\Adora System Mega Project\v2-1-02-owner-run" `
     --r2-env "F:\Coding\Adora System Mega Project\adora-local-secrets\r2.env" `
     --enable-r2
   ```
5. **Start in Bounded Controlled Live R2 Verification mode (strictly under `verification/<campaign_id>/`):**
   ```powershell
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py start `
     --run "F:\Coding\Adora System Mega Project\v2-1-02-owner-run" `
     --r2-env "F:\Coding\Adora System Mega Project\adora-local-secrets\r2.env" `
     --enable-r2 --enable-r2-live-test `
     --r2-campaign-id "adora-r2-verify-YYYYMMDD" `
     --r2-campaign-ledger "F:\Coding\Adora System Mega Project\adora-local-secrets\adora-r2-verify-YYYYMMDD-ledger.json"
   ```
6. **Health check, status, safe provider rollback to local, and stop:**
   ```powershell
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py check --run "F:\Coding\Adora System Mega Project\v2-1-02-owner-run"
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py status --run "F:\Coding\Adora System Mega Project\v2-1-02-owner-run"
   # Rollback to offline local media provider: stop and start without --enable-r2
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py stop --run "F:\Coding\Adora System Mega Project\v2-1-02-owner-run"
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py start --run "F:\Coding\Adora System Mega Project\v2-1-02-owner-run"
   # Clean shutdown preserving DB volumes
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py stop --run "F:\Coding\Adora System Mega Project\v2-1-02-owner-run" --stop-containers
   ```
7. **Clean up exact verification manifest objects & close campaign ledger:**
   ```powershell
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py close-r2-campaign `
     --r2-campaign-ledger "F:\Coding\Adora System Mega Project\adora-local-secrets\adora-r2-verify-YYYYMMDD-ledger.json" `
     --r2-env "F:\Coding\Adora System Mega Project\adora-local-secrets\r2.env" `
     --cleanup-manifest
   ```

### Publication, Withdrawal, Caching, Key Rotation & Backup Coordination

- **Publication & Withdrawal:** Lifecycle follows `Draft → Review (in_review) → Approved → Published → Withdrawn`. Customer delivery routes (`/api/customer/concierge?action=media&id=<uuid>&variant=<kind>&v=<ver>`) set `Cache-Control: private, no-store, must-revalidate` (API `no-store`) and Next.js `unoptimized` pass-through so replacements (`?v=2`) and withdrawals (`404`) take effect immediately across all workers without stale Next.js image cache. Short-lived presigned URLs (when used) are capped at `300s` (hard ceiling `900s`).
- **Key Rotation:** Create a new bucket-scoped R2 API token in Cloudflare dashboard, update only the external `r2.env` file (`R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`), verify via `check-r2`, restart ADORA runtime, and revoke the previous token in Cloudflare. No database keys or object keys change.
- **Backup Coordination:** Back up PostgreSQL (`adora.cms_media_assets`, `cms_media_variants`, `cms_media_revisions`) alongside R2 object versions; because object keys are immutable (`v1/`, `v2/`), restoring PostgreSQL to an earlier point in time resolves cleanly against retained immutable R2 objects.
- **Historical Asset Migration Prerequisites:** Existing local filesystem assets (`storage_provider='local'`) remain 100% readable via `LocalFilesystemMediaStorage` without modification. Any future migration of legacy owner assets to R2 requires a separately approved migration manifest recording source SHA-256, destination R2 keys, per-asset verification, and zero destructive deletion until verified.

---

## V2.1-04 Gemini Operational Mode (Owner-Managed Paid Billing)

Gemini Operational Mode is **disabled by default**. Live paid calls never execute unless the Product Owner supplies a paid Gemini API key in an external env file outside Git and explicitly launches with `--enable-operational-gemini`.

1. **Create external owner-managed secrets file (outside Git):**
   `F:\Coding\Adora System Mega Project\adora-local-secrets\gemini-operational.env`
   ```env
   GEMINI_API_KEY=<owner-paid-gemini-api-key>
   ADORA_GEMINI_PROFILE_MODE=operational
   ADORA_GEMINI_OPERATIONAL_ENABLED=true
   ADORA_GEMINI_FAST_MODEL=gemini-3.5-flash-lite
   ADORA_GEMINI_PLANNER_MODEL=gemini-3.5-flash-lite
   ADORA_GEMINI_DAILY_BUDGET_USD=0.50
   ADORA_GEMINI_MONTHLY_BUDGET_USD=5.00
   ADORA_GEMINI_MAX_REQUESTS_PER_DAY=100
   ADORA_GEMINI_MAX_TOKENS_PER_REQUEST=4096
   ADORA_GEMINI_CUSTOMER_RPM_LIMIT=6
   ADORA_GEMINI_APP_RPM_LIMIT=20
   ```
2. **Start runtime with Operational Gemini enabled:**
   ```powershell
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py start `
     --run "F:\Coding\Adora System Mega Project\adora-v2-1-03-runtime" `
     --media-storage-provider local `
     --enable-operational-gemini `
     --gemini-operational-env "F:\Coding\Adora System Mega Project\adora-local-secrets\gemini-operational.env"
   ```
3. **Verify operational readiness & kill-switch:**
   - Open `/admin/ai` and confirm `profile_mode = operational`, `runtime_model = gemini-3.5-flash-lite` (`$0.30` input / `$2.50` output+thinking per 1M tokens), and daily/monthly spend caps match the owner-approved values.
   - To halt paid calls immediately without restarting, toggle the Admin AI kill-switch on `/admin/ai` (`admin_runtime_kill_switch_active`).
4. **Revert to offline deterministic mode / clean shutdown:**
   ```powershell
   services\api\.venv\Scripts\python.exe scripts/v2_local_runtime.py stop `
     --run "F:\Coding\Adora System Mega Project\adora-v2-1-03-runtime" `
     --stop-containers
   ```


