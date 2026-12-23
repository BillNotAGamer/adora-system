# ADORA DEMO-04 — Isolated payment simulation and demo billing

2026-11-29, Asia/Bangkok. **SIMULATED PAYMENT & BILLING READY**, for the attested local development/test runtime only. No real payment, settlement, booking, fulfillment, tax invoice or public deployment is implemented.

## Baseline and preservation

Branch: `feature/adora-data01-travel-knowledge`. Starting HEAD: `70717deec75e782f5e22828edec2675d6b8a2af8`, parent `2d397bc9f681e444007e0564d7b9ed9519481b1c`, subject `feat(demo): deliver service commerce and checkout`. Its actual 25-file commit inventory matches the DEMO-03 report; every committed blob matched its working-file bytes. No missing DEMO-03 commit needed repair. Initial status was solely `?? docs/reports/assets/unrestricted-creative.zip`.

Root/web AGENTS.md, DEMO-01/02/03 reports, existing payment/booking mappings, local database guards, identity, BFF, service commerce, schema audit and installed Next.js route-handler documentation were inspected. Verification and React review skills informed the browser-to-API-to-database checks and lifecycle/accessibility review. Existing auth, cinematic/Atelier behavior, Gemini provider and historical data-engineering contracts remain intact.

## Architecture and product flow

Existing operational `PaymentAttempt` is booking-bound with gateway-specific constraints; it was not repurposed. Existing customer identity, HttpOnly sessions, same-origin/no-store BFF, stale-account checks, saved journeys, server catalog, signed quotes, transactional orders and Redis rate limiter are reused.

The new `app.modules.service_commerce.simulation` adapter has identity `isolated-demo-payment-v1`. It is entirely local, without external gateway SDKs, credentials, webhooks or network calls. `ADORA_DEMO_PAYMENT_ENABLED` defaults false. Every simulation/history/receipt route additionally requires the existing development/test flag and exact loopback disposable database name/comment attestation. Production rejects even when the simulator flag is true; arbitrary local database targets fail closed. Root `.env` and ordinary database configuration were not edited.

Authenticated owned order -> explicit synthetic outcome/confirmation -> pending attempt -> signed synthetic completion -> immutable event and atomic terminal transition -> read-only reconciliation/history -> owned PDF download. Separate initiation and completion make interrupted requests recoverable: reopening history returns the pending attempt's server-authenticated completion envelope. No automatic background retry or real provider timeout is simulated with a misleading delay.

## Contracts, financial integrity and concurrency

Two new tables: `adora.service_payment_attempts` and `adora.service_payment_events`. Attempts retain owner/order, exact immutable VND amount/currency, mode, chosen synthetic outcome, idempotency key, expiry and timestamps. Events retain a unique attempt/transaction identity, authenticated-envelope fingerprint and immutable receipt snapshot. Snapshot fields contain only the ADORA-owned service description, order/journey references, amount, mode, status and server timestamp; no traveler/source bulk data, bank facts or tax calculation.

Attempt states: `pending -> succeeded_demo | declined | cancelled | timeout | expired`. Order states: `pending_payment -> cancelled | paid_demo`. Declined/cancelled/timeout/expired attempts leave the order unpaid and allow a new explicit attempt; cancelling an attempt is distinct from cancelling its order. An already cancelled order cannot initiate/complete payment. An already demo-paid order cannot be cancelled, returned to pending or charged again. No unqualified `paid`/fulfilled state is accepted.

Initiation keys are owner-scoped, with conflict rejection for changed order/outcome. Customer then order locks serialize initiation; completion locks the owned order and refreshes attempt state after waiting. One-pending and one-success-per-order partial unique indexes, unique attempt events and immutable triggers add database enforcement. Replayed identical initiation/completion returns existing evidence, not another event or receipt.

The completion envelope is HMAC authenticated with a dedicated domain separator and binds mode, attempt, owner, order, amount/currency, outcome and expiry. The browser cannot submit totals or arbitrary financial state. Altered envelopes/extra amount fields are rejected; another owner receives 404. The envelope is never put in a URL, browser storage or report. A valid expired pending attempt records `expired`, never success. Terminal replay verifies the envelope but makes no additional transition.

