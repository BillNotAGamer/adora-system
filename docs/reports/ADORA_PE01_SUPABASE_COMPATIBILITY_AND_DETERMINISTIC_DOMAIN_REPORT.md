# ADORA PE-01 — Supabase compatibility and deterministic domain foundation

Date: 2026-11-25 (Asia/Bangkok). Scope: local implementation, offline/static verification, and explicitly read-only cloud metadata probes.

## 1. Executive verdict

**PARTIALLY IMPLEMENTED AND VERIFIED — live migration verification blocked.**

Implemented the additive `0002_atelier` revision, six typed ORM mappings, provenance and ownership constraints, deterministic integer-VND pricing, a deterministic feasibility validator, a PostGIS measurement adapter, and fail-closed migration/test target checks. No frontend or existing HTTP contract changes were made.

Final supported local checks: **301 pytest tests passed, 29 skipped; Ruff passed; strict mypy passed for 63 source files.** Offline upgrade and downgrade SQL rendering passed. These results do not establish that PostgreSQL executed the migration successfully.

Two independent blockers remain:

1. No verified disposable PostgreSQL/PostGIS instance is available here. Docker's engine endpoint is unavailable; the installed native PostgreSQL 18 has no `share/extension/postgis.control`. No database was automatically provisioned or modified to bypass this limitation.
2. The immutable baseline explicitly excludes Supabase's existing `extensions` schema from its search path. Its unqualified `geography` declarations therefore require a separately reviewed compatibility solution before production application. The configured read-only Supabase connection also failed, so this agent could not independently verify remote metadata.

No Supabase DDL, DML, migration, seed, extension change, or production-data mutation was executed. No Gemini call, R2 upload, deployment, push, or merge occurred.

## 2. Starting Git state

| Reference | Verified value |
|---|---|
| Repository | `F:\Coding\Adora System Mega Project\adora-system` |
| Initial branch | `feature/adora-pe00-architecture-discovery` |
| Initial HEAD | `f9d6849198ccf4ccb46a8d8941e07a95daaf56e7` |
| Local main | `3a28b222345679445f878c182b265e0234f574e0` |
| Remote-tracking origin/main | `3a28b222345679445f878c182b265e0234f574e0` |
| Implementation branch | `feature/adora-pe01-deterministic-backend-foundation` |

Initial tracked tree was clean. The only untracked path was owner-owned `docs/reports/assets/unrestricted-creative.zip`. It was never staged, moved, deleted, overwritten, or used as an implementation input. The feature branch was created from PE-00 HEAD, retaining its ancestry without merging either phase into main. Only the active repository worktree exists; no experimental worktree or server was created.

Inspection used `git branch --show-current`, `git rev-parse HEAD main origin/main`, `git status --short -uall`, `git log`, `git worktree list`, and root `AGENTS.md`. No nested service instructions were found. No global Git configuration changed.

## 3. PE-00 dependencies and owner overrides

Reviewed the PE-00 discovery report, system architecture, data/API contracts, AI orchestration/security document, and MVP roadmap on their existing documentation branch. They remain unchanged historical inputs.

Current owner decisions supersede older infrastructure or dataset assumptions:

| Boundary | Current direction |
|---|---|
| Web / API hosting | Vercel / Northflank; no deployment changes |
| Cloud relational/spatial store | Supabase PostgreSQL/PostGIS |
| Future model provider | Google Gemini; Free Tier only for suitable future synthetic, non-sensitive development; zero calls in PE-01 |
| Future media | Cloudflare R2; no uploads |
| Cloud Redis | Not provisioned; existing authentication still depends on Redis and fails closed without it |
| Travel knowledge | Separate future dataset workstream; no official dataset collected/imported here |
| Product scope | Multi-destination, with existing partner, inventory, booking and payment models retained |

This checkpoint supplies internal domain contracts and persistence mappings, not new public Atelier endpoints or frontend integration.

## 4. Actual environment configuration

`services/api/app/core/config.py` already explicitly loads absolute paths for root `.env`, then `services/api/.env`, with UTF-8 encoding. The service file has later-file precedence; process environment overrides dotenv values. `DATABASE_URL`/`ADORA_DATABASE_URL` are aliases for application settings. The loader already ignores extra dotenv keys; its validation was not relaxed.

