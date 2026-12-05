# ADORA V2.1-01 — Brevo Transactional Email Integration Report

**Milestone:** ADORA V2.1-01 — Brevo Transactional Email Integration  
**Branch:** `feature/adora-v2.1-commercial-integrations`  
**Base Commit (`main` — preserved untouched):** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9`  
**Immutable V2.0 Tag (preserved untouched):** `v2.0.0-internal.1` (`f4fea87ffca5741065a96dc85773375871c9db56` → `f925fb87c5e5c34e10009ea026c52d95606f4a4c`)  
**Verdict:** **`ADORA V2.1-01 — IMPLEMENTED / LIVE DELIVERY VERIFICATION PENDING`**

> **Live Delivery Boundary Disclosure:** All implementation, database migrations, security hardening, offline regression tests (`559` backend + `82` web), real-time browser recordings (`3` × 30 FPS H.264 MP4), and controlled live-send guardrails are complete and verified. Live transmission to Brevo remained **strictly disabled** (`EMAIL_DELIVERY_MODE=local_sink`, `BREVO_LIVE_TEST_ENABLED=false`, `live_requests_used=0/5`, `0` external Brevo/Gemini API calls) because live email sending requires explicit Product Owner activation. Exact owner activation and rollback instructions are documented in Section 9.

---

## 1. Authoritative Baseline & Governance Verification

| Governance Check | Result |
|---|---|
| `main` branch modified | **No** — remains at `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9` |
| `v2.0.0-internal.1` tag moved | **No** — unchanged |
| Protected archive `docs/reports/assets/unrestricted-creative.zip` | **Verified untouched & unstaged** — SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b` |
| Existing migrations `0001`–`0007` modified | **No** — strictly additive revision `0008_transactional_email` |
| External Gemini API calls | **0** (`ADORA_GEMINI_ENABLED=false`, verified via `/api/v1/concierge/status`) |
| Live Brevo API sends | **0** (`EMAIL_DELIVERY_MODE=local_sink`, `BREVO_LIVE_TEST_ENABLED=false`, `live_requests_used=0/5`) |
| Secrets printed, logged, committed, or screenshot | **None** — external `brevo.env` validated by key presence only and loaded at child process launch time |

---

## 2. Transactional Outbox & Additive Schema (`0008_transactional_email`)

Created additive SQL baseline (`infrastructure/db/sql/0008_transactional_email_outbox_and_otp.sql`), Alembic revision (`services/api/alembic/versions/0008_transactional_email_outbox_and_otp.py`), and ORM mappings (`services/api/app/domain/models/email_ops.py`) adding four tables under `adora.*`:

1. **`adora.email_otp_challenges`**: Stores keyed HMAC-SHA256 digests (`code_digest`) of 6-digit numeric OTPs (never plaintext), expiry timestamps (`expires_at > created_at`), attempt counters (`attempt_count`, `max_attempts=5`), single-use `consumed_at`, and `superseded_at`.
2. **`adora.email_outbox_messages`**: Durable transactional outbox with unique `logical_key` deduplication, AES-256-GCM encrypted payload (`encrypted_payload`, authenticated with `aad=logical_key`, scrubbed to `NULL` on terminal states), masked recipient (`recipient_email_masked`), `recipient_email_hash`, `attachment_refs` (stable references — never raw PDF blobs in DB), worker leasing (`lease_owner`, `lease_expires_at`), retry scheduling (`next_attempt_at`), and redacted error state.
3. **`adora.email_outbox_events`**: Append-only event timeline for every state transition (`enqueued`, `claimed`, `provider_accepted`, `send_retry_scheduled`, `send_permanent_failure`, `uncertain_delivery`, `live_guard_blocked`, `manual_retry_requested`, `manual_reconcile:*`).
4. **`adora.email_live_quota_ledger`**: Durable PostgreSQL row-locked ledger (`scope_key='brevo_controlled_live_test'`) enforcing the bounded live-test allowance (`max_requests <= 5`) and `live_enabled_since` activation watermark across concurrent workers and process restarts.

Schema verification results:
- `alembic upgrade head`: `0001_adora` → `0008_transactional_email` cleanly.
- `alembic check`: `No new upgrade operations detected.`
- `scripts/audit_schema.py`: `PASS: 51 tables, 569 columns, 9 critical composite foreign keys, 16 critical indexes, revision 0008_transactional_email`.

---

## 3. Brevo REST API v3 Provider Adapter & Delivery Semantics

Implemented in `services/api/app/modules/email/providers.py` (`BrevoEmailProvider` and `LocalSinkEmailProvider`):

