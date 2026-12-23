# ADORA PE-01R — Database execution closure

Date: 2026-11-26, Asia/Bangkok.

**Gate A: PASS. Gate B: PASS within the explicitly tested PostgreSQL 17/extensions replica scope.** All three local PostgreSQL/PostGIS combinations completed migrations, regression tests, schema inspection and downgrade/re-upgrade. Actual Supabase connectivity remains unavailable; exact Supabase patch-version execution and production deployment are not claimed.

## 1. Starting Git state

- Branch: `feature/adora-pe01-deterministic-backend-foundation`.
- HEAD: `f68874074e775dfac4079c08817071ec4d016a1b` (PE-01 documentation).
- Existing implementation: `ef1704a740312c7b3c019ae7b43288f6744b4fed`.
- Local main and origin/main: `3a28b222345679445f878c182b265e0234f574e0`.
- Only initial untracked path: `docs/reports/assets/unrestricted-creative.zip`.

Read root AGENTS and the PE-01 report; checked branch, history, worktree, source, Compose, migration execution and configuration. No backend-subtree AGENTS exists. No new worktree, branch overwrite, fetch, global Git configuration, merge or push was needed.

## 2. Original blockers verified

The current Docker failure was sandbox access, not a stopped engine: normal `docker version` could not access the engine pipe/configuration and WSL inspection returned access denied. Authorized host-level inspection reached Docker Desktop's existing Linux engine without administrator configuration changes. No Docker/WSL repair or global installation was required.

On a fresh PG17 database with PostGIS already in `extensions`, unadapted `alembic upgrade 0001_adora` reproduced `UndefinedObject: type "geography" does not exist` at `destinations.center`. Transactional DDL rolled the failed bootstrap back. The same database then bootstrapped successfully through the controlled adapter below; it was not stamped or manually populated with canonical SQL.

## 3. Docker/PostGIS runtime findings

Observed Docker Desktop 4.52.0, Engine 29.0.1, Compose 2.40.3, Linux/amd64, WSL2 running. Existing native PostgreSQL occupied 5432; existing ADORA PostGIS/Redis containers occupied loopback 55432/6379. They were left untouched.

| Task runtime | Verified server | Extension namespace | Loopback host port |
|---|---|---|---|
| `postgis/postgis:18-3.6` | PostgreSQL 18.6 / PostGIS 3.6.4 | public | 16549 |
| `postgis/postgis:17-3.5` | PostgreSQL 17.5 / PostGIS 3.5.2 | extensions | 16551 |
| `postgis/postgis:17-3.4` | PostgreSQL 17.0 / PostGIS 3.4.3 | extensions | 16551, subsequent isolated run |
| `redis:7.4-alpine` | Dedicated Redis test service; real rate-limit integration passed | n/a | 16550 |

The PG17 tag was verified through the public Docker Hub manifest, not assumed from a guessed patch-specific tag. Docker Hub CDN transfers failed with EOF/connection resets, including an IPv4 client attempt. Google's reachable public registry cache supplied the layers; every compressed blob was checked against the original registry manifest's SHA-256 before loading the local image. No daemon/Windows DNS, proxy, WSL or global network setting changed.

An authenticated public-registry tag listing (public pull token, not owner credentials) showed PG17 tags for PostGIS 3.4, 3.5, 3.6 and 3.7, with no 17-3.3 entry. After the initial 3.5 run, the closest listed minor, **3.4**, was retrieved and tested independently through the full gates. This avoided describing 3.5 as the closest available version. Exact 3.3.7 parity was not invented.

## 4. Disposable database identity proof

| Container | Recorded full ID | Database |
|---|---|---|
| `adora-pe01r-20261126-pg18` | `9381d27981efcb3424b05b8d321252b02d62913a5b439d3b3a20fe806d69e27e` | `adora_pe01_r18` |
| `adora-pe01r-20261126-pg17` | `ef14b2d2b043237f2619e1517edbebeed5c320294d1af870c2e0fd0bff212986` | `adora_pe01_r17` |
| `adora-pe01r-20261126-redis` | `bce1ef9e4e776e82461278367ac048bbc60bde74f466b5bffb956fcb6edc9724` | Isolated Redis DB 15 |
| `adora-pe01r-20261126-pg17-34` | `6425971b4ed938549d992ff16f7d627ca337c73fa126660135312a8a61779da0` | Fresh `adora_pe01_r17`, subsequent run |
| `adora-pe01r-20261126-redis-34` | `36e08cd2a51d4f2d1075b5daf0b990815442f2df27beaad5671596aa950ea85a` | Fresh isolated Redis DB 15 |

Before database writes, the runtime driver verified exact container ID/name, task label `adora.pe01r=20261126`, image ID, 127.0.0.1-only port binding and absence of persistent mounts. Containers used task-owned tmpfs storage: `/var/lib/postgresql` for PG18, `/var/lib/postgresql/data` for PG17 and `/data` for Redis. No existing Docker volume was attached or deleted.

