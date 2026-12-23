# ADORA DEMO-02 — Customer journeys and grounded provider boundary

2026-11-27, Asia/Bangkok.

Closure verification 2026-11-28: restored the stopped task-owned local runtime; 356 API checks and all 26 customer-browser assertions passed again. The verifier now waits for visible, enabled controls and loaded saved rows rather than relying on fixed click timing. No product behavior or acceptance assertion was weakened. Fresh evidence is `closure-verified.xml/.log` and `closure-browser-accepted/results.json` under the same external evidence root.

## Delivery verdict and verified baseline

**CUSTOMER JOURNEY READY / LIVE AI UNVERIFIED.** The local production-browser experience supports anonymous planning, registration, login, explicit draft attachment, persistent saved journeys, returning login, update/delete and account isolation. Source-transmission permissions are not established in the recorded policies, so **zero live Gemini requests** were issued. This is the explicitly permitted partial delivery, not full live-AI completion or production readiness.

Branch: `feature/adora-data01-travel-knowledge`. Starting HEAD: `55b983b5b8f58ae3092f98fa9d7cfc8097cde620`; exact parent `c70fe9c47b397ef8471338c4f79badfe768f9e8d`; subject `feat(demo): deliver real-data grounded travel planning`. Its 21 committed paths match DEMO-01's allowlist. Starting status contained only the protected untracked archive. Root/web AGENTS.md, installed Next.js route/cookie documentation, DEMO-01, source policies, identity, Atelier, ORM and test infrastructure were inspected. No historical phase was restarted.

## Reused capabilities and changes

| Capability | Existing foundation | DEMO-02 delta |
|---|---|---|
| Identity | `identity/service.py`, `security.py`, `dependencies.py`; `adora.users`, roles and refresh sessions | Customer UI and same-origin Next boundary; no second identity store/provider |
| Password/session security | Argon2id; SHA-256 refresh digests; JWT algorithm/issuer/audience/time validation; active-user/role lookup; Redis rate limits | HttpOnly customer cookies; explicit restoration/logout; sanitized customer responses and stale-account protection |
| Email | `email_verified_at` / response flag | Explicitly unverified; no email verification delivery or password recovery service found or claimed |
| Reference planning | DEMO-01's pinned adapter, eligibility, geographic validation, deterministic preview | Versioned provider transfer, model-output validation/fallback, signed generation receipts |
| Persistence | Existing owner-bound `AtelierSession` and JSONB preferences | Typed versioned reference-journey document, owner-filtered CRUD, row-lock revision conflicts, source rehydration |
| Operational Atelier/Catalog | UUID/FK, pricing, freshness and ownership contracts | Preserved; operational session lookup excludes the new reference document marker |
| Creative frontend | Cinematic homepage, entrance, native Atelier, fonts/tokens | Scoped account/My Journeys disclosure inside the reference workspace; original experience remains intact |

No new dependency, identity provider, database table, column or migration was necessary. No operational Destination UUID, price, supplier or Catalog record is manufactured.

## Customer identity and security boundary

`/api/customer` talks only to an explicitly configured loopback API. Before customer operations it verifies a task-owned attestation challenge through `/demo-planning/runtime`; that endpoint checks development/test mode, exact loopback disposable target and matching database comment. New journey routes independently enforce that local target contract. A localhost URL alone is insufficient proof of a safe database.

The existing FastAPI registration/login/refresh/logout services remain authoritative. Browser-facing responses contain only profile/session state, never access/refresh tokens. The Next boundary stores both credentials in HttpOnly, SameSite Strict, `/api/customer` cookies. Secure is enabled for HTTPS/non-loopback hosts; the tested HTTP loopback development origin uses the explicit local exception. Passwords are submitted in request bodies, never URLs or browser storage. Credential fields reset on successful login and when their tree hides/unmounts.

All cookie-changing actions require the matching browser Origin and incoming Host; GET never rotates a refresh credential. Redis protection fails closed. New customer registration returns the same 202/body for backend-created and duplicate-email outcomes. The established internal registration API retains its 409 contract; this delivery does not expose that distinction through the customer boundary or authorize public deployment of the internal API.

