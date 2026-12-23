# ADORA DEMO-03 — Commerce & Checkout

Verified on 2026-11-28 (Asia/Bangkok). Outcome: **COMMERCE & CHECKOUT READY for the isolated local demo**. No public sale, payment, fulfillment or production deployment is implied.

## Baseline and DEMO-02 closure

Branch: `feature/adora-data01-travel-knowledge`. The task began at `55b983b5b8f58ae3092f98fa9d7cfc8097cde620` with the authorized uncommitted DEMO-02 delivery. Its exact 24-path report allowlist was reviewed and committed as `2d397bc9f681e444007e0564d7b9ed9519481b1c`, parent `55b983b5b8f58ae3092f98fa9d7cfc8097cde620`, subject `feat(demo): integrate grounded AI and customer journeys`. Committed blobs matched reviewed working bytes; whitespace and historical integrity passed. Immediately afterward, status contained only the protected untracked archive.

DEMO-02 focused verification: 356 API tests and 26 browser assertions passed after restoring its existing disposable Docker runtime. The verifier's waits were made explicit for visible/enabled controls and loaded saved rows; assertions were retained. Its verdict remains **CUSTOMER JOURNEY READY / LIVE AI UNVERIFIED**. Evidence: external `demo02-evidence/closure-verified.xml`, `closure-browser-accepted/results.json` and `final-git-state.json`.

The new DEMO-02 commit is DEMO-03's authoritative parent. No accepted homepage, cinematic/Atelier motion, authentication implementation, Gemini behavior, data pipeline, dependency lock or immutable baseline migration was replaced.

## Reused architecture and actual delta

FastAPI remains authoritative for identity, ownership and money. Existing Argon2id identity, JWT/rotating refresh sessions, Redis rate limiting, Next.js HttpOnly-cookie customer BFF, Origin validation, expected-account checks, local database attestation, saved `AtelierSession` journeys and durable `idempotency_requests` registry are reused.

Existing operational bookings depend on supplier inventory; existing payment attempts reference bookings. Neither is a suitable ADORA-owned planning-service order. The implementation therefore adds one distinctly typed `adora.service_orders` table, not a competing supplier-booking/payment workflow. It references an owned journey and its revision, without copying bulk source records. The account/journey composite foreign key enforces ownership relationally.

New endpoints under `/api/v1/service-commerce`: authenticated catalog, quote, create/list/read orders and cancel. They inherit DEMO-02's exact disposable-loopback database/comment guard; production and arbitrary localhost targets remain rejected. The Next customer BFF exposes only explicit commerce action/method combinations, bounded request bodies, no-store responses and the existing session/Origin boundary. Quote, order and cancellation rate limits are 30 per minute per customer/action and fail closed when Redis is unavailable.

## Service and illustrative pricing

SKU `ADORA-PLANNING-DEMO`, catalog contract `adora-demo-service-catalog-v1`. Default catalog configuration is absent; checkout cannot create orders without an explicitly configured valid development/test fixture. The fixture uses **100,000 VND**, version `illustrative-test-fixture-v1`, solely to exercise the local workflow. This is a developer-authored test amount, not owner-approved commercial pricing. Amounts are strict integer VND; zero, floats, unsupported currency, non-demo configuration and oversized/invalid files are rejected.

Catalog identity includes a physical SHA-256 of trusted server configuration. Service terms explicitly exclude supplier reservations, payment and completed consulting. Tax treatment/invoicing is undetermined; this is not presented as a real final tax-inclusive charge. No discounts, fees, tax rates or currency conversion were invented.

## Quote, transaction and lifecycle integrity

`adora-demo-checkout-v1` quotes are HMAC signed with a domain-separated existing server secret. They bind owner UUID, saved journey UUID/revision, exact SKU, currency, amount, price version, configuration hash, purpose, local environment, unique quote UUID and a 300-second validity interval. Browser-submitted totals, identities, service substitutions and payment status are rejected by strict request contracts. A quote is returned in response/request bodies, never a URL or browser credential store.

Order creation requires explicit demo-order confirmation. In one database transaction, it locks the customer's user row, checks owner-scoped idempotency, validates quote freshness/configuration and locks/revalidates the owned journey revision. It persists the immutable service snapshot and completed idempotency record together. Database unique keys additionally protect `(user_id, idempotency_key)` and `(user_id, quote_id)`.

An identical completed retry returns the existing order even if the original quote has since expired or the catalog has changed/unavailable: it creates no new financial action. The same key with another signed quote returns 409. A consumed quote with another key returns 409. A failed transaction leaves neither an order nor a completed idempotency record.

State machine: `pending_payment -> cancelled`; no paid, fulfilled or refund states are reachable. Database checks and an immutable-snapshot/state-transition trigger protect financial fields and terminal states. All reads/cancellation filter the authenticated owner; foreign objects return safe 404 responses. Cancelled orders retain their financial history. A journey referenced by an order cannot be deleted (409), including after cancellation. Order history is bounded to the latest 50; no scale/pagination claim is made.