- **Endpoint Pinning & Transport Safety**: Enforces official HTTPS host `https://api.brevo.com/v3/smtp/email` (`follow_redirects=False`; `3xx` redirects are blocked as `unsafe_redirect_blocked`), rejects placeholder API keys before network egress (`missing_or_invalid_api_key`), and sends `api-key` header + deterministic `idempotencyKey` UUIDv5 header.
- **Privacy Controls**: Sets `removeTrackingPixel: true` on sensitive categories (`account_verification_otp`, `password_reset`, `password_changed`). Never logs API keys, Bearer tokens, JWTs, query tokens, or raw recipient emails (`redact_provider_error`).
- **Honest Delivery Status Distinction**:
  - `HTTP 201` with `messageId` transitions the outbox row to **`provider_accepted`** (NOT `delivered`).
  - **`delivered`** is reserved strictly for independently evidenced delivery confirmations (e.g., future authenticated Brevo webhooks).
  - Read/write timeouts after transmission transition to **`uncertain_delivery`** (`request_timeout_ambiguous`) rather than blindly double-sending.
  - Worker crash stale-lease recovery in `brevo` mode transitions to **`uncertain_delivery`** (`worker_lease_expired_uncertain`), requiring operator reconciliation before any manual retry.
  - Error classification separates `400 invalid_payload`, `401 unauthorized_ip` vs `401 invalid_credentials`, `402/403 account_restricted`, `429 rate_limited` (retryable with exponential backoff), `5xx provider_temporary_error` (retryable), and `network_error` (retryable).

---

## 4. Secure 6-Digit OTP, Password Recovery & UX

- **Cryptographic & Abuse Controls** (`services/api/app/modules/identity/service.py`, `router.py`, `email/crypto.py`):
  - CSPRNG 6-digit numeric OTP (`secrets.randbelow(1_000_000)`), 10-minute expiry (`600s`), 60-second resend cooldown, max 5 wrong attempts per challenge (persisted across errors, locks challenge with `429`), single-use atomic consumption via `SELECT ... FOR UPDATE`, and immediate superseding of prior OTPs and unsent outbox rows on resend or email update.
  - Keyed HMAC-SHA256 binds `(user_id, purpose, normalized_email, code)` with independent `EMAIL_OTP_HMAC_KEY` (validation rejects reusing `BREVO_API_KEY`).
  - Enforces **both** IP-level and account-level fail-closed Redis rate limits on `/api/v1/auth/verify-email-otp` and `/api/v1/auth/resend-verification-otp`.
  - Cross-account protection prevents an authenticated user from verifying another account's OTP.
  - Mistyped email recovery (`POST /api/v1/auth/update-pending-email`) allows authenticated unverified customers to update their email with current-password confirmation, superseding all prior OTPs.
  - Password reset links are generated strictly from trusted `ADORA_PUBLIC_WEB_ORIGIN` (ignoring spoofed `Host` headers), remain scanner-safe (`GET` returns `405`, browser strips `?token=` on load without consuming until `POST`), revoke all active refresh sessions upon reset, and enqueue a `password_changed` security alert (for both reset and password change).
  - Backward compatibility preserved: already-verified accounts remain verified, and legacy `/verify-email?token=...` links continue working.
- **Defense-in-Depth Defect Found & Remediated During Browser Verification**:
  - Our automated browser privacy assertion caught that the initial OTP template placed the live 6-digit OTP inside the email `Subject` header (which persists in `email_outbox_messages.subject` and is shown in `/admin/email`).
  - Remediated in two layers: removed OTP from the Subject line in `templates.py` (`"ADORA — Mã xác minh địa chỉ email của bạn"`), added defense-in-depth subject masking in `admin_router.py`, and added a permanent unit test assertion (`assert "654321" not in injected.subject`).
- **Accessible 6-Digit OTP UI** (`apps/web/src/app/verify-email/page.tsx` & `register/page.tsx`):
  - Segmented 6-digit `inputMode="numeric"` inputs with `autoComplete="one-time-code"`, keyboard arrow/backspace navigation, 6-digit paste support, 60-second countdown resend button, mistyped-email recovery toggle, and verified zero horizontal overflow at `390×844` mobile.

---

## 5. Branded ADORA Templates (`adora-email-v1.0.0`)

Implemented all 7 versioned Vietnamese HTML + plain-text templates in `services/api/app/modules/email/templates.py` using ADORA tokens (`#17271E` forest green, `#FAF8F1` warm ivory, `#D7B679` restrained gold, inline CSS table layout, zero JavaScript, strict `html.escape` on all dynamic fields):

1. `account_verification_otp` — 6-digit OTP verification
2. `welcome_verified` — Member welcome after verified email
3. `password_reset` — Scanner-safe password recovery link
4. `password_changed` — Security alert upon password reset/change
5. `order_confirmation` — Simulated service order confirmation (`100.000 VND`)
6. `payment_fulfillment` — Simulated payment confirmation & immutable PDF delivery (`Travel Dossier` + demo receipt)
7. `order_cancellation` — Simulated order cancellation notice

