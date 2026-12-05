# ADORA V2.1-01C — Controlled Live Email Acceptance Report

**Milestone:** ADORA V2.1-01C — Controlled Live Email Acceptance  
**Branch:** `feature/adora-v2.1-commercial-integrations`  
**Starting Baseline HEAD:** `20ccaed7d93408eb465f8c70d6f2276908374b9f`  
**Frozen `main` (untouched):** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9`  
**Immutable Release Tag (untouched):** `v2.0.0-internal.1` (`f4fea87ffca5741065a96dc85773375871c9db56`)  
**Protected Archive (`docs/reports/assets/unrestricted-creative.zip`):** Untouched & unstaged — SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`  
**Verdict:** **`ADORA V2.1-01 — TECHNICALLY READY / OWNER LIVE ACCEPTANCE PENDING`**

> **Truthful Acceptance Boundary:** All five pre-live technical safety gates (Section 3 A–E), complete offline regression (`565` backend + `82` web tests), **4 of 8** genuine Brevo live transactional sends (`HTTP 201` + real `@smtp-relay.mailin.fr` `messageId`s, including `payment_fulfillment` with both immutable PDF attachments), Operations Studio `/admin/email` reconciliation, and safe rollback to `local_sink` passed completely. Product Owner-owned private inbox actions (confirming inbox receipt of the 4 accepted emails, entering the 6-digit OTP on `/verify-email` to trigger Welcome Email `#5/8`, clicking the trusted Password Reset link to trigger Password Changed `#6/8`, and verifying the SHA-256 of both downloaded PDF attachments) are intentionally left for the Product Owner and NEVER fabricated.

---

## 1. Authoritative Campaign Authorization & Quota Accounting

- **Campaign ID:** `adora-v2-1-01c-20261206`
- **Authorized Maximum:** `8` total outbound Brevo sending requests (every attempt counted, including failures/uncertain outcomes)
- **Activation Timestamp (UTC):** `2026-12-05T21:04:36.853425+00:00` (`2026-12-06T04:04:36+07:00`)
- **Expiration Timestamp (UTC):** `2026-12-06T21:04:26.112297+00:00` (24-hour hard ceiling)
- **Authorized Recipient:** Existing `BREVO_TEST_RECIPIENT` only (`c***6@gmail.com` masked; SHA-256 hash pinned in both PostgreSQL and external campaign ledger)
- **Authorized Sender:** Existing verified sender (`m***6@gmail.com` masked)
- **Authoritative External Ledger:** `F:\Coding\Adora System Mega Project\adora-local-secrets\adora-v2-1-01c-20261206-ledger.json` (OS-locked across runtimes so no second database/runtime can obtain another 8-request allowance)
- **Dedicated Live Verification Runtime:** `F:\Coding\Adora System Mega Project\v2-1-01c-live-20261206` (ports `PG=15472`, `REDIS=16392`, `API=8142`, `WEB=3147`)
- **Actual Outbound Brevo Requests Consumed:** **`4 / 8`** (`4` remaining: `#5` Welcome Email, `#6` Password Changed, `#7`–`#8` reserve)
- **External Gemini Calls:** **`0`** (`ADORA_GEMINI_ENABLED=false`)

---

## 2. Pre-Live Technical Findings & Corrections (Section 3 A–E)

### A. Quota Contract (`5` → `8` Requests, Campaign Identity, Expiry & Cross-Runtime Lock)
- **Additive Migration `0009_email_live_campaign_quota`** (`infrastructure/db/sql/0009_email_live_campaign_quota.sql`, `services/api/alembic/versions/0009_email_live_campaign_quota.py`):
  - Strictly additive on top of `0008_transactional_email` (historical migrations `0001`–`0008` untouched).
  - Added `campaign_id`, `authorized_recipient_hash`, `authorized_at`, `expires_at`, and `closed_at` to `adora.email_live_quota_ledger`.
  - Added DB-level CHECK constraints `ck_email_live_quota_ceiling (max_requests <= 8 AND live_requests_used <= max_requests)` and `ck_email_live_quota_expiry`.
  - Schema audit verified: **`51` tables, `574` columns, `9` critical composite foreign keys, `16` critical indexes, revision `0009_email_live_campaign_quota`**, `alembic check` clean (`No new upgrade operations detected`).