Fresh local credentials and a cryptographically generated attestation token were passed only through process-local settings. SQL checked the task database and local role identity, then set the matching database comment. Migration and test commands continued to use the committed name/loopback/token/comment guards. No guard was bypassed. The PG17 test database was explicitly created from `template0` inside its new container, and PostGIS was installed directly into its fresh `extensions` schema; no existing extension was relocated.

Task image IDs: PG18 `sha256:4a43e3c3e5d55b9208240fc71db543b79c638766280c625a425bd0a2390989c4`; PG17 `sha256:9d61e49759d65b758b3675d6d8939b29f5c2427faf52f9ef0fd4fddfcf211f84`. Recorded IDs identify this run, not immutable claims about future mutable image tags.

Closest-version PG17/3.4 image ID: `sha256:27eb3c7a111b05554613a38a404d8f9787bdce30f6d508b5445c37a17445c3ad`. It used newly generated credentials/token and fresh tmpfs storage after the initial task containers had been removed, rather than reusing their database contents.

## 5. Local migration results

All verified targets completed:

| Command/gate | PG18/3.6 public | PG17/3.5 extensions | PG17/3.4 extensions |
|---|---|---|---|
| Upgrade base → `0001_adora` | PASS, original runner | PASS, adapter after original failure | PASS, adapter |
| Upgrade `0001_adora` → `0002_atelier` | PASS | PASS | PASS |
| `alembic current` | Head | Head | Head |
| `alembic check` | No new operations | No new operations, types recognized | No new operations, types recognized |
| `scripts/audit_schema.py` | PASS | PASS | PASS |
| Downgrade `0002_atelier` → `0001_adora` | PASS | PASS | PASS |
| Re-upgrade to `0002_atelier` | PASS | PASS | PASS |
| Final schema audit | PASS | PASS | PASS |
| `tests/db/smoke_test.py` | PASS | PASS | PASS |

Downgrade never crossed the immutable baseline. No `create_all`, `stamp`, schema reconciliation migration or commercial-domain change was used. Actual batch execution of `0002`, including PL/pgSQL triggers, is now verified.

Commands ran from `services/api` using `.venv/Scripts/python.exe`, explicit ADORA_ENVIRONMENT=test, the attested local DATABASE_URL and isolated Redis. Core command sequence:

```powershell
.venv/Scripts/python.exe -m alembic upgrade 0001_adora
# PG17/extensions fresh bootstrap uses this instead of the preceding command:
.venv/Scripts/python.exe -m alembic -x baseline_compat=postgis_extensions_v1 upgrade 0001_adora
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m alembic current
.venv/Scripts/python.exe -m alembic check
.venv/Scripts/python.exe scripts/audit_schema.py
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m alembic downgrade 0001_adora
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe scripts/audit_schema.py
.venv/Scripts/python.exe ../../tests/db/smoke_test.py
```

The two alternative bootstrap commands are not to be run as duplicate schema imports. These commands require independently verified disposable local targets; they are not production instructions.

## 6. Previously skipped tests now executed

All 29 previously skipped database-dependent cases executed on all three targets, including real auth/refresh races, partner ownership, catalog constraints, rollback, PostGIS queries, schema reflection and the five new Atelier database tests. The existing tests' synthetic/demo fixture writes stayed inside disposable containers; no official tourism data collection or cloud import occurred.

## 7. Actual test results

| Run | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Initial PG18 execution | 329 | 1 | 0 |
| PG18 after exact stale-count correction | 330 | 0 | 0 |
| PG17 with adapter tests | 334 | 0 | 0 |
| Final PG17 including DNS regression tests | **337** | **0** | **0** |
| Final PG18 including all changes | **337** | **0** | **0** |
| Closest published PG17/PostGIS 3.4 replica | **337** | **0** | **0** |

Final timings: PG17/3.5 6.86s; PG18 7.15s; PG17/3.4 7.41s. These are 337 distinct cases per runtime; repeated runtime executions are not counted as distinct tests.

Final group counts: deterministic Atelier domain 269; Atelier database 5; authorization 2; baseline adapter 4; static catalog contract 2; catalog integration 3; cloud-preflight mocks 7; database safety 9; geospatial/seed 3; identity integration 10; ORM 7; rate limiting 1; security primitives 9; system endpoints 3.

The initial failure was a concrete stale test expectation: audit counted 272 columns and 8 critical composite FKs, while the test expected the old 198/4 values. Updated those exact expected values to 272/8. The audit itself and its assertions were not disabled or loosened. No pricing, validator, ORM or `0002` defect was found, and none was rewritten.