Every journey operation still uses FastAPI's database-resolved principal and owner predicate. The expected-customer header is only a stale-tab guard: the Next boundary compares it with `/auth/me`, never treats it as authorization. Account-change broadcasts clear private drafts/lists; an account epoch rejects late responses after logout, account change or Activity cleanup. Anonymous drafts survive login but are attached only after the user checks confirmation naming the current account. Stored private drafts are cleared on logout/account change. No authentication token enters localStorage, sessionStorage or React state.

Existing access-JWT lifetime/revocation policy is unchanged: logout revokes the current refresh session and removes both browser cookies. This does not introduce a new global immediate-JWT-revocation system.

## Persistent journey contract and local database evidence

The existing `adora.atelier_sessions` row supplies UUID ID, `user_id` FK, timestamps and schema-required expiry. `preferences.contract = demo02-reference-journey-v1` identifies the document containing title, revision, typed request, ID/day proposal, generation mode and exact source-manifest hash. Rows keep `destination_id` and `active_itinerary_id` null: these are source-reference drafts, not operational itineraries. The existing required session expiry is populated at one year; no automatic deletion or production retention guarantee is introduced.

The API supports create/list/read/update/delete. Every lookup filters both owner and contract marker; other accounts receive 404. Updates take a row lock and compare the optimistic revision, returning 409 for stale writes. Lists currently return the latest 50 owned drafts; pagination is a later scale concern. Operational Atelier endpoints reject these reference documents, preventing the two state machines from overwriting each other.

Saving requires explicit confirmation and a one-hour HMAC generation receipt bound to request, proposal, mode, manifest and contract. It is a provenance proof, not a login/session credential. The server rejects modified IDs, false AI labels, altered snapshots and invalid constraints, then validates source grounding again. Only preferences/IDs/metadata are stored, not entire source datasets, imagery or operational facts. Reopening resolves current pinned source objects; a missing/older snapshot returns `stale_or_unavailable` with no fabricated result. Reading a saved AI-mode document does not invoke AI again.

Disposable runtime, independently created for this task:

- Containers `adora-demo02-local-pg` and `adora-demo02-local-redis`, task-labelled, from retained images; ports **127.0.0.1:55442** and **127.0.0.1:56389**.
- Database `adora_pe01_demo02_20261127`; fresh credentials and attestation matching its database comment. No forwarded/cloud target or owner database was adopted.
- Actual PostgreSQL **17.5**, PostGIS **3.5.2**, Redis image `7.4-alpine`.
- Canonical `base → 0001_adora → 0002_atelier` applied only to that fresh local target. No new migration and no cloud migration.
- Alembic current/check and final schema audit pass: **30 tables, 272 columns, eight critical composite FKs and ten critical indexes**, revision `0002_atelier`.

Physical PostgreSQL persistence was verified by API tests and browser save → logout → login → reopen. Test users are synthetic `example.com` accounts. Test configuration/credentials remain outside Git. Docker Desktop was started through its installed supported workflow; unrelated containers/data were not altered or deleted.

## Grounded AI contract and actual provider status

`preferences → eligible references → approved metadata projection → bounded provider proposal → strict schema → source/constraint validation → reference result`.

`demo02-reference-plan-v1` is separate from operational `ModelPlan`. The provider-facing schema admits only namespaced OSM IDs, area, topics and WGS84 coordinates, plus bounded days/pace/distance. At most 48 candidates are selected deterministically with balanced area traversal. No names, source prose/HTML, provider-specific fields, user notes, email, account identity or credentials are transmitted in this contract. Output is only ID/day assignments, maximum 28 stops. Prices/hours/availability and freeform transactional claims are not part of the schema.

The existing `GeminiProvider` handles the new operation, retaining timeout, 2048 output-token limit, temperature zero, no-retry transport and error sanitization. Existing extract/operational plan/repair schemas and synthetic-only guard remain unchanged. The new real-reference operation separately requires development/test mode, explicit opt-in and a checksum-pinned, expiring, owner-reviewed external transmission approval bound to the exact source manifest/field projection. Durable exclusive pre-call reservations permit at most three calls for that approval identity; missing/corrupt/exhausted authorization fails closed. Historical live-call ledgers are untouched. Synthetic reservation tests are not actual model requests.