- **Cross-Runtime Authoritative Campaign Ledger (`services/api/app/modules/email/campaign_ledger.py`)**:
  - OS-file-locked (`msvcrt` / `fcntl`) external ledger outside Git preventing any second database or runtime from obtaining an independent 8-request budget.
  - Enforces campaign ID match, SHA-256 recipient hash match, expiration check, closed-campaign immutability (never resets usage), and hard ceiling `<= 8`.
  - Also fixed a scope-key mismatch discovered during live verification in `scripts/v2_local_runtime.py` (`'brevo_controlled_live_test'` → `'brevo_live_test_default'`), aligning CLI status/check/close output identically with PostgreSQL and `/admin/email`.

### B. Brevo API v3 Contract & Single-Message vs Batch Idempotency
- Audited against official Brevo documentation (`send-transac-email` & `heterogenous-versions-batch-emails`):
  - `api-key` header authenticates against pinned `https://api.brevo.com/v3/smtp/email` (`follow_redirects=False`).
  - Brevo documents `headers.idempotencyKey` (UUID format, **30-minute TTL**, returning `duplicate_parameter` on reuse within 30 minutes) specifically for **batch transactional email requests (`messageVersions`)**. Brevo does **NOT** guarantee universal or indefinite server-side deduplication for single-message `POST /v3/smtp/email` sends.
  - ADORA passes a deterministic UUIDv5 `headers.idempotencyKey` + `X-Adora-Correlation-Id` for traceability, **never uses batch sending** during live verification, attaches PDFs via base64 `attachment[{name, content}]`, disables open tracking (`removeTrackingPixel: true`) on sensitive categories (`account_verification_otp`, `password_reset`, `password_changed`), and treats `HTTP 201` + valid `messageId` strictly as `provider_accepted` (never `delivered`).

### C. Retry Ambiguity & Crash Recovery Hardening
- Updated `services/api/app/modules/email/providers.py` to distinguish definitively:
  - **Definitive pre-transmission failure** (`httpx.ConnectError`, `httpx.ConnectTimeout`, `httpx.ProxyError`) → `retryable_failure` (`network_connect_error`).
  - **Explicit pre-queue rejection** (`429 rate_limited`) → `retryable_failure`; (`400`, `401`, `402/403`, `3xx`) → `permanent_failure`.
  - **Ambiguous post-connect transmission or upstream acceptance** (`httpx.ReadTimeout`, `httpx.WriteTimeout`, `httpx.PoolTimeout`, `httpx.ReadError`, `httpx.WriteError`, `httpx.RemoteProtocolError`, and **HTTP `5xx` `500`/`502`/`503`/`504`** on single-message sends) → **`uncertain_delivery`** (`request_timeout_ambiguous`, `request_transport_ambiguous`, `provider_5xx_ambiguous`) rather than blind auto-retry!
  - Expired worker leases in `brevo` mode transition to `uncertain_delivery` (`worker_lease_expired_uncertain`) requiring explicit operator reconciliation.

### D. Terminal Payload Scrubbing
- Confirmed and tested (`test_terminal_payload_scrubbing_prevents_expired_otp_reset_and_accepted_retries`):
  - All `provider_accepted`, `expired`, and `cancelled` rows have `encrypted_payload = NULL`.
  - Manual retry via `/api/v1/admin/email/messages/{id}/retry` strictly returns `409 Conflict` for superseded/expired OTPs, expired/revoked password-reset links, scrubbed payloads (`encrypted_payload IS NULL`), and already accepted/delivered fulfillment emails.

### E. Immediate Server-Side Session Revocation
- Audited and proved via dedicated integration test (`test_immediate_access_and_refresh_revocation_on_password_reset_and_change`):
  - `create_access_token` encodes sub-second float `iat` precision; `get_current_principal` and `get_current_admin` reject any token with `claims.issued_at < user.tokens_valid_after` immediately with `401 Unauthorized` (NOT waiting for the 15-minute JWT expiry!).
  - Both `reset_password` and `change_password` update `user.tokens_valid_after = now` and revoke all prior `RefreshSession` rows immediately, while `change_password` returns one valid fresh access/refresh pair for the active session and triggers refresh-token reuse-detection if any prior revoked refresh token is replayed.

---

## 3. Controlled Live Brevo Execution Results (`4 / 8` Used)

Every live send below was executed asynchronously by ADORA's background PostgreSQL outbox worker (`python -m app.modules.email.worker`) against `https://api.brevo.com/v3/smtp/email` using the exact `BREVO_TEST_RECIPIENT`:

