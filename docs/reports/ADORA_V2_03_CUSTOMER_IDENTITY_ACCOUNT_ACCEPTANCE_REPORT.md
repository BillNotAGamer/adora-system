# ADORA V2-03 — Customer Identity & Personal Account Acceptance Report

- **Phase:** ADORA V2-03 — Customer Identity & Personal Account
- **Branch:** `feature/adora-v2-commercial-product`
- **Authoritative Baseline (Parent):** `0a48e6299f278d157bd6eaad3ccd106001785c79` (`refactor(v2): elevate premium journey experience and verify live integration`)
- **Schema Revision:** `0006_customer_account_lifecycle` (additive on `0005_travel_pack`)
- **External Gemini Policy:** Disabled throughout V2-03 (`ADORA_GEMINI_ENABLED=false`, `ADORA_CONCIERGE_AI_ENABLED=false`, zero external provider calls; historical V2-01C/V2-02C ledgers untouched)
- **Protected Archive (`docs/reports/assets/unrestricted-creative.zip`):** Preserved unmodified & untracked (SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`)

---

## 1. Executive Summary

ADORA V2-03 replaces all transitional embedded customer login/register forms with dedicated, luxury-editorial standalone authentication pages and a cohesive, owner-scoped Personal Account membership hub, backed by an additive PostgreSQL lifecycle migration (`0006_customer_account_lifecycle`), a secure out-of-band local email delivery sink, immediate server-side access-token revocation (`tokens_valid_after`), and a repository-owned reproducible local runtime CLI (`scripts/v2_local_runtime.py`).

All owner-accepted V2-01/V2-01C AI Concierge, V2-02/V2-02C Destination Discovery and Personal Journey Workspace experiences, and the frozen Payment & Checkout design (`/checkout/[orderId]`, `/checkout/[orderId]/complete`, quote/order/Travel Dossier immutability) remain preserved intact.

---

## 2. Delivered Architecture & Surface Inventory

### 2.1 Additive Database Migration (`0006_customer_account_lifecycle`)

- **Files:** `infrastructure/db/sql/0006_customer_account_lifecycle.sql`, `services/api/alembic/versions/0006_customer_account_lifecycle.py`
- **Additive changes (zero mutation to `0001..0005` baseline files or pinned hashes):**
  - `adora.users`: added `tokens_valid_after TIMESTAMPTZ`, `preferred_language TEXT NOT NULL DEFAULT 'vi'` (`CHECK IN ('vi','en')`), `travel_preferences JSONB NOT NULL DEFAULT '{}'::jsonb` (`CHECK jsonb_typeof = 'object'`), `ai_consent_default BOOLEAN NOT NULL DEFAULT FALSE`.
  - `adora.refresh_sessions`: added `client_label TEXT`, `last_used_at TIMESTAMPTZ`.
  - New table `adora.auth_action_tokens`: SHA-256 hashed single-use `email_verification` and `password_reset` tokens with `expires_at > created_at`, `consumed_at`, `revoked_at`, `requested_ip_hash`, and partial index `ix_auth_action_tokens_user_active`.
- **Migration Round-Trip Proof:** Verified `alembic upgrade head` (`0006`) → `alembic downgrade 0005_travel_pack` → `alembic upgrade head` (`0006`) → `alembic check` (zero pending drift) → `scripts/audit_schema.py` (`PASS: 35 tables, 332 columns, 9 critical composite foreign keys, 13 critical indexes, revision 0006_customer_account_lifecycle`).
- **Historical Users Transition Policy:** Existing accounts retain `email_verified_at IS NULL` (never silently marked verified), remain able to sign in cleanly, and see an honest verification prompt with one-click resend in `/account/security` and `/account/profile`.

### 2.2 Identity Lifecycle, Email Sink & Immediate Revocation

- **Out-of-Band Local Email Sink (`services/api/app/modules/identity/email_delivery.py`):** Writes structured JSON envelopes atomically to `ADORA_EMAIL_SINK_DIR` strictly validated to resolve **outside** `REPOSITORY_ROOT`. Action URLs are constructed exclusively from trusted `ADORA_PUBLIC_WEB_ORIGIN`. Zero public HTTP token-retrieval endpoints; raw tokens are never logged.
- **Immediate Server-Side Access-JWT Revocation:** `AccessClaims` encodes sub-second float `iat` (with floored integer `nbf`), and `get_current_principal` rejects any access token with `claims.issued_at < user.tokens_valid_after` (`401`). Both `reset-password`, `change-password`, and `POST /api/v1/account/sessions/revoke-others` advance `tokens_valid_after` so other devices lose **both** refresh and access validity immediately.
- **Endpoints added / enhanced:**
  - `POST /api/v1/auth/verify-email` (single-use consumption, replay rejected `400`)
  - `POST /api/v1/auth/resend-verification` (generic `202` enumeration-resistant, revokes prior active tokens)
  - `POST /api/v1/auth/forgot-password` (generic `202` enumeration-resistant, rate-limited)
  - `POST /api/v1/auth/reset-password` (strong password policy, single-use, revokes all sessions & access JWTs, **no auto-login**)
  - `POST /api/v1/auth/change-password` (requires `current_password`, rejects unchanged password `422`, rotates caller session & revokes all other sessions/tokens)
  - `PATCH /api/v1/concierge/conversations/{id}` (owner-scoped rename preserving `custom_title`)
  - `services/api/app/modules/account/router.py`: `GET /overview`, `GET/PATCH /profile`, `GET /sessions`, `DELETE /sessions/{id}`, `POST /sessions/revoke-others`, `GET /journeys`, `PATCH/DELETE /journeys/{id}` (safe archive when referenced by immutable `service_orders`/`service_order_journeys`, hard delete otherwise), `GET /conversations`, `GET /orders`, `GET /documents`.
- **OpenAPI & BFF Synchronization:** Regenerated `@adora/api-client` (`pnpm api:generate && pnpm --filter @adora/api-client build`). Extended `apps/web/src/app/api/customer/route.ts` and `apps/web/src/app/api/customer/concierge/route.ts`, and added `apps/web/src/app/api/customer/account/route.ts` (HttpOnly cookies, Origin CSRF checks, `X-Adora-Expected-Customer` stale-tab guard, server-side SHA-256 `X-Adora-Current-Session-Hash`, `Cache-Control: no-store`).

### 2.3 Standalone Authentication & Personal Account Surfaces

- **5 Standalone Authentication Routes:**
  - `/login` — Cinematic split-stage login with contextual anonymous-handoff banner, safe `returnTo` validation (`sanitizeAuthReturnPath` blocks external URLs, protocol schemes, and auth-loop paths), and status banners (`registered`, `verified`, `reset`, `expired`).
  - `/register` — Membership registration with live 12+ character / upper / lower / digit / symbol checklist, enumeration-resistant post-submit notice, and zero prechecked AI consent.
  - `/verify-email` — Strips `?token=...` from `window.location` immediately via `history.replaceState`, consumes single-use token, handles invalid/expired states with resend form.
  - `/forgot-password` — Enumeration-resistant recovery request.
  - `/reset-password` — Strips `?token=...` immediately via `history.replaceState`, enforces strong password + confirmation, directs cleanly to `/login?reset=1` without auto-login.
- **7 Personal Account Routes (shared `AccountShell` with auth guard & cross-tab sync):**
  - `/account` (Overview with real server counts, new-member welcome empty state, featured journey, recent activity)
  - `/account/journeys` (Editorial collection: Saved / Draft / Ordered / Archived filters, search, rename, safe delete/archive without mutating order snapshots)
  - `/account/conversations` (Search, rename, one-click resume exact Concierge conversation, confirm delete with explicit disclosure)
  - `/account/orders` (Owner-scoped Demo Order history, immutable `100.000 đ` amount, `DEMO — KHÔNG THU TIỀN THẬT` badge, pending continuation/cancel, linked Travel Dossier)
  - `/account/documents` (Owner-authorized immutable Travel Dossier & Demo Receipt PDF downloads via authenticated BFF, SHA-256 prefixes, no public URLs)
  - `/account/profile` (Display name, read-only verified email + resend, language, optional travel preferences with clear button and explicit privacy disclosure)
  - `/account/security` (Verification status, Change Password, real PostgreSQL active sessions with honest `client_label`, per-session revoke, revoke-all-others, AI default consent toggle, honest account-deletion & retention disclosure)
- **Transitional Embedded Form Replacement & Payment/Checkout Design Freeze:**
  - Replaced transitional embedded auth forms in `SiteHeader` (now live auth-aware member pill / `Đăng nhập`), `AuthHandoffCard` (route-based `/login?returnTo=/journey/{id}&handoff=attach` + explicit attach confirmation callout), and `ConciergeJourneyCanvas`.
  - **Checkout Design Freeze:** Only replaced the unauthenticated `!customer` inline login form on `/checkout` with links to `/login?returnTo=/checkout...` & `/register?returnTo=/checkout...`. Quote, order creation, `/checkout/[orderId]`, and `/checkout/[orderId]/complete` remain 100% unchanged.

### 2.4 Repository-Owned Reproducible Local Runtime (`scripts/v2_local_runtime.py`)

- Eliminates any dependency on Antigravity brain directories. Supports `prepare`, `start`, `check`, `stop`, and `status` against any external run directory outside Git (`--run "F:\Coding\Adora System Mega Project\v2-03-runtime-20261130"`), defaulting `ADORA_GEMINI_ENABLED=false` and configuring `ADORA_EMAIL_SINK_DIR` outside Git.

---

## 3. Automated Test & Static Quality Results

| Check | Result | Notes |
| --- | --- | --- |
| Backend `ruff check` | **PASS (0 errors)** | `services/api/app`, migration `0006`, tests, `scripts/v2_local_runtime.py` |
| Backend `mypy` | **PASS (0 errors / 106 files)** | Strict mode across entire API codebase |
| Alembic `0006 -> 0005 -> 0006` + `alembic check` | **PASS** | Zero pending autogenerate drift |
| Schema Audit (`scripts/audit_schema.py`) | **PASS** | 35 tables, 332 columns, 9 critical FKs, 13 critical indexes |
| Backend `pytest` (`services/api/tests`) | **531 passed, 0 failed, 15 skipped** | Includes all 4 new `test_v2_03_identity_account.py` suites; 15 skips are expected A2 cloud-bootstrap guards |
| `@adora/api-client` OpenAPI codegen & build | **PASS** | Synchronized with FastAPI OpenAPI |
| `@adora/web` `typecheck` & `lint` | **PASS (0 errors)** | Only 16 pre-existing `@next/next/no-img-element` warnings in `creative-lab` |
| `@adora/web` unit tests (`pnpm --filter @adora/web test`) | **79 passed, 0 failed** | Includes new `account-client.test.ts` return-path & password-policy suite |
| `@adora/web` production build (`next build`) | **PASS (43/43 routes)** | Next.js 16.4.6 Turbopack with `cacheComponents: true` |
| Historical V2-01C Legacy Regression (`verify_v2_01c_legacy_regression.mjs`) | **PASS (31 assertions)** | Confirmed homepage, `/destinations`, `/experiences`, `/trips`, `/ai-planner`, Concierge modal intact |

---

## 4. Browser Acceptance Scenarios (A–I) & Visual Review

Executed against the live production build via `scripts/verify_v2_03_identity_account.mjs` (`ADORA_GEMINI_ENABLED=false`, 0 console errors, 0 runtime exceptions):

- **Scenario A (Register, Login & New Member Welcome):** Passed (`Minh Anh Cao Nguyên`, header updated live, intentional empty-state welcome verified).
- **Scenario B (Email Verification & Account Recovery):** Passed (out-of-band local sink envelopes, `?token=` immediately stripped from URL bar on `/verify-email` and `/reset-password`, verified badge displayed, old sessions & access tokens revoked immediately, no auto-login after reset, new password login succeeded).
- **Scenario C (Continuous Anonymous Concierge Handoff):** Passed (Homepage → Concierge modal → Da Lat 3-day anonymous journey → `/journey/{id}` → standalone `/login?returnTo=/journey/{id}&handoff=attach` → sign in → returned to exact `/journey/{id}` → explicit user confirmation `"Xác nhận gắn hành trình vào tài khoản"` → Save Journey → Personal Account).
- **Scenario D (Personal Account & Journey Collection):** Passed (Overview real counts, Journeys filters, inline rename to `Đà Lạt Cao Nguyên Riêng Tư`, Checkout demo order completion `100.000 đ`).
- **Scenario E (Conversation History & Resume):** Passed (Renamed to `Tư vấn Đà Lạt Mùa Thông`, resumed exact conversation context in Concierge modal).
- **Scenario F (Order History & Travel Documents):** Passed (`100.000 đ` `paid_demo` order, authorized BFF PDF downloads verified as `%PDF-`: `ADORA-Travel-Dossier-DEMO-fd8028d3.pdf` `145,050 B`, `ADORA-Receipt-DEMO-1afe40f8.pdf` `1,249 B`).
- **Scenario G (Profile, Preferences & Account Security):** Passed (Profile display name & travel preferences persisted, 3 real active sessions listed, `"Đăng xuất mọi thiết bị khác"` immediately returned `401` on the second mobile session's access JWT, Change Password succeeded).
- **Scenario H (Cross-Account Isolation & Auth Guards):** Passed (Independent User B sees 0 journeys/orders/documents, receives `404` on cross-account journey rename; unauthenticated `/account` redirects to `/login`).
- **Scenario I (Reproducible Local Runtime Restart Persistence):** Passed (`scripts/v2_local_runtime.py stop` → `start` → `check` → re-login verified `saved=1, conversations=1, orders=1, documents=2` persisted intact).
- **6-Width Responsive Matrix (`360 / 390 / 768 / 1024 / 1440 / 1920px`):** All 22 viewport-route checks passed with **`0px` horizontal overflow** after fixing 3 visual defects caught during our screenshot & matrix review (search icon padding overlap on Journeys/Conversations, 61px overflow at 360px on `/account`, and raw backtick wording in the `/account/documents` banner).

---

## 5. Live CDP H.264 MP4 Recordings Inventory (`docs/reports/evidence/V2-03/recordings/`)

All 9 recordings were captured live via Chrome DevTools Protocol (`Page.startScreencast` + `Page.captureScreenshot` ticker), encoded to `H.264 (yuv420p, +faststart)` at `4 fps` via FFmpeg, and verified decode-clean (`ffmpeg -v error -f null`). Screencast capture was paused during password entry and `?token=` navigation so no credentials or single-use tokens appear in any frame.

| # | Filename | Resolution | Frames | Encoded FPS | Observed Capture FPS | Duration | Size (bytes) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `01-premium-login-and-register.mp4` | 1440×900 | 118 | 4 | 12.45 | 29.50s | 3,317,728 |
| 2 | `02-email-verification-and-account-recovery.mp4` | 1440×900 | 170 | 4 | 12.37 | 42.50s | 6,745,261 |
| 3 | `03-anonymous-concierge-authentication-handoff.mp4` | 1440×900 | 279 | 4 | 21.81 | 69.75s | 8,226,349 |
| 4 | `04-personal-account-and-journey-collection.mp4` | 1440×900 | 160 | 4 | 18.52 | 40.00s | 4,258,695 |
| 5 | `05-conversation-history-and-resume.mp4` | 1440×900 | 104 | 4 | 18.86 | 26.00s | 3,722,970 |
| 6 | `06-order-history-and-travel-documents.mp4` | 1440×900 | 128 | 4 | 20.49 | 32.00s | 2,778,492 |
| 7 | `07-profile-and-account-security.mp4` | 1440×900 | 158 | 4 | 19.74 | 39.50s | 3,918,080 |
| 8 | `08-mobile-authentication-and-account.mp4` | 390×844 | 133 | 4 | 24.62 | 33.25s | 1,326,616 |
| 9 | `09-motion-and-page-transitions.mp4` | 1440×900 | 182 | 4 | 28.79 | 45.50s | 3,894,584 |

---

## 6. Known Boundaries & Non-Goals Preserved

- **Email Delivery:** Uses local file-based sink (`ADORA_EMAIL_DELIVERY_MODE=local_sink`) outside the repository in local environments; external SMTP/transactional email provider integration belongs to production deployment configuration.
- **Self-Service Hard Account Deletion:** Intentionally omitted in V2-03 because `service_orders` and `service_order_journeys` enforce `ON DELETE RESTRICT` to preserve immutable financial/document snapshots; disclosed transparently on `/account/security`.
- **Admin / Operations Modules:** Intentionally deferred to V2-04.

---

## 7. Final Acceptance Verdict

**ADORA V2-03 — CUSTOMER IDENTITY & PERSONAL ACCOUNT READY FOR OWNER ACCEPTANCE**