The configured development key and both model settings are present; installed `google-genai` is **1.75.0**. Recorded source registries authorize internal assessment but do not establish external Gemini transmission permission. No actual approval artifact was fabricated. Therefore live requests **0**, authorized conditional budget unused **3**. Authentication, entitlement, latency, token usage and real-model reference-schema compatibility are **not measured** in this phase.

The real SDK serialization path is exercised with HTTPX MockTransport. Successful mocked proposals use real eligible IDs for all three clusters. Unknown IDs, duplicates, malformed/monetary output, timeout and source-content injection produce verified deterministic fallback. A successful mock is not live inference. HTTP output labels `live-ai` only after validated provider return; otherwise it remains `deterministic-preview` with provider status. Reopening a saved result preserves its original mode without a new inference claim.

## Source preservation and factual limits

Unchanged accepted pilot: **1,141 source records / 1,139 curated entities**, 407 eligible activity references (404 original R1 and three identity-only R2), zero R3. The engineering-only B02B records are not used. Both accepted batch replays are identical. All **11 policy byte hashes**, **31 retained inputs** and both batches' output inventories match authoritative manifests. No source registry, accepted report, canonical migration, source-policy byte or historical batch was rewritten.

Final-v2 manifest SHA-256: `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`. Parent manifest: `96c2d4c1a7ca1c373ad99634e2216b326925fc776749b0a3d63fc51de8090a94`.

References retain source IDs, member/provider lineage, snapshots, licenses and field-scoped verification. Unknown prices, hours and availability remain null; visit durations are planning estimates, geodesic distances are not road times, representative points are not entrances. No R3/operating-status or supplier-availability claim is inferred. Public/commercial mixed-source publication remains uncleared and disabled.

## Acceptance results

| Verification | Observed result |
|---|---|
| API acceptance: `test_demo02`, `test_demo_planning`, `test_identity_integration`, `test_atelier_api`, `test_atelier_provider`, `test_atelier_domain`, `test_gemini_serialization`, `test_gemini_r2` | **356 passed**, zero failures/skips; includes 12 new DEMO-02 cases |
| `test_security_primitives`, `test_rate_limit`, `test_authorization` | **12 passed**, zero failures/skips |
| Python Ruff + format, changed Python paths | PASS; 14 files formatted |
| Strict mypy: `app tests/test_demo02.py` | PASS; 77 source files |
| Generated OpenAPI types + API-client build | PASS; authoritative DTOs, no dependency changes |
| Web tests | **60 passed**, zero failures/skips, including two new customer-boundary tests |
| Web TypeScript / ESLint | PASS; only 16 inherited image warnings in unchanged creative-lab files |
| Production build | PASS; Next.js 16.4.6, 24 generated page entries |
| New `verify_demo02.mjs` | **26 assertions passed**, real browser/API/PostgreSQL/session flow; no uncaught browser exceptions |
| Unchanged `verify_demo01.mjs` | **25 assertions passed**, all three source-backed clusters |
| Unchanged CXP integration suite | Exit 0; six cinematic entry points, history/focus/scroll, no-JS fallback, reduced motion and mobile/desktop invariants preserved |
| Travel-data focused suite | **112 passed**, zero failures/skips |
| DATA-01A / DATA-01B-01 replay | Both `replay_identical` |
| Final Alembic check / schema audit | PASS, no new upgrade operations; unchanged 30-table/272-column schema |

Customer E2E verifies: anonymous Hanoi 3-day preview → preference change to two days; registration/login retaining unsaved draft; explicit attachment confirmation; save; HttpOnly/SameSite/path flags and no tokens in JSON; access-cookie loss with refresh restoration; logout/returning login/reopen; four-day regeneration and revision 2 update; second account's empty list and 404 read/update/delete; CSRF rejection; wrong expected-account rejection; account-change cache clearing and rejection of a delayed old-account response; simulated lost session requiring login; confirmed deletion; six widths 360/390/768/1024/1440/1920. Real JWT expiry is separately tested by the inherited security unit tests; the browser session-loss test does not claim a wall-clock expiry wait.

Three-cluster E2E retains Hanoi nine references, Da Lat six nature references and Da Nang–Hoi An nine geographically separated references. F/G model/failure scenarios are offline SDK/mock tests with real eligible source IDs, not live AI. Visual evidence was inspected at desktop/mobile; physical devices and screen-reader sessions were not performed. New UI uses native controls and existing type/palette; React best-practices and authentication integration guidance were consulted without adding another auth framework.