| Seq | Category | Logical Key | HTTP | Brevo `provider_message_id` | Status (DB & `/admin/email`) | Payload Scrubbed | Attachments | Inbox Receipt |
|---|---|---|---|---|---|---|---|---|
| 1 | `account_verification_otp` | `identity:verify_otp:...` | `201` | `<202612052104.93664965374@smtp-relay.mailin.fr>` | `provider_accepted` | Yes (`NULL`) | `0` | Pending Owner |
| 2 | `order_confirmation` | `commerce:order_created:74a075e7-9d31-4d71-862e-addf31a05040` | `201` | `<202612052104.44841288289@smtp-relay.mailin.fr>` | `provider_accepted` | Yes (`NULL`) | `0` | Pending Owner |
| 3 | `payment_fulfillment` | `commerce:fulfillment:74a075e7-9d31-4d71-862e-addf31a05040` | `201` | `<202612052104.11009234645@smtp-relay.mailin.fr>` | `provider_accepted` | Yes (`NULL`) | `2` (`travel_dossier`, `demo_receipt`) | Pending Owner |
| 4 | `password_reset` | `identity:pw_reset:77a166d8-9ce2-4145-aef6-074f0c327077` | `201` | `<202612052104.54821543060@smtp-relay.mailin.fr>` | `provider_accepted` | Yes (`NULL`) | `0` | Pending Owner |
| 5 | `welcome_verified` | *(Triggered when Owner enters 6-digit OTP on `/verify-email`)* | — | — | Not yet triggered | — | — | Pending Owner |
| 6 | `password_changed` | *(Triggered when Owner completes Reset link)* | — | — | Not yet triggered | — | — | Pending Owner |
| 7–8 | Reserve | *(Unused reserve allowance)* | — | — | Reserved (`4/8` remaining) | — | — | Unused |

- **Commerce Context:** `SKU = ADORA-PLANNING-DEMO`, canonical simulated fee = `100,000 VND`, `order_id = 74a075e7-9d31-4d71-862e-addf31a05040`, `simulation_id = a58d085a-1c95-40c8-ba58-040765923393`, `status = succeeded_demo` / `paid_demo`, immutable `ServiceOrderJourney` snapshot created in detailed Hanoi cluster (`osm:way/340128580`, 2 days).

---

## 4. Independent PDF Attachment Integrity

Canonical issued PDFs downloaded via authenticated Customer BFF for order `74a075e7-9d31-4d71-862e-addf31a05040` (resolved from immutable storage by the outbox worker without regenerating historical PDFs):

| Document | MIME Type | Bytes | PDF Header | Canonical SHA-256 | Owner Downloaded Comparison |
|---|---|---|---|---|---|
| **Personal Travel Dossier** (`ADORA-Travel-Pack-DEMO-74a075e7-9d31-4d71-862e-addf31a05040.pdf`) | `application/pdf` | `142,785` | `%PDF-` | `a9c9783918242e2ac2343765f4750bd62a0f98e34ea97bdd8ff5303a0bb0a221` | Pending Owner inbox download check |
| **ADORA Demo Receipt** (`adora-demo-a58d085a-1c95-40c8-ba58-040765923393.pdf`) | `application/pdf` | `1,249` | `%PDF-` | `a323ef2fde284a8a9c42dd105c4509d803515a7f336f2dd151b9cbb1362602dc` | Pending Owner inbox download check |

**Product Owner Hash Verification Command (PowerShell):**
```powershell
Get-FileHash "<path-to-downloaded-Travel-Dossier.pdf>" -Algorithm SHA256
Get-FileHash "<path-to-downloaded-Demo-Receipt.pdf>" -Algorithm SHA256
```

---

## 5. Operations Studio `/admin/email` Reconciliation & Safe Rollback

- Verified live in `/admin/email` (recorded in `recordings/01-admin-email-live-brevo-reconciliation.mp4`, `1440×900`, `30 fps`, `5.13s`, `149` frames, FFmpeg decode-verified, SHA-256 `7a884b712bef2419e97d37c4eb19d8a25c030e4ea009db121b6b6eba78396594`, and screenshots `01`–`03`):
  - Live quota card displays `4 / 8 · adora-v2-1-01c-20261206`, `provider_accepted: 4`, `delivered: 0` (no fabricated delivery confirmation), `failed: 0`, `uncertain_delivery: 0`.
  - Masked sender (`m***6@gmail.com`) and masked recipient (`c***6@gmail.com`) only; automated DOM check confirmed zero raw `BREVO_TEST_RECIPIENT`, zero raw OTPs, zero API keys, and zero console/page errors.