`git check-ignore .env` returned `.env`; `git ls-files .env` returned no tracked path. Owner `.env` was read for configuration metadata only and not edited. The configured ordinary database URL is loopback PostgreSQL/Psycopg. Its credentials and connection string are intentionally omitted.

Before this change, Alembic obtained its override from the process environment and otherwise retained its INI setting. It now obtains the ordinary local URL from the same `get_settings()` loader, then applies the local target guard. Percent signs are escaped when copying the URL into Alembic ConfigParser.

`SUPABASE_DATABASE_URL` is **not** a Settings database fallback. Only `scripts/supabase_readonly_preflight.py` explicitly reads that variable, first from the process and then root `.env`. It never imports the migration runner. The root example adds blank cloud/preflight and disposable-token entries, not owner credentials.

For live migration/test commands, the attestation token must be in the process environment. A token stored only in dotenv does not grant migration access. Ordinary app development can retain its existing local database; migration commands now require an explicitly attested disposable PE-01 target.

Installed local runtime/dependencies were inspected without upgrades:

| Component | Installed |
|---|---|
| Python / environment | 3.12.3, `services/api/.venv` |
| FastAPI | 0.162.0 |
| SQLAlchemy / GeoAlchemy2 | 2.0.55 / 0.20.0 |
| Psycopg / Alembic | 3.3.6 / 1.20.1 |
| Pydantic / Pydantic Settings | 2.14.2 / 2.16.2 |
| Pytest / Ruff / mypy | 8.4.2 / 0.17.3 / 1.20.2 |

No dependencies or lockfiles changed; no dependency installation was needed. Frozen JavaScript installation was not rerun for this backend-only change.

## 5. PostgreSQL/PostGIS compatibility analysis

The owner's SQL Editor observations are PostgreSQL **17.12**, PostGIS **3.3.7**, installed in **extensions**, with `extensions.geography` available. These remain owner-supplied observations, not results independently reproduced by this agent.