---

## 6. Fresh Database Commerce Bootstrap & Document Fulfillment

### Root-Cause Resolution of Main Integration `"simulated_commerce_skus": 0`
Investigation confirmed that fresh database commerce bootstrap was **never missing**. `GET /api/v1/service-commerce/catalog` (`services/api/app/modules/service_commerce/service.py`) returns a single `CatalogView` JSON object (`{"sku": "ADORA-PLANNING-DEMO", "amount_vnd": 100000, "currency": "VND", "demo_only": true, ...}`), not a wrapper `{ "services": [...] }`. The previous smoke script checked `cat_j.get("services")`, reporting `0` despite the canonical SKU being active and healthy.

### End-to-End Fulfillment & Immutability Proof
- Verified in both automated integration tests (`test_commerce_bootstrap_checkout_immutable_pdf_attachments_and_dedup`) and real browser checkout (`02-simulated-checkout-and-document-fulfillment.mp4`):
  - `GET /api/v1/service-commerce/catalog` → `ADORA-PLANNING-DEMO`, `100,000 VND`, `demo_only: true`.
  - Checkout creates `order_confirmation` outbox message (`commerce:order_created:{order_id}`).
  - Completing simulated payment (`succeeded_demo`) atomically enqueues **one** logical `payment_fulfillment` message (`commerce:fulfillment:{order_id}`) referencing immutable `[travel_dossier, demo_receipt]` (with forward-compatible `demo_voucher` reference support reserved for V2.1-03).
  - Worker resolves and attaches BOTH immutable PDFs (`ADORA-Travel-Pack-DEMO-*.pdf`, `142,782` bytes, and `adora-demo-receipt-*.pdf`, `1,249` bytes) without regenerating or overwriting historical PDFs; SHA-256 matches `GET /api/v1/service-commerce/orders/{id}/travel-pack` identically.
  - Payment completion replays enqueue **zero** duplicate logical emails; delivery or PDF renderer faults never roll back the committed `paid_demo` order.

---

## 7. Operations Studio `/admin/email` & RBAC

Implemented backend endpoints (`/api/v1/admin/email/*`), BFF allowlist (`apps/web/src/app/api/admin/route.ts`), and Operations Studio page (`apps/web/src/app/admin/email/page.tsx`):

| Staff Role / Caller | `email.read` (Overview, History, Detail, Previews) | `email.retry` / `email.manage` (Audited Retry & Reconcile) |
|---|---|---|
| `super_admin` | Allowed (`200`) | Allowed (`200`, audit logged) |
| `operations_manager` | Allowed (`200`) | Allowed (`200`, audit logged) |
| `customer_support` | Allowed (`200`, read-only UI hides mutation buttons) | Denied (`403`) |
| `content_editor` | Denied (`403`) | Denied (`403`) |
| Customer token / Unauthenticated | Denied (`403` / `401`) | Denied (`403` / `401`) |

Privacy & safety invariants verified in tests and live browser DOM:
- Recipients are always masked (`t***o@gmail.com`); raw emails, OTPs, reset tokens, API keys, and encrypted payloads are never exposed.
- Template previews render synthetic data only inside a sandboxed iframe (`sandbox=""`) with HTML/Text toggle.
- No arbitrary-recipient sending or bulk email endpoints exist.

---

## 8. Technical Regression & Browser Verification Evidence

All raw logs, recordings, and screenshots are packaged under `docs/reports/evidence/V2.1-01/` (gitignored) and `ADORA_V2_1_01_REVIEW_PACKAGE.zip`:

| Verification Check | Result | Raw Evidence |
|---|---|---|
| `ruff check services/api scripts/v2_local_runtime.py` | **PASS** (`All checks passed!`) | `logs/ruff.log` |
| `mypy app` (strict, `122` source files) | **PASS** (`0` issues) | `logs/mypy.log` |
| `alembic upgrade head`, `alembic check`, `audit_schema.py` | **PASS** (`51` tables, `569` cols, `0008_transactional_email`) | `logs/alembic-check.log` |
| Targeted V2.1-01 suite (`tests/test_v2_1_01_brevo_email.py`) | **PASS** (`12 passed, 0 failed`) | `logs/pytest-v2-1-01.log` |
| Full backend regression (`pytest -q`) | **PASS** (`559 passed, 0 failed`, 15 A2 cloud-target skipped) | `logs/pytest-full.log` |
| `pnpm api:generate` & `@adora/api-client build` | **PASS** (`0` errors) | `logs/api-generate.log`, `logs/api-client-build.log` |
| `@adora/web typecheck` & `@adora/web lint` | **PASS** (`0` errors) | `logs/web-typecheck.log`, `logs/web-lint.log` |
| `@adora/web test` | **PASS** (`82 passed, 0 failed`) | `logs/web-test.log` |
| `@adora/web build` (Next.js 16.4.6 Turbopack) | **PASS** (`65/65` routes including `/admin/email`, `/verify-email`) | `logs/web-build.log` |
| `v2_local_runtime.py prepare / start / check / stop` | **PASS** (`email_worker_alive: true`, `ok: true`, clean stop) | `logs/runtime-*.log` |
| Real browser acceptance (`scripts/verify_v2_1_01_browser.mjs`) | **PASS** (`0` console errors, `0` page errors, `3` MP4s, `13` PNGs) | `verification/browser-acceptance.json` |