Initial failures remain external: the test CORS fixture omitted the inherited localhost origin; a security-default test inherited a deliberately strong process JWT instead of its expected default; both were corrected through isolated test configuration without weakening assertions. Initial browser helper/closed-disclosure errors were corrected. Direct Uvicorn initially used Windows Proactor, correctly failing the local DB proof; the existing `scripts/run_server.py` SelectorEventLoop launcher resolved it. No guard was bypassed.

## Evidence, running demo and limitations

Evidence root: `F:\Coding\Adora System Mega Project\adora-data-workspace\demo02-evidence`.
Key evidence: `api-acceptance.xml/.log`, `security-final.xml/.log`, local migration/audit logs, `final-runtime-proof.json`, `final-integrity-and-provider-gates.json`, `browser-final/results.json`, `three-clusters-final/browser-results.json`, `cxp-final/cxp04f_evidence_manifest.json` and external screenshots/recordings. Credentials/runtime configuration and native test data stay outside Git. Existing failure runs are preserved.

Local UI: `http://127.0.0.1:3116/ai-planner?mode=reference`. API: loopback port 8112 through `services/api/scripts/run_server.py`, using only the external isolated test environment. The web server requires process-scoped `ADORA_DEMO_API_BASE_URL=http://127.0.0.1:8112` and `ADORA_CUSTOMER_LOCAL_ATTESTATION` matching that environment's disposable token. Root `.env` is unchanged. No credential or raw database URI belongs in terminal output or this report. The task-owned containers remain available; destructive cleanup was not performed.

Known limits: local demo only; no live AI verification; no operational email/recovery, public source clearance, commercial inventory or production runtime deployment. Latest-50 journey listing is bounded and not a nationwide/customer-scale storage design. No physical-device/screen-reader certification is claimed. These are not represented as completed features.

## Exact Git inventory and closure

Only these 24 reviewed paths are authorized for the single local checkpoint:

```text
apps/web/src/app/api/customer/route.ts
apps/web/src/components/concierge/concierge-provider.tsx
apps/web/src/components/planner/customer-journeys.tsx
apps/web/src/components/planner/reference-planning-workspace.tsx
apps/web/src/components/planner/reference-planning.css
apps/web/src/lib/customer-contract.test.ts
apps/web/src/lib/customer-contract.ts
apps/web/src/lib/reference-planning.ts
apps/web/src/lib/reference-session.ts
packages/api-client/src/schema.d.ts
scripts/verify_demo02.mjs
services/api/app/api/router.py
services/api/app/core/config.py
services/api/app/modules/atelier/ai_provider.py
services/api/app/modules/atelier/provider_schema.py
services/api/app/modules/atelier/service.py
services/api/app/modules/demo_planning/journeys.py
services/api/app/modules/demo_planning/local_safety.py
services/api/app/modules/demo_planning/orchestration.py
services/api/app/modules/demo_planning/router.py
services/api/app/modules/demo_planning/schemas.py
services/api/app/modules/demo_planning/service.py
services/api/tests/test_demo02.py
docs/reports/ADORA_DEMO02_GROUNDED_AI_CUSTOMER_IDENTITY_REPORT.md
```

Conditional commit: `feat(demo): integrate grounded AI and customer journeys`, parent `55b983b5b8f58ae3092f98fa9d7cfc8097cde620`. Full resulting SHA and verified status are recorded in the final handoff/external `final-git-state.json`; a commit cannot embed its own hash. Staging must use only this allowlist, preserve reviewed bytes and pass whitespace/blob/integrity review.

Protected archive SHA-256: `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`. It remains unchanged, untracked and unstaged. Expected final status is only `?? docs/reports/assets/unrestricted-creative.zip`.

Production database accesses/writes/migrations **0**; live Gemini calls **0**; new travel-data acquisition **0**; R2/R3 promotions **0**; deployments, merge and push **0**. Authorized local PostgreSQL/Redis operations and synthetic registrations did occur. The next product blocker is documented, field-specific permission for the proposed bounded source transmission before live provider verification; public/production rollout remains a separate owner decision.