Event insertion, attempt completion and `paid_demo` transition share one database transaction. Database triggers verify owner/amount/order consistency, append-only events, allowed terminal transitions and matching successful simulation evidence before demo-paid status. Financial snapshots remain immutable. A failure injected after the event insert rolled all three changes back; the same pending attempt then completed safely. Reconciliation compares terminal attempts/events, money and unique successful evidence with order status; discrepancies block UI initiation rather than fabricate a repair. No external bank reconciliation is claimed.

## Migration and isolated database evidence

New revision `0004_demo_payments` follows `0003_service_commerce`. Canonical 0001, 0002 and 0003 SQL/Python artifacts were not changed. The new revision replaces the order guard through versioned DDL, retaining snapshot immutability while allowing only evidence-backed `paid_demo`. Existing booking/payment tables are untouched.

Fresh task-labelled containers `adora-demo04-local-pg` / `adora-demo04-local-redis` use retained `postgis/postgis:17-3.5` / `redis:7.4-alpine` images and loopback ports 55444/56391. Actual PostgreSQL **17.5**. Database `adora_pe01_demo04_20261129` has isolated random credentials and a fresh matching disposable comment/token. No Supabase/shared database was contacted. Private configuration is outside Git under `adora-data-workspace/demo04-evidence/`.

Executed base -> 0001 -> 0002 -> 0003 -> 0004, Alembic check, schema audit, empty-local downgrade to 0003, re-upgrade and audit. Final results: **33 tables, 308 columns, 9 critical composite foreign keys, 12 critical indexes, revision `0004_demo_payments`**, zero meaningful Alembic drift. Historical 0002 audit profile remains explicit; the unchanged cloud runner still refuses newer unapproved migration heads.

Downgrade with actual payment evidence present was separately rejected by the migration's preservation guard; transactional rollback kept revision 0004 and all evidence. This is deliberately not a destructive recovery path. Logs: `migration-verified-0.log` through `migration-verified-5.log`, `protected-downgrade-rejection.log`, `final-alembic-check.log`, `final-schema-audit.log`.

An initial local migration syntax error rolled back and was corrected before the successful first application of 0004. The successful migration artifact was then preserved. No accepted historical migration was edited.

## Customer experience and receipt

My Orders retains existing typography, ink/paper styling and checkout. Each order exposes an explicit transaction/history panel, synthetic-outcome select, confirmation checkbox, processing status, terminal result, recovery control for pending attempts and successful receipt download. Native labelled controls, fieldset disabling, polite status announcements and account/unmount response invalidation are used. Paid-demo status is explicitly distinguished from cancellation; a browser-detected old two-state label was fixed with a unit regression.

Prominent disclosure: **DEMO / TEST TRANSACTION — NOT A TAX INVOICE — NO REAL PAYMENT COLLECTED**. Immutable price remains the DEMO-03 **100,000 VND illustrative fixture**, not approved commercial pricing. No supplier availability, operational data, service fulfillment, VAT or authorized invoice is implied.

Receipt: deterministic, one-page PDF 1.4 generated from the immutable successful event snapshot, not current catalog or browser data. It includes service, order, transaction, UTC timestamp, amount/currency, journey, simulation mode and non-booking/non-tax disclosures. Authenticated ownership and simulation guards protect every retrieval; headers enforce attachment, no-store and nosniff. The BFF verifies PDF type and bounds size to 64 KB. Failed attempts have no receipt. Duplicate requests produce the same bytes for the same snapshot. No customer credentials/PII or active HTML/scripts are embedded.

An actual browser download was saved, parsed with existing Poppler `pdfinfo`, rendered with existing `pdftoppm` and visually inspected (`receipt-preview.png`). It is one unencrypted 650x820-point page, without forms or JavaScript, 1,249 bytes for the inspected example. The minimalist standard-font renderer is ASCII only: unsupported punctuation renders as `?`; localized/Unicode receipt typography and tagged-PDF accessibility are not certified. Poppler emitted local optional display-font warnings but rendered the receipt correctly. This is a demo transaction receipt, not an official Vietnamese electronic invoice.

## Actual verification