Static inspection found UUID defaults, JSONB, TIMESTAMPTZ, checks, foreign keys, partial/GiST indexes and generated multiplication columns. No inspected construct was identified as requiring PostgreSQL 18 or PostGIS 3.6. This is a static assessment, not PostgreSQL 17 execution proof. `ST_Distance` on geography returns geodesic meters; it is not road routing. [PostGIS reference](https://postgis.net/docs/ST_Distance.html)

Application connections now scope the search path to `pg_catalog,public,extensions`; business ORM tables remain explicitly qualified as `adora.*`. This makes extension type/function resolution deterministic when privileges permit. It changes no cloud role/database setting and exposes no business schema through Supabase Data API. The runtime strategy is implemented but not verified against a live `extensions` installation. It assumes trusted administrators control extension/public schema contents and the runtime role has necessary USAGE privileges.

Prefer a persistent direct connection where the deployed network supports it, or shared **Session pooler, port 5432**, for an IPv4-only environment. Session mode supports prepared statements. Transaction pooling on 6543 has session-state/prepared-statement limitations and is rejected by the PE-01 preflight; it is not a migration target. Northflank reachability must be tested independently of Windows reachability. No production pool settings were changed. [Supabase connection documentation](https://supabase.com/docs/guides/database/connecting-to-postgres)

The official Docker PostGIS repository was inspected for supported version combinations. Exact PostgreSQL 17.12/PostGIS 3.3.7 parity was not established, and no unverified `17-3.3.7` image tag was invented or pulled. Existing Compose/CI retain their PostgreSQL 18/PostGIS 3.6 image declaration; this is not a Supabase parity claim. Docker cannot execute here. [Official image project](https://github.com/postgis/docker-postgis)

## 6. Supabase read-only connectivity result

Sanitized configured metadata: **Session mode, port 5432, Psycopg 3**. Credentials, host/project identifier, URL and URL query details are not recorded.

Three bounded connection attempts were made while distinguishing sandbox/network and startup-parameter handling. They failed with `OperationalError`, sanitized category `connection_failure`. No server-version, extension, namespace, privilege or search-path result was obtained. There is insufficient evidence to attribute this specifically to authentication, IPv6, firewall, or pooling configuration. Repeating the same failed connection was stopped.

The committed preflight enforces a Supabase hostname suffix and port 5432, TLS `require`, connect timeout 5 seconds, explicit read-only connection/transaction state, statement timeout 5 seconds, lock timeout 2 seconds, SELECT-only metadata inspection, then rollback. It does not accept a general migration target. Error text is discarded; only safe error class/category is returned. TLS encryption is requested; this code does not claim certificate hostname verification equivalent to a configured `verify-full` trust store.

Mock-only tests verify port rejection, the read-only statement sequence and rollback, bounded options, and removal of secret-bearing exception text. Mock success is not remote connectivity evidence. The final read-only command is:

```powershell
services/api/.venv/Scripts/python.exe services/api/scripts/supabase_readonly_preflight.py
```

Remote compatibility status: **BLOCKED / CONNECTIVITY NOT VERIFIED**. No remote write was attempted.

## 7. Immutable `0001` baseline findings

Both original artifacts are unchanged in Git:

| Artifact | Blob at initial HEAD and implementation HEAD |
|---|---|
| `infrastructure/db/sql/0001_adora_baseline.sql` | `8375d6e32062bbfbef5f1d47ed197e897127849d` |
| `services/api/alembic/versions/0001_adora_baseline.py` | `119c9d15516ee6170290341226a746d02144ceba` |

The SQL starts by requesting PostGIS in `public`, then sets `search_path TO adora, public`. Its spatial columns use unqualified `geography`. When PostGIS already exists in `extensions`, `CREATE EXTENSION IF NOT EXISTS ... WITH SCHEMA public` does not relocate that existing installation. The later baseline search path omits `extensions`, so resolving the spatial type is a concrete compatibility risk/blocker. A connection-startup search path cannot correct a later explicit SET. Revision `0002` cannot repair a failure before `0001` completes.

No extension was moved, recreated, upgraded, or aliased into public. No `alembic stamp`, baseline edit, global role setting, or competing baseline was used.

Recommended separate review: preserve the original artifact and define a narrowly scoped, versioned baseline execution adapter with an explicit, documented spatial-qualification/search-path transformation and original-artifact checksum verification. Validate the complete bootstrap on a disposable PostgreSQL 17/PostGIS-in-extensions replica before considering a separately authorized deployment. Such an adapter is proposed only; it was not implemented or executed here. Ownership, migration history and deployment policy for that adapter require approval.

Alembic version bookkeeping is explicitly `public.alembic_version`; the live schema audit now queries that exact namespace. All application business tables remain `adora`-qualified.

## 8. `0002` migration design and implementation

Revision file: `services/api/alembic/versions/0002_atelier_and_provenance.py`.

Versioned SQL: `infrastructure/db/sql/0002_atelier_and_provenance.sql`.

Chain: **base → 0001_adora → 0002_atelier (head)**. The migration reads a fixed SQL artifact, not whichever ORM models happen to exist in a future checkout. It executes the SQL as a batch to preserve PL/pgSQL bodies. Actual Psycopg execution of that batch is pending a disposable database.

| Structure | Additive change and rationale |
|---|---|
| `data_sources` | UUID source registry, declared source type, optional licensing/attribution |
| `place_provenance` | Place/source FKs, source-specific record uniqueness, authenticity tier, freshness/confidence, explicit commercial status |
| `pricing_profiles` | Destination/tier/version uniqueness, nullable integer-VND rates, capacities, bounded basis-point buffer, effective time, provenance/disclaimer |
| `atelier_sessions` | Authenticated owner XOR non-null hashed guest token, expiry, preferences object, phase, destination reference, owner-bound active itinerary |
| `atelier_messages` | Session/sequence uniqueness, optional request-key uniqueness for future idempotent append, role/content/provenance checks |
| `itinerary_revisions` | Immutable JSON-object snapshot, session/revision uniqueness, optional owner-bound saved itinerary association |
| Existing `place_media` | Nullable license, attribution, source URL, Vietnamese alt text; no invented backfill |
| Existing `itineraries` | Nullable traveler/tier/pace facts; revision counter defaults to zero; owner composite uniqueness supports new FKs |
| Existing `ai_generation_logs` | Nullable session/owner FK, prompt version, token counts and estimated USD-micro usage cost; no model execution |

Append-only BEFORE UPDATE/DELETE triggers protect revisions and pricing profile versions. They do not replace privileges, application authorization or a future retention policy. An operator with sufficient privileges can disable triggers; this is not tamper-proof storage.

Original saved itineraries continue to require their existing user ownership. Guests retain session snapshots, not anonymous rows in the existing authenticated itinerary table. Composite FKs prevent mismatched authenticated session/itinerary ownership when bound. Unknown legacy traveler counts and pricing facts remain NULL; zero current revisions does not fabricate a prior revision.

Downgrade removes only PE-01 additions in dependency order, including triggers through table removal and the shared trigger function. It necessarily discards PE-01 data and is restricted to an attested disposable target. It stops at `0001`; the original baseline remains forward-only. No booking, inventory, payment, voucher or commercial table was replaced or altered.

## 9. ORM additions and schema audit

`app/domain/models/atelier.py` supplies six SQLAlchemy 2 typed mappings, registered through the existing model package and single Base. Existing catalog/itinerary mappings receive only matching additions. `configure_mappers()` succeeds; metadata contains **30 tables (24 preserved + 6)**.

The live audit expects head `0002_atelier` and checks existing baseline spatial/computed/partial-index invariants plus critical new composite owner FKs, new table unique keys, named checks, explicit index columns and enabled append-only triggers. It checks all mapped column names, type families, generated/default presence and nullability as before.

Inspection limitations: reflected CHECK expressions are not semantically canonicalized; named-check presence alone does not prove expression equivalence. Default presence/type-family checks do not prove every default expression or numeric precision is identical. The new static artifact test compares each new table's columns/compiled clauses to versioned SQL; it is not a substitute for execution/reflection. Trigger inspection verifies enabled BEFORE UPDATE/DELETE definitions pointing to the intended function, not an exhaustive audit of arbitrary function tampering. **No zero-drift claim is made.**

## 10. Multi-destination domain guarantees

Destination identity is always UUID-based. Pricing is selected explicitly by destination, tier and immutable version; mismatches are rejected. Candidate places must match the requested destination. No city slug, fixed real-world coordinate, provider price or city-specific allowlist is embedded in domain code.

The passing pure test exercises two synthetic destination IDs, different coordinate specimens/injected geodesic distances, and different rate policies. Their totals differ and both pass the same feasibility rules. This proves destination-agnostic domain behavior with injected measurements, not actual spatial SQL execution.

A separate, currently skipped PostGIS test inserts two synthetic destinations at different latitudes, measures their actual geography distance through the adapter, checks destination-specific pricing versions and attempts prohibited version mutation. The initial proposal contract is single-destination; future multi-city journeys can extend it and session/revision content without deleting existing catalog/commercial structures.

## 11. Deterministic VND pricing engine

Implementation: `services/api/app/modules/atelier/pricing.py`.

Strict, frozen Pydantic contracts reject extra fields and invalid scalar types. Supported initial bounds: 1–12 travelers, 1–7 days, lean/balanced/curated tiers, nonnegative integer VND values capped at `10**15` and bounded aggregate totals. No binary floating-point money is used.

Rules:

1. Nights = days − 1; rooms = ceil(travelers / room capacity).
2. Accommodation = nights × rooms × per-room nightly rate.
3. Vehicles = ceil(travelers / vehicle capacity); transport = days × vehicles × illustrative daily vehicle rate.
4. Food and default activities scale per person/day. Explicit attraction-cost tuples override the activity assumption.
5. Buffer uses basis points and rounds upward to one VND. Per-person total rounds upward to one VND, so its multiplication may slightly exceed group total.
6. An explicit zero is free; a missing rate/cost remains unknown. Incomplete categories produce no confirmed total/per-person figure; buffer also remains unknown. Known subtotal is separately retained.
7. Complete totals equal the sum of all cost items; every result carries destination/group/duration/tier/profile version, assumptions, provenance and an illustrative-price disclaimer.

Frontend prototype compatibility differences are deliberate and not silently synchronized: the prototype forces at least one night, rounds its buffer to 10,000 VND and rounds per-person values differently. Backend reference profiles are injected instead of hardcoded frontend rates. The frontend remains unchanged and must not be wired to this engine without a later contract/adaptation review.

No hotel/provider call, live partner rate, availability claim or actual billing is implemented. Pricing profile versions are append-only in the proposed database, while pure pricing functions remain independently testable.

## 12. Deterministic feasibility validator

Implementation: `services/api/app/modules/atelier/validator.py`; database spatial adapter: `spatial.py`.

Inputs are an itinerary proposal, a **trusted server-selected** active candidate map, an independently calculated pricing result, and injected spatial legs. A future model must not be allowed to define its own candidate facts, reference prices or trusted road-routing labels.

Explicit rules check candidate grounding/activity, destination membership, requested day coverage, ordering/overlaps, visit duration, repeats, daily density by pace, known venue windows, group capacity, slow-pace intensity, confirmed place exclusions and accessibility. Unknown hours yield a warning; unknown access is blocking when accessibility is explicitly required. Overnight opening windows are not modeled; ingestion must normalize them or mark them unknown.

Adjacent same-day legs accumulate geodesic distance against a bounded span policy. Missing measurements are explicit uncertainty warnings. Estimated transfer times are distinguished from verified road measurements; a too-short estimated gap warns, a too-short verified gap blocks. This module calls no routing provider and derives no fake taxi time.

Pricing destination, group and duration must match the proposal. An explicit budget is binding; unknown totals cannot confirm that budget and excessive totals fail it. Without an explicit budget, incomplete costs still produce an uncertainty warning.

Output includes validity plus structured code, severity, related day/place, explanation and corrective action. Warnings mean uncertainty remains, not a guarantee of real-world feasibility. This forms a bounded future repair input; no repair/model invocation exists.

## 13. Synthetic fixture policy

New specimens are labelled `TEST ONLY — SYNTHETIC DATA` or `TEST ONLY`. They use generated/test UUIDs, imaginary coordinates and illustrative small integer rates. No actual tourism dataset, verified place provenance, hotel listing, transport timetable, photograph collection or R2 import was produced.

Pure tests never connect to a database. New database specimens live only inside rollback fixtures after target attestation. Existing earlier catalog demo-seed code was preserved and not invoked. Its presence is not evidence of an approved production dataset.

## 14. Test matrix and actual outcomes

All Python quality commands below were run with the project virtual environment. For offline tests, explicit process overrides selected a non-service test endpoint:

```powershell
# From services/api; public TEST placeholders, not owner credentials.
$env:DATABASE_URL='postgresql+psycopg://test:example@127.0.0.1:16549/adora_pe01_test'
$env:REDIS_URL='redis://127.0.0.1:16550/15'
$env:ADORA_ENVIRONMENT='test'
# No ADORA_DISPOSABLE_TOKEN was supplied, so database-writing tests cannot run.
.venv/Scripts/python.exe -m ruff check app tests scripts
.venv/Scripts/python.exe -m mypy app scripts/supabase_readonly_preflight.py scripts/attest_ci_database.py
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m alembic history
.venv/Scripts/python.exe -m alembic upgrade head --sql
.venv/Scripts/python.exe -m alembic downgrade 0002_atelier:0001_adora --sql
.venv/Scripts/python.exe -m compileall -q alembic
```

| Check | Actual result |
|---|---|
| Ruff app/tests/scripts | PASS, all checks passed |
| Strict mypy app + two new scripts | PASS, 63 source files |
| Final pytest | PASS for executed tests: **301 passed, 29 skipped in 2.79s** |
| New domain module tests | 269 passed; includes 252 traveler/day/tier cases and focused pricing/validator cases |
| Target guards/static migration tests | 9 passed |
| Mock read-only cloud tests | 4 passed; no cloud access |
| Health, mocked readiness, HTTP OpenAPI | 3 passed independently of DB fixtures; mocked readiness is not live readiness |
| Remaining existing non-DB tests | 16 passed, including identity/security/rate-limit fail-closed checks |
| New Atelier PostgreSQL tests | 5 skipped, attested database unavailable |
| Other DB integration/regression tests | 24 skipped; includes real auth, catalog, partner, spatial and reflected schema tests |
| Alembic history | PASS: one head `0002_atelier`, correct parent `0001_adora` |
| Offline upgrade/downgrade rendering | PASS; SQL generation only, no connection/application |
| Python syntax compilation | PASS for migration files and modified DB smoke script |
| ORM configuration | PASS, 30 tables |
| OpenAPI equality | PASS, `app.openapi()` equals committed `services/api/openapi.json`; 28 paths, public destination route registered |
| Live upgrade / downgrade / re-upgrade / current | BLOCKED, no attested disposable PostGIS |
| `db:audit` / Alembic live `check` / DB smoke | BLOCKED, not executed against a live DB |
| Supabase metadata | BLOCKED, connection failed |
| GitHub-hosted CI | NOT EXECUTED; local results do not certify hosted CI |
| Frontend builds/browser checks | NOT RERUN; frontend/packages/assets unchanged |

The first broad pytest attempt exposed legacy tests that opened their own sessions outside the rollback fixture and waited on unavailable infrastructure. That owned test process was interrupted. Added an autouse attestation guard for those existing integration modules; subsequent complete runs terminated normally. Earlier Ruff/mypy diagnostics from implementation were corrected, not ignored.

Offline artifacts and full test logs remain outside the repository under `F:\Coding\Adora System Mega Project\`: `pe01-upgrade-offline.sql`, `pe01-downgrade-offline.sql`, `pe01-final-tests.log`, and earlier `pe01-*.log`. No credential URLs appear in these generated SQL/test summaries. No raw cloud traceback was retained in tracked evidence.

CI consistency repair is limited to existing ephemeral PostgreSQL service jobs: use `adora_pe01_ci`, loopback URL, explicit job-owned database comment attestation, then existing checks plus schema audit and local downgrade/re-upgrade. No new service/provider/dependency is introduced. `attest_ci_database.py` refuses normal local execution; it requires GitHub Actions and the exact declared CI service target, adds a fresh token to `GITHUB_ENV` without printing it, and does not create a database. **It was not executed here and must never be repurposed for cloud provisioning.** DB smoke expected count changes from 24 to 30 and it now attests before fixture writes. Hosted job success remains unknown.

## 15. Database safety evidence and follow-up procedure

Migration target checks require **all** of: Psycopg URL driver; literal `127.0.0.1` or `::1`; PE-01 database-name prefix; no URL query overrides; process token of 32–64 lowercase hex characters; matching database-level comment `adora-pe01-disposable:<token>`. The comment is read before Alembic starts DDL. Missing/mismatched attestation fails closed. Local migration connection/statement/lock timeouts are 3 seconds/30 seconds/3 seconds.

Loopback and a database name alone are not treated as sufficient isolation. No local database/comment/token was created in this session. Manual operators must first independently verify that the local process/container is their disposable instance, not a proxy/tunnel to another environment; only then may they prepare a fresh target/comment. A determined operator could misuse a loopback tunnel and deliberately copied marker; this guard is not a proof against malicious configuration. Local fixtures and legacy direct-session tests both gate writes; DB smoke also gates writes. Existing unrelated application/seed commands were not globally redesigned.

After an owner-approved disposable PostGIS target is independently established and marked, the following are **pending commands**, not executed results. Set DATABASE_URL only to that verified local target, ADORA_ENVIRONMENT to test, matching process token and isolated local Redis, then from `services/api` run:

```powershell
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m alembic current
.venv/Scripts/python.exe -m alembic check
.venv/Scripts/python.exe scripts/audit_schema.py
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m alembic downgrade 0001_adora
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe scripts/audit_schema.py
# From repository root, using the same verified local process environment:
services/api/.venv/Scripts/python.exe tests/db/smoke_test.py
```

Never substitute SUPABASE_DATABASE_URL into these commands. Do not downgrade `0001` or use an existing database with unknown data. The same tests need a separate disposable PG17/PostGIS-in-extensions compatibility fixture after baseline-adapter review.

Before the implementation commit, explicit staged-path review and `git diff --cached --check` passed. An in-memory comparison of staged content against non-placeholder configured owner credential values/password found no matches; values were never printed. This scoped check is not a full historical secret audit. No `.env`, ZIP, frontend file, dependency lockfile or generated client was staged.

## 16. Known limitations

- Live migration, rollback, constraint enforcement, PostGIS SQL, server-cache/search-path behavior and ORM drift checks are unverified; five new integration tests are present but skipped.
- Supabase connectivity and immutable-baseline spatial compatibility are unresolved. No production deployment is authorized by this report.
- CI changes are reviewed locally, not proven by a hosted run. Existing CI remains PG18/PostGIS3.6, not an exact cloud-version replica.
- No HTTP Atelier service, persisted conversation workflow, ownership middleware for new endpoints, guest credential issuance, retention worker, repository transaction orchestration or live AI is implemented.
- Snapshot JSON is append-only at the table boundary but its future full application envelope/schema is not enforced by a model provider or public API here. Current revision pointers/counters need explicit transactional service ownership later.
- Pricing and validator contracts are trusted internal inputs; future orchestration must not accept model-generated prices/grounding/routing confidence as trusted facts.
- Daily capacity thresholds and geodesic span are explicit initial policies, not empirically verified destination transport knowledge. Unknown measurements/hours remain warnings; the result does not guarantee trip feasibility.
- RLS, least-privilege cloud roles, production certificate verification, audit retention, guest-token lifecycle/rate limits and deployment migrations remain separately reviewed work. No public Supabase schema exposure was added.
- Existing authenticated baseline itinerary ownership is retained; guest-to-user claiming and multi-city journey policies remain future contracts.

## 17. Exact changed files

Implementation commit contains only these 28 files:

```text
.env.example
.github/workflows/ci.yml
infrastructure/db/sql/0002_atelier_and_provenance.sql
services/api/alembic.ini
services/api/alembic/env.py
services/api/alembic/versions/0002_atelier_and_provenance.py
services/api/app/domain/models/__init__.py
services/api/app/domain/models/atelier.py
services/api/app/domain/models/base.py
services/api/app/domain/models/catalog.py
services/api/app/domain/models/itinerary.py
services/api/app/infrastructure/database.py
services/api/app/infrastructure/database_safety.py
services/api/app/infrastructure/schema_audit.py
services/api/app/modules/atelier/__init__.py
services/api/app/modules/atelier/pricing.py
services/api/app/modules/atelier/spatial.py
services/api/app/modules/atelier/validator.py
services/api/scripts/attest_ci_database.py
services/api/scripts/supabase_readonly_preflight.py
services/api/tests/conftest.py
services/api/tests/test_atelier_database.py
services/api/tests/test_atelier_domain.py
services/api/tests/test_cloud_preflight.py
services/api/tests/test_database_safety.py
services/api/tests/test_orm_foundation.py
services/api/tests/test_system_endpoints.py
tests/db/smoke_test.py
```

The separate documentation commit adds this report only. No `apps/`, `packages/`, canonical 0001, historical report, original motion collector/baseline, requirements manifest/lock or pnpm lockfile changed.

## 18. Full implementation commit SHA

**`ef1704a740312c7b3c019ae7b43288f6744b4fed`**

Subject: `feat(api): establish deterministic atelier domain foundation`.

This records implemented code and tests, not a claim that live migration gates passed. Its parent is the accepted PE-00 documentation checkpoint. This report is committed separately, without amending implementation/history.

## 19. Final branch, HEAD and status

Branch: `feature/adora-pe01-deterministic-backend-foundation`.

At the report's final pre-commit inspection, HEAD is the implementation SHA above and only this report plus the protected archive are untracked. The final documentation commit will contain this report; its full actual HEAD is returned in the chat handoff and can be reproduced with `git rev-parse HEAD`. A commit cannot embed its own final SHA without changing that SHA, so no fabricated self-referential value is inserted here.

After the scoped report commit, intended and subsequently checked status is:

```text
?? docs/reports/assets/unrestricted-creative.zip
```

Local main and origin/main remain `3a28b222345679445f878c182b265e0234f574e0`. No push, fetch-induced remote change, merge, global Git setting, history rewrite, background server or database provisioning was performed. The owner archive remains untouched and untracked; the entire working tree must not be described as clean.

## 20. Readiness for PE-02

The deterministic domain contracts and additive artifacts are ready for code review. **PE-01 completion and PE-02 live integration are blocked** until an isolated PostGIS environment executes upgrade → audit/tests → downgrade to 0001 → re-upgrade, including existing auth/catalog/spatial regression tests, and cloud baseline compatibility receives a reviewed resolution. A successful local PG18 run alone will not prove PG17/extensions compatibility.

Next checkpoint: establish the owner-approved disposable local PostGIS target, execute the pending gates and inspect any real SQL/reflection differences; then review a separately versioned baseline compatibility adapter and retry bounded read-only Supabase metadata checks after the connection issue is resolved. Keep the official multi-destination travel dataset in its separate workstream. No Gemini or public frontend integration should be claimed from this checkpoint.

**ADORA PE-01 — IMPLEMENTATION BLOCKED**