Final static gates: `python -m ruff check app tests scripts` PASS; strict `python -m mypy app scripts/supabase_readonly_preflight.py scripts/attest_ci_database.py` PASS across **64 source files**; migration syntax compilation PASS. No dependencies changed. Hosted GitHub Actions was not run or claimed to pass.

## 8. ORM and schema audit results

All three audits reported **30 business tables, 272 mapped columns, 8 critical composite foreign keys, 10 critical indexes, revision 0002_atelier**. Existing check/unique/computed/spatial invariants and new append-only trigger definitions passed inspection.

An initial PG17 Alembic check warned that `extensions.geography` was unrecognized, even though the application-engine schema audit passed. Fixed only Alembic's inspection connection search path to match the existing application strategy: `pg_catalog,public,extensions`. Repeated checks then recognized geography and reported no new upgrade operations, without suppressing warnings or type comparisons. Baseline execution still needs the separate adapter because its own SET overrides the startup path.

These checks retain the PE-01 audit's stated reflection limits: they do not prove arbitrary CHECK-function semantic equivalence or production privilege/RLS policy correctness.

## 9. Spatial SQL execution results

All three targets executed actual geography SQL: `ST_Distance` between synthetic points (0,0) and (0.01,0) returned **1113.19490793 meters**; `ST_DWithin(...,1200)` returned true. This is geodesic distance, not a driving-time estimate. All exposed the expected `adora.ix_places_location_gist` index.

The full geospatial tests exercised nearby filtering, bounded distances, GiST query behavior and synthetic points. Atelier tests executed different-latitude spatial measurements, pricing-version uniqueness, message idempotency, ownership constraints and immutable snapshot/profile behavior. Database smoke checks passed spatial lookup, inventory guard and quote ownership without persisting fixtures.

## 10. PG17/PostGIS compatibility findings

**Tested:** PostgreSQL 17.5 / PostGIS 3.5.2 and the closest published minor replica PostgreSQL 17.0 / PostGIS 3.4.3, both with PostGIS in `extensions`, actual baseline plus 0002 execution, ORM reflection, spatial queries, ownership/uniqueness and triggers, full regressions and rollback/re-upgrade.

**Owner-supplied cloud facts:** PostgreSQL 17.12 / PostGIS 3.3.7, production-sensitive Supabase project. Exact patch/version parity was not available in the retrieved verified image. No speculative `17-3.3.7` tag, extension upgrade or relocation was used.

The PG17 major-version/extensions-schema incompatibility now has a tested resolution. This is stronger than the previous PG18-only/static evidence, but it is not proof of running every operation on Supabase's exact version, managed roles, pooler or permission configuration. Those residual deployment checks remain explicit and separate from local acceptance.

## 11. Versioned baseline compatibility adapter

`app/infrastructure/baseline_compatibility.py`, profile **postgis_extensions_v1**, is explicitly selected through Alembic `-x baseline_compat=postgis_extensions_v1`.

Before intercepting SQL it requires the existing disposable-local target attestation, pre-existing PostGIS in `extensions`, and exact known SHA-256 values for both artifacts. Only Git checkout CRLF→LF normalization is permitted for hashing:

| Immutable artifact | Canonical SHA-256 |
|---|---|
| `infrastructure/db/sql/0001_adora_baseline.sql` | `b28d2c1877dc88adef6b04c1e424ef324308897ca5a1aba1b92c6254a7f56fe9` |
| `services/api/alembic/versions/0001_adora_baseline.py` | `6dd49c8b2f6d8d6ed0eff2f5acbb71de80135ca181482da3145d8afbbffc22b3` |

Exactly one execution-time substitution is allowed:

```sql
-- Original exact statement:
SET search_path TO adora, public
-- Adapter statement:
SET search_path TO adora, public, extensions
```

No substring replacement, regex SQL rewriting, business DDL change or extension manipulation is performed. The original `CREATE EXTENSION IF NOT EXISTS` encounters the pre-existing local extension and leaves it in place; final metadata confirms `extensions`. Original constraints, relationships, indexes and migration revision semantics remain intact.

The adapter is fresh-bootstrap-only; offline use, unknown profiles, wrong namespace, changed artifact checksums, absent target statement or duplicate target execution fail closed. The temporary connection event listener is removed in `finally`. Unit tests verify artifact tampering rejection, portable checkout line endings and exactly one changed statement across the real baseline statement list. The successful live PG17 bootstrap exercises the actual interception path.

Both original files retain their historical Git blobs (`8375d6e32062bbfbef5f1d47ed197e897127849d`, `119c9d15516ee6170290341226a746d02144ceba`). No migration file was rewritten, including `0002`. The adapter remains restricted to local targets; this task does not authorize enabling it on production.

## 12. Supabase read-only connectivity

Executed only `services/api/scripts/supabase_readonly_preflight.py` with the existing owner-configured SUPABASE_DATABASE_URL. It remains separate from application/migration targets and enforces bounded TLS/read-only metadata behavior.