All evidence below is external under `adora-data-workspace/demo04-evidence/`. Tests use only the existing Python 3.12 venv and process-scoped attested local configuration; no dependencies were installed/upgraded.

| Gate | Command / evidence | Observed result |
| --- | --- | --- |
| Focused payment/commerce/schema safety | `python -m pytest tests/test_demo04.py tests/test_demo03.py tests/test_orm_foundation.py tests/test_database_safety.py -q`; `payments-tests.xml` | 36 passed, 0 failures/skips |
| Relevant API regression | pytest DEMO-04/03/02, demo planning, identity integration, Atelier API/provider/domain, Gemini serialization/R2, ORM foundation and database safety; `verified-api.xml` | **392 passed, 0 failures/skips**, 22.21 s |
| Security regression | pytest security primitives, rate limit and authorization; `security.xml` | **12 passed, 0 failures/skips** |
| Web units | `corepack pnpm@12.16.1 --filter @adora/web test` | **64 passed, 0 failures/skips** |
| Generated API client | `pnpm api:generate`, API-client build | PASS; OpenAPI remains authoritative |
| Web typecheck / ESLint | workspace scripts | PASS; 16 inherited image warnings in unchanged creative-lab files, no new warning |
| Ruff | `python -m ruff check services/api/app services/api/tests` | PASS |
| Scoped format | Ruff format check on all 12 changed Python app/test files | PASS; migrations remain excluded by existing config |
| Broad format observation | Ruff format check over entire app | Five unchanged inherited files would reformat: catalog repository/service, geospatial service, partner repository/router. They were preserved; no claim of globally clean formatting |
| Strict Python typing | `python -m mypy services/api/app services/api/tests/test_demo04.py` | PASS, 84 source files |
| Next production build | workspace `build` | PASS, 24 page entries; existing Google Fonts required network-enabled build after sandbox font-fetch failure |
| New real browser E2E | `ADORA_VERIFY_OUTPUT=<external> node scripts/verify_demo04.mjs`; `browser-release-final/results.json` | **32 assertions passed**, including the corrected Vietnamese payment-entry label |
| Unchanged customer E2E | `verify_demo01.mjs`, `verify_demo02.mjs`, `verify_demo03.mjs` against final production build | **25 / 26 / 25 assertions passed**, `demo01-final-regression`, `demo02-final-regression`, `demo03-final-regression` |
| Unchanged cinematic regression | `verify_cxp04c_integration.mjs`; `cxp-regression/cxp04f_evidence_manifest.json` | Exit 0; six movement entry points, history/scroll/focus, mobile, reduced motion, no-JS fallback, eight widths; recorded videos decode |
| Accepted historical data | `run.py replay ... pilot-20261126-final-v1`; `harden.py replay ... coverage-20261126-final-v2` | Both `replay_identical` |

New PostgreSQL tests cover every synthetic outcome, expiry, idempotent initiation/event replay, forged envelopes, extra amount input, ownership, cancelled orders, direct unevidenced demo-paid SQL rejection, immutable/append-only evidence, concurrent HTTP initiation/completion through separate database sessions with exactly one event, rollback/recovery, secure immutable receipt bytes and simulator production/arbitrary-target rejection. PDF offsets/escaping/determinism are tested independently. No assertion was weakened or skipped. Mocked faults are identified as synthetic.

The final browser test registered/logged in synthetic accounts, saved a real-reference journey, created the order, tested checkout response-loss recovery, exercised all four synthetic outcomes, observed demo-paid status, downloaded the PDF, reopened history, denied foreign transaction/receipt/completion access and checked 360/390/768/1024/1440/1920 widths. Zero uncaught browser exceptions. Desktop/mobile evidence: `browser-release-final/demo-paid-receipt-desktop.png`, `demo-payment-mobile.png`; the fixed header partially occludes the panel heading at the captured scroll position, while transaction/history controls are visible. Physical-device and assistive-screen-reader verification was not performed.

Earlier browser attempts are retained: initial verifier waits did not account for completion/reconfirmation and disabled-fieldset timing; later E2E found the real order-card label defect described above. Final diff review also caught an incorrectly encoded Vietnamese entry label; it was corrected and gained a browser assertion. Final evidence follows these fixes and the final build. Earlier failed attempts are not counted as passes. Test-owned Chrome/Next processes only were managed; unrelated owner processes were not terminated.