## Isolated PostgreSQL migration evidence

Only fresh task-labelled containers `adora-demo03-local-pg` and `adora-demo03-local-redis` were provisioned from retained local images, with loopback ports 55443/56390, new disposable credentials/token, explicit test environment and matching database comment. PostgreSQL 17/PostGIS and Redis remain isolated from Supabase and ordinary development settings. Root `.env` was not modified. Private disposable configuration is external and must not enter Git.

Alembic `0003_service_commerce` follows immutable `0002_atelier`. Canonical 0001/0002 artifacts remain unchanged. Executed on the fresh isolated database: base-to-head upgrade, Alembic check, schema audit, empty-local downgrade to 0002, re-upgrade to 0003 and final audit. Evidence: `demo03-evidence/migration-0.log` through `migration-5.log`, `final-check.log`, `final-scripts_audit_schema.py.log`.

Final result: **31 mapped business tables, 288 columns, 9 critical composite foreign keys, 10 critical indexes, revision `0003_service_commerce`**; no new upgrade operations detected. Existing spatial, ownership and immutable-revision audit checks remain. The historical synchronous 0002 audit profile is retained explicitly for the unchanged cloud bootstrap code; latest async audit uses 0003. The old cloud bootstrap runner is still pinned to 0002 and refuses the new head: it is not an authorized deployment mechanism for this migration. No cloud deployment was attempted.

## Customer interface and browser evidence

Existing saved journey rows expose the ADORA demo-service entry and My Orders. The integrated editorial panel provides server catalog/terms, quote review, confirmation checkbox, create-demo-order action, immutable price/status, details and explicit cancellation confirmation. Existing typography, ink/paper/gold treatment and native keyboard controls are reused. No payment button/provider branding or invoice download was added.

Late responses are discarded after account/component lifecycle changes. Every BFF request rechecks the real authenticated account against the expected account. Logout/account switching resets the panel. Failed history loading is distinguished from an empty history; unavailable catalog does not hide existing orders. A failed checkout retains its idempotency key; refresh never auto-submits an order. Session expiration, quote expiration, conflict and unavailable states are truthful.

Real production Next.js -> BFF -> FastAPI -> isolated PostgreSQL browser execution passed **25 assertions** (`browser-final/results.json`). It registered synthetic accounts, generated/regenerated and saved a grounded preview, obtained a quote, required explicit confirmation, created an order, simulated losing its successful HTTP response and retried to the same order. Logout/login restored history; another customer was denied quote/read/cancel access; stale-account and cross-origin requests failed. Cancellation remained terminal after refresh. No uncaught browser exceptions occurred. Expected negative-test HTTP errors are not represented as runtime exceptions.

Commerce overflow checks passed at **360/390/768/1024/1440/1920**. Visual evidence was captured and inspected: `browser-final/checkout-pending-desktop.png` and `order-history-mobile.png`. Unchanged DEMO-02 browser regression passed **26 assertions**; DEMO-01 passed **25**. Existing CXP regression exited 0, including six Atelier entry points, navigation/history, focus/keyboard, mobile menus, reduced motion, no-JS fallback and eight widths (`cxp-regression/cxp04f_evidence_manifest.json`). No physical-device or assistive-screen-reader certification is claimed.

## Verification commands and results

Commands use the existing project-local Python 3.12 environment and process-scoped external disposable configuration, never production credentials. PostgreSQL async execution uses the repository's Windows SelectorEventLoop server/test conventions.

| Gate | Actual result |
| --- | --- |
| `python -m pytest tests/test_demo03.py tests/test_demo02.py tests/test_demo_planning.py tests/test_identity_integration.py tests/test_atelier_api.py tests/test_atelier_provider.py tests/test_atelier_domain.py tests/test_gemini_serialization.py tests/test_gemini_r2.py tests/test_orm_foundation.py tests/test_database_safety.py` from API directory | **382 passed, 0 failed, 0 skipped**, `verified-api.xml` |
| Separate security primitives, rate-limit and authorization pytest | **12 passed, 0 failed, 0 skipped**, `security.xml` |
| Web unit tests | **62 passed**, including strict commerce contracts |
| TypeScript typecheck; generated API-client build | PASS |
| Web ESLint | PASS; 16 inherited image warnings in unchanged creative-lab files, no new commerce warning |
| Ruff check; Ruff format check on 12 changed Python app/test files | PASS; Alembic directory remains excluded under existing project configuration |
| Strict mypy on API app | PASS, 82 source files |
| `corepack pnpm@12.16.1 api:generate` | PASS; generated client contract reviewed |
| Next.js production build | PASS, 24 page entries |
| `ADORA_VERIFY_OUTPUT=<external path> node scripts/verify_demo03.mjs` | PASS, 25 assertions against local production server |
| Existing DEMO-01, DEMO-02, CXP browser verifiers against same local runtime | PASS as recorded above |
| `python -B tools/travel-data/run.py replay --workspace ../adora-data-workspace --batch pilot-20261126-final-v1` | `replay_identical` |
| `python -B tools/travel-data/harden.py replay --workspace ../adora-data-workspace --batch coverage-20261126-final-v2` | `replay_identical` |