- **Safe Rollback Verified (`logs/rollback-local-sink-start.log`, `rollback-local-sink-check.log`, `rollback-final-stop.log`):**
  - Stopped live runtime, restarted in default offline mode (without `--enable-controlled-live-test`), verified `email_delivery_mode: "local_sink"`, `brevo_live_test_enabled: false`, `live_requests_used: 4`, `live_max_requests: 8`, `0` additional Brevo requests, `gemini_disabled_verified: true`, then cleanly stopped processes and containers preserving database & document evidence.

---

## 6. Complete Final Regression Matrix

| Gate | Command / Suite | Result | Raw Log |
|---|---|---|---|
| Python Lint | `ruff check services/api scripts/v2_local_runtime.py` | **PASS** (`All checks passed!`) | `logs/ruff.log` |
| Strict Type Check | `mypy app` (`123` source files) | **PASS** (`0` issues) | `logs/mypy.log` |
| Schema & Migrations | `alembic upgrade head`, `alembic check`, `audit_schema.py` | **PASS** (`51` tables, `574` cols, `0009_email_live_campaign_quota`) | `logs/alembic-check.log` |
| Focused Email + Live Safety | `pytest tests/test_v2_1_01_brevo_email.py tests/test_v2_1_01c_live_safety.py -v` | **PASS** (`18 passed, 0 failed`) | `logs/pytest-v2-1-01c-safety.log` |
| Full Backend Regression | `pytest -q` | **PASS** (`565 passed, 0 failed`, `15` gated A2 `test_cloud_bootstrap.py` skipped) | `logs/pytest-full.log` |
| OpenAPI & Client Build | `pnpm api:generate` & `pnpm --filter @adora/api-client build` | **PASS** (`0` errors) | `logs/api-generate.log`, `logs/api-client-build.log` |
| Web TypeScript | `pnpm --filter @adora/web typecheck` | **PASS** (`0` errors) | `logs/web-typecheck.log` |
| Web ESLint & Unit Tests | `pnpm --filter @adora/web lint` & `test` | **PASS** (`82 passed, 0 failed`) | `logs/web-lint.log`, `logs/web-test.log` |
| Web Production Build | `pnpm --filter @adora/web build` | **PASS** (`65/65` routes compiled) | `logs/web-build.log` |
| Live Reconciliation Browser | `scripts/verify_v2_1_01c_controlled_live.mjs` | **PASS** (`1` MP4, `3` PNGs, `0` console/page errors) | `logs/live-browser-reconciliation.log` |

---

## 7. Product Owner Resume, Verification & Permanent Closure Walkthrough

The dedicated live verification runtime is safely stopped (`data_preserved: true`) with **`4 / 8` requests remaining** (`expires_at: 2026-12-06T21:04:26Z`).

1. **Check your `BREVO_TEST_RECIPIENT` inbox** for the 4 already-accepted ADORA emails:
   - Account Verification OTP (6 digits)
   - Order Confirmation (`100.000 VND`, `#74A075E7`)
   - Payment Fulfillment (verify both PDF attachments open cleanly and match the SHA-256 hashes in Section 4)
   - Password Reset (trusted link targeting `http://127.0.0.1:3147/reset-password?token=...`)
2. **(Optional) Resume the bounded campaign to complete OTP → Welcome (`#5/8`) and Reset → Password Changed (`#6/8`):**
   ```powershell
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py start `
     --run "F:\Coding\Adora System Mega Project\v2-1-01c-live-20261206" `
     --brevo-env "F:\Coding\Adora System Mega Project\adora-local-secrets\brevo.env" `
     --enable-controlled-live-test `
     --live-max-messages 8 `
     --live-campaign-id "adora-v2-1-01c-20261206" `
     --live-campaign-ledger "F:\Coding\Adora System Mega Project\adora-local-secrets\adora-v2-1-01c-20261206-ledger.json"
   ```
   - Customer Platform URL: `http://127.0.0.1:3147/verify-email` (enter the 6-digit OTP from your inbox → triggers Welcome Email `#5/8`)
   - Open your Password Reset email link (`http://127.0.0.1:3147/reset-password?token=...`) and set a new password (triggers Password Changed `#6/8`)
   - Operations Studio Admin URL: `http://127.0.0.1:3147/admin/login` → `/admin/email`
3. **Permanently Close the Live Campaign & Restore Safe Offline Mode:**
   ```powershell
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py close-live-campaign `
     --run "F:\Coding\Adora System Mega Project\v2-1-01c-live-20261206" `
     --reason "Product Owner completed V2.1-01C live acceptance"
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py stop `
     --run "F:\Coding\Adora System Mega Project\v2-1-01c-live-20261206" `
     --stop-containers
   ```