### Real-Time 30 FPS H.264 Recordings (FFmpeg Decode-Verified)
1. `recordings/01-register-otp-verification-and-recovery.mp4` (`1440×900`, `30 fps`, `11.57s`, `318` frames, SHA-256 `bd0db37acd58175541ccb97a96b86b7d081370c38677803f8b74cb20129290c5`)
2. `recordings/02-simulated-checkout-and-document-fulfillment.mp4` (`1440×900`, `30 fps`, `6.08s`, `107` frames, SHA-256 `0d84802fcd17b17df7139003947e231ad99b89e1fc00d89f70d611882e85ac1d`)
3. `recordings/03-admin-email-operations-templates-and-retry.mp4` (`1440×900`, `30 fps`, `8.91s`, `50` frames, SHA-256 `c5bdda080bdd9c4eaa6992a68b9da07b87352f2ee1c33f0fd0e0eac9c7666565`)

---

## 9. Production Constraints, Security Operations & Controlled Live Activation

### Known Production Constraints Before Tier 2 / Tier 3 Launch
1. **Personal Gmail Sender Limitations:** Sending through Brevo with a `@gmail.com` `From` address breaks strict DMARC alignment (`p=reject`/`p=quarantine`) and risks spam-folder placement. Before Tier 2/3, configure a dedicated ADORA domain (`no-reply@mail.adora.vn`) with authenticated **SPF**, **DKIM**, and **DMARC** records in Brevo.
2. **Dynamic IPv6 & Outbound IP Authorization:** Local residential/ISP connections rotate IPv4/IPv6 addresses, which triggers Brevo `401 unauthorized_ip` rejections when IP restriction is active. Production outbox workers require static NAT egress IPs authorized in Brevo Security settings.
3. **Brevo Account Restrictions & Quotas:** Newly provisioned Brevo accounts may have transactional sending caps or manual activation review (`403 account_restricted`). Monitor daily Brevo quota and webhook bounce/complaint rates before enabling high-volume traffic.
4. **Worker Deployment & Scaling:** Run `python -m app.modules.email.worker` as a dedicated process/container alongside FastAPI. Multiple replicas safely coordinate via PostgreSQL `FOR UPDATE SKIP LOCKED` and processing leases without double-claiming.
5. **Key Separation, Rotation & Retention:**
   - Keep `BREVO_API_KEY`, `EMAIL_OTP_HMAC_KEY`, and `EMAIL_OUTBOX_ENCRYPTION_KEY` strictly independent in a managed secrets vault.
   - Rotating `EMAIL_OTP_HMAC_KEY` invalidates in-flight 10-minute OTPs cleanly (users simply request a new code). Rotating `EMAIL_OUTBOX_ENCRYPTION_KEY` should drain `pending`/`retry_scheduled` rows first (all terminal rows already have `encrypted_payload = NULL`).
   - Schedule periodic retention pruning for old `email_outbox_messages`, `email_outbox_events`, and expired `email_otp_challenges` rows per data-retention policy.

### Product Owner Controlled Live Verification Procedure (`<= 5` Messages)
When explicitly ready to verify actual inbox delivery through Brevo:
1. Confirm `F:\Coding\Adora System Mega Project\adora-local-secrets\brevo.env` contains valid `BREVO_API_KEY`, verified `EMAIL_FROM_ADDRESS`, and exact `BREVO_TEST_RECIPIENT`.
2. Authorize your workstation's current outbound IPv4/IPv6 in Brevo → Security → Authorized IPs.
3. Start your local runtime with explicit live-test activation:
   ```powershell
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py start `
     --run "F:\Coding\Adora System Mega Project\adora-local-runtime" `
     --brevo-env "F:\Coding\Adora System Mega Project\adora-local-secrets\brevo.env" `
     --enable-controlled-live-test
   ```
4. Register or trigger a test email using **only** the exact `BREVO_TEST_RECIPIENT` address (any other address is automatically cancelled and never rerouted; historical pre-activation rows are blocked; total live sends are durably capped at `5` in `adora.email_live_quota_ledger`).
5. Inspect `/admin/email` for `provider_accepted` (`HTTP 201` + Brevo `messageId`), verify receipt in your inbox, and immediately roll back to safe offline mode by running `stop` then `start` **without** `--enable-controlled-live-test`.