New PostgreSQL cases include simultaneous HTTP requests with independent request sessions (both 201, exactly one order); different-key/quote conflicts; expired, altered and stale quotes; foreign ownership; invalid currency/amount/configuration; historical snapshot stability after configuration change; direct SQL snapshot/paid/terminal-transition rejection; and an injected database failure after order insertion proving atomic rollback and safe retry. Existing assertions were not weakened. Local setup failures and an initial browser script text-encoding failure were corrected before the final passing executions; they are not counted as successful runs. The full travel-data unit suite was not repeated because its source/dependencies were unchanged; historical replays and hash checks were freshly executed.

## Source integrity and security boundaries

`demo03-evidence/integrity.json` verifies all **11 accepted policy physical hashes**, all **31 pinned inputs**, both accepted batches' referenced output hashes and archive hash. Parent manifest remains `96c2d4c1a7ca1c373ad99634e2216b326925fc776749b0a3d63fc51de8090a94`; final-v2 manifest remains `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`. No historical line endings/hash expectations were normalized or changed. The real-data reference baseline remains 1,141 source records / 1,139 entities; 407 eligible activity references do not become R3 or supplier inventory.

Protected archive SHA-256: `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`; unchanged, untracked and unstaged. No raw dataset, database dump, runtime credential, session token, source-private payload or screenshot is committed. Logs/screenshots and disposable secret configuration stay in external `adora-data-workspace/demo03-evidence/`.

Production/Supabase access and writes **0**; production migrations **0**; Gemini calls **0**; payment/provider calls **0**; new travel-data acquisition **0**; quality promotions **0**; public deployment, merge and push **0**. Authorized local database migrations, synthetic account creation and test/demo order writes did occur. Actual Gemini inference remains **UNVERIFIED**; deterministic preview is preserved and honestly labelled.

## DEMO-04 handoff and remaining limitations

Future payment integration can read the authenticated owner's immutable order UUID, amount, currency and service snapshot. It requires a separately approved gateway/configuration, service-order-specific payment-attempt/event correlation, verified idempotent callbacks, reconciliation, audited state transitions and a new migration. Existing booking-bound payment attempts must not be repurposed implicitly. There is no webhook, fake paid event, automatic fulfillment, refund, tax invoice or live supplier booking in this delivery.

Owner-approved commercial prices, tax/legal terms, production credential/deployment design, email/recovery readiness and public source-use clearance remain separate decisions. Local history is latest-50, not a full commercial operations system. Current local demo URL: `http://127.0.0.1:3117/ai-planner?mode=reference`, API on loopback 8113. Servers require the existing external disposable process configuration; no ordinary `DATABASE_URL` was switched to Supabase.

## Exact Git inventory and conditional closure

The single DEMO-03 commit is authorized for exactly these 25 files:

```text
apps/web/src/app/api/customer/route.ts
apps/web/src/components/planner/customer-journeys.tsx
apps/web/src/components/planner/reference-planning.css
apps/web/src/components/planner/service-checkout.tsx
apps/web/src/lib/commerce-contract.test.ts
apps/web/src/lib/commerce-contract.ts
packages/api-client/src/schema.d.ts
infrastructure/db/sql/0003_service_commerce.sql
scripts/verify_demo03.mjs
services/api/alembic/versions/0003_service_commerce.py
services/api/app/api/router.py
services/api/app/core/config.py
services/api/app/domain/models/__init__.py
services/api/app/domain/models/service_order.py
services/api/app/infrastructure/schema_audit.py
services/api/app/modules/demo_planning/journeys.py
services/api/app/modules/service_commerce/__init__.py
services/api/app/modules/service_commerce/router.py
services/api/app/modules/service_commerce/schemas.py
services/api/app/modules/service_commerce/service.py
services/api/tests/fixtures/demo_service_catalog.json
services/api/tests/test_database_safety.py
services/api/tests/test_demo03.py
services/api/tests/test_orm_foundation.py
docs/reports/ADORA_DEMO03_COMMERCE_CHECKOUT_REPORT.md
```

Subject: `feat(demo): deliver service commerce and checkout`. Parent: `2d397bc9f681e444007e0564d7b9ed9519481b1c`. The resulting full SHA, staged/committed byte comparison, exact paths and post-commit status are recorded in the final handoff and external `demo03-evidence/final-git-state.json` (a commit cannot embed its own SHA). Required final status is solely `?? docs/reports/assets/unrestricted-creative.zip`; no third commit, amend or historical report rewrite is permitted.