The original script returned generic connection_failure inside and outside the sandbox. Added safe matching for Psycopg/Windows DNS wording, with three regression cases proving identifiers are not emitted. The final host-level bounded probe reported: **Session mode, port 5432, OperationalError, dns_resolution**. No remote metadata query succeeded.

This identifies the failing connection stage; it does not establish whether the cause is an incorrect configured hostname, resolver/network policy, or provider DNS state. TLS negotiation, authentication and server-version verification were not reached/verified. No host/project identifier, username, password, raw URI or exception text is included. No further blind retries were made. The owner can compare their Session-pooler configuration against the dashboard privately and rerun the same preflight; no secret sharing is required.

## 13. Security, production safety and cleanup

Owner `.env` remains ignored and unchanged by this task. Its Supabase URL was never supplied to Alembic. Remote DDL/DML/migrations, configuration changes and dataset writes: **none**. Gemini calls, deployment changes, push and merge: **none**. Original frontend, identity architecture, pricing/validator logic, booking/commercial models and official content remain unchanged.

Runtime credentials/token were task-local only, omitted from logs, and their scratch state file was discarded after container cleanup. Scoped staged-content checks found no owner credential matches; this is not a new whole-history publication audit.

After evidence was recorded, the initial three and subsequent two identity-verified task containers were stopped/removed without any Docker volume deletion. Existing containers `34c9c09027df` / `5c0bd7639105` remained running with their original names/ports. No unrelated process was terminated. Downloaded public images remain cached; no global software was installed.

Sanitized gate logs, JUnit output, container/version/spatial summaries, source-manifest evidence and cleanup record are outside the repository in `F:\Coding\Adora System Mega Project\pe01r-scratch-20261126`. No screenshots, videos or ZIP evidence were created. Previous PE-01 evidence and protected owner archive were not modified.

## 14. Changed-file inventory

Implementation changes, exactly six paths:

```text
services/api/alembic/env.py
services/api/app/infrastructure/baseline_compatibility.py
services/api/scripts/supabase_readonly_preflight.py
services/api/tests/test_baseline_compatibility.py
services/api/tests/test_cloud_preflight.py
services/api/tests/test_orm_foundation.py
```

Documentation adds this report only. No frontend/package, dependency/lock, deployment, canonical SQL, migration revision, historical report or application-domain source change is included.

## 15. Remaining blockers and limits

- **No remaining local database-execution blocker.** All formerly skipped cases ran and passed.
- Cloud connectivity is blocked at DNS resolution. Cloud privileges, exact 17.12/3.3.7 behavior, managed runtime pooling and production migration approval remain unverified.
- Native PostgreSQL and existing Compose data were deliberately not used or reset. The ephemeral runtime was removed after testing, so future live reruns require fresh independently verified containers and attestation.
- Live Gemini, persistent Atelier endpoints, official data preparation and production authorization remain outside this task. Existing PE-01 domain/persistence boundaries are unchanged.

## 16. Implementation and documentation checkpoints

PE-01R implementation: **`b096a6f966b6faf50a1a344c6a6e4c68cb3cb9b2`**, `fix(api): verify local migrations and adapt extensions baseline`.

This report is the separate documentation checkpoint, `docs(api): record PE-01R live database closure`. Its full actual commit SHA/final HEAD is returned in the chat handoff after committing; a report cannot embed its own resulting commit hash. No amend or history rewrite is used. The PE-01 implementation/documentation SHAs in section 1 remain intact ancestors.

## 17. Final branch and working-tree status

Branch remains `feature/adora-pe01-deterministic-backend-foundation`; main/origin/main remain unchanged. After the scoped report commit, final status is checked to be:

```text
?? docs/reports/assets/unrestricted-creative.zip
```

Thus tracked work is committed; the entire working tree is not described as clean. The archive remains untouched and untracked. No experimental worktree or task-owned database service remains running.

## 18. PE-01 acceptance recommendation

Accept **Gate A**: live baseline/additive migration, schema audit, all database regressions and downgrade/re-upgrade are demonstrated on isolated local targets.

Accept **Gate B for its specified compatible PG17/extensions replica test**: immutable-baseline incompatibility reproduced and resolved through a checksum-gated one-statement adapter; actual PG17/PostGIS execution and spatial/ORM behavior passed. Keep the exact cloud-version gap and DNS failure visible. This recommendation is not a Supabase deployment or exact managed-environment certification.

PE-01's previously blocked local execution gates can now be closed for owner review. Do not start PE-02 automatically. Resolve cloud DNS and obtain separate authorization before any production deployment assessment; keep Gemini and official travel-data work separate.

**ADORA PE-01R — LIVE DATABASE FOUNDATION VERIFIED / SUPABASE COMPATIBILITY REVIEWED**