## Historical integrity and scope controls

`integrity.json` verifies all 11 byte-sensitive policies, all 31 pinned final-v2 inputs, both batches' output inventories, original migrations and accepted replay. Parent manifest SHA-256: `96c2d4c1a7ca1c373ad99634e2216b326925fc776749b0a3d63fc51de8090a94`; final-v2: `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`. Historical bytes and line endings were not normalized.

Protected archive SHA-256: `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`; remains unchanged, untracked and unstaged. No source dataset, raw provider payload, screenshot/log, SQLite/database dump, credential, signed event envelope or production secret belongs in Git. Root environment files and dependency locks are unchanged.

Production/Supabase database access/writes/migrations **0**; external payment calls/real money/refunds **0**; Gemini calls/changes **0**; new travel data acquisition/extraction **0**; R2/R3 promotion **0**; public deployment, merge and push **0**. Authorized local test migrations and synthetic account/order/payment writes did occur. Only the existing unchanged Google Fonts were fetched for the build; no payment provider was contacted. Existing live AI remains unverified.

## Future integration boundary and limitations

DEMO-05 may attach a future Travel Pack to an owned order, successful immutable demo transaction/event and journey revision/snapshot. No Travel Pack generation or delivery is implemented here. Demo payment is not evidence of a real customer purchase, tax compliance, service fulfillment, source publication rights or bank settlement.

A real gateway requires a separate owner decision, credentials/environment, provider-authenticated callback adapter, service-order payment mode/schema evolution, settlement/refund/reconciliation rules and production review. Never enable a real interface by renaming this simulator. Simulation routes and signed envelopes must remain isolated from future production payment entry points. No production deployment or migration is approved by this local milestone.

Listings show latest 50 orders/attempts; reconciliation inspects retained events independently. This is not customer-scale billing operations. Evidence-bearing downgrade is intentionally blocked; any future rollback/recovery must preserve transactions and receive separate review. PDF Unicode/tagging, operational email/recovery, approved public prices/tax terms and public source-data permissions remain outside this delivery.

## Exact Git inventory and closure

One authorized commit, subject `feat(demo): deliver simulated payments and demo billing`, parent `70717deec75e782f5e22828edec2675d6b8a2af8`, with exactly these 24 reviewed paths:

```text
apps/web/src/app/api/customer/route.ts
apps/web/src/components/planner/demo-payment.tsx
apps/web/src/components/planner/service-checkout.tsx
apps/web/src/lib/commerce-contract.test.ts
apps/web/src/lib/commerce-contract.ts
apps/web/src/lib/simulation-contract.test.ts
apps/web/src/lib/simulation-contract.ts
docs/reports/ADORA_DEMO04_PAYMENT_SIMULATION_BILLING_REPORT.md
infrastructure/db/sql/0004_demo_service_payments.sql
packages/api-client/src/schema.d.ts
scripts/verify_demo04.mjs
services/api/alembic/versions/0004_demo_service_payments.py
services/api/app/api/router.py
services/api/app/core/config.py
services/api/app/domain/models/__init__.py
services/api/app/domain/models/service_order.py
services/api/app/domain/models/service_payment.py
services/api/app/infrastructure/schema_audit.py
services/api/app/modules/service_commerce/schemas.py
services/api/app/modules/service_commerce/service.py
services/api/app/modules/service_commerce/simulation.py
services/api/tests/test_database_safety.py
services/api/tests/test_demo04.py
services/api/tests/test_orm_foundation.py
```

Full resulting SHA, parent, exact committed paths, reviewed-byte equality and post-commit status are in the final handoff and external `final-git-state.json`; the report cannot embed its own commit SHA. Staging uses an explicit allowlist and command-local line-ending settings, never a directory-wide add. Required final status: only `?? docs/reports/assets/unrestricted-creative.zip`. No second routine closure commit, amendment, push or branch change.

Local demo: `http://127.0.0.1:3118/ai-planner?mode=reference`, API loopback 8114, with the external disposable process configuration. The simulator is not enabled in default configuration.
