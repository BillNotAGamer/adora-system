# ADORA PE-01D Gate A2 — Deployment readiness

Date: 2026-11-26 (Asia/Bangkok).

## 1. Verdict and release identity

**PREPARATION COMPLETE / PREREQUISITES PENDING. Gate B is NO-GO. SUPABASE CLOUD WRITES: 0.**

A dedicated default-read-only bootstrap runner is implemented and locally rehearsed. The final Python regression campaign passed **404 tests, 0 failed, 0 skipped**. This is local PostgreSQL/PostGIS/Redis and offline provider evidence, not cloud DDL or live Gemini evidence. No cloud apply was attempted.

Starting branch: `feature/adora-pe02-gemini-atelier-api`. Starting HEAD: `9c2b06813e99e8a9d6a4e04b009c73494c6da104`. Main and origin/main remained `3a28b222345679445f878c182b265e0234f574e0`; remote remains the existing ADORA GitHub origin. No fetch, merge, push or global Git configuration changes.

Verified retained ancestry includes PE-00 `f9d6849198ccf4ccb46a8d8941e07a95daaf56e7`, PE-01 `ef1704a740312c7b3c019ae7b43288f6744b4fed`, PE-01R `b096a6f966b6faf50a1a344c6a6e4c68cb3cb9b2`, PE-02 `da957436ee14723f39097892c62bddf74245f0c9`, R1 `037ca3e28a22136811dbb0bc952890e684f37232` and R2 `decf899310088de665edb512b3d1b1fb1156447c` plus their reports. The accepted provider implementation was not changed or called live.

Implementation commit: **`9fa67798a839ecd950c9154e032595bf6c7fdf4f`**, `feat(db): add guarded Supabase bootstrap planning and rehearsal`. This report is a separate documentation checkpoint. Its resulting full HEAD is returned in the handoff; an executable manifest must be regenerated against that final HEAD rather than reusing the implementation SHA after another commit.

Initial tracked tree was clean, with only the protected untracked archive. There is one worktree. Root AGENTS and the PE-01/PE-01R/Gate A reports, immutable migration files, adapter, safety guards and audit implementation were reviewed. No nested applicable AGENTS was found in the modified backend paths.

## 2. Backup entitlement and secure destination

| Requirement | Actual outcome |
|---|---|
| Platform backup entitlement / latest usable backup / PITR | **UNKNOWN**. No authenticated management-plane access or owner dashboard evidence supplied. SQL access cannot establish entitlement. |
| Owner-approved encrypted external destination | **NOT ESTABLISHED**. Clarification requested; no destination approved during execution. |
| Cloud logical export | **BACKUP PENDING; not executed**. No sensitive data exported into scratch or Git. |
| Real backup checksum / archive inspection | Not available; no actual archive exists from this task. |
| Restoration rehearsal of cloud backup | **PENDING**, not performed. |

Supabase documents platform backups for eligible paid projects and logical exports for projects needing owner-controlled backups. This does not establish this project's plan or retention. Database backups exclude Storage object bytes; custom-role passwords and external service configuration need separate recovery handling. [Supabase backups](https://supabase.com/docs/guides/platform/backups)

No Supabase management token was present in the inspected root configuration; no Supabase account connector was available. No platform backup, subscription upgrade, project clone or restore was triggered. The owner must provide a sanitized dashboard backup record or arrange supported management-plane inspection; no credentials should be pasted into this report.

## 3. Prepared export and recovery procedure — NOT EXECUTED

Use the supported [Supabase backup/restore workflow](https://supabase.com/docs/guides/platform/migrating-within-supabase/backup-restore) as the project recovery reference. Its CLI examples expose connection strings in arguments and some restore steps alter replication settings; those examples must **not** be copied into this workflow. No trigger disabling or cloud restore is authorized here.

The following is the exact operator sequence to finalize once storage and scope are approved:

1. Owner selects an encrypted directory **outside this repository**, verifies restrictive account access and retention, and records the platform backup timestamp/restore capability. Treat all database exports as sensitive, including auth rows and role metadata. Keep passwords and full backup logs out of Git.
2. Reinspect schema inventory SELECT-only. Approve an explicit allowlist of user-owned schemas (currently public application objects, plus any newly discovered user schemas; `adora` currently does not exist). Record managed namespaces separately. Never call an empty adora-only export a project backup.
3. Use a pinned PG17 toolchain. The existing cached local image supplied actual `pg_dump`, `pg_restore` and `pg_dumpall` **17.0**, compatible at the major-version level with server 17.12; actual export/restore against that server is still unverified. Prefer a supported current 17.x patch when available through an approved toolchain. Native 18.3 tools were observed in prior Gate A; do not infer their output restores to PG17. [PostgreSQL pg_dump compatibility](https://www.postgresql.org/docs/17/app-pgdump.html)
4. A private launcher reads the existing owner connection internally, supplies `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGSSLMODE=verify-full`, `PGSSLROOTCERT` **only in child-process environment**, and never prints them. For a container, use environment variable names (`--env PGHOST`, etc.), not values in Docker arguments. Clear child credentials after completion. No raw URI appears in process arguments or logs. Do not use `--remote=<URI>` or `--db-url=<URI>`. Process-environment access remains an OS-account trust boundary.
5. Execute `pg_dump --format=custom --quote-all-identifiers --lock-wait-timeout=5000 --file <approved-external-path>/application.dump` with one `--schema=<approved-name>` per reviewed user schema. Preserve ownership/ACL metadata in the archive. Execute `pg_dumpall --roles-only --no-role-passwords --file <approved-external-path>/roles.sql` as a separate reviewed role inventory if permissions allow; it is **not** permission to restore or replace managed roles. Fail on unexpected permissions/errors; do not silently omit coverage.
6. Auth/Storage metadata and user customizations of managed schemas need the supported Supabase recovery path or separately approved scoped exports into the same protected bundle. A user-schema dump alone does not cover them. Approve exact table exclusions/dependencies, permissions and a coherent snapshot across separate exports before proceeding. Do not blindly dump or restore managed internal schemas. Record any unavailable scope as a recovery limitation, not success.
7. Hash every file with SHA-256 and record client/server versions, allowlist, exclusions, role/extension dependencies, timestamp and snapshot policy in a private bundle manifest. `pg_restore --list <archive>` is only preliminary archive inspection. A bundle may contain role inventory, custom-format archives and the sanitized verification record; hash the final bundle too.
8. Restore the user-schema archive to an independently identified **disposable PG17/PostGIS** target using `pg_restore --exit-on-error --single-transaction --no-owner --no-privileges --dbname <private-service-name> <archive>`. Connection parameters/password remain in private libpq service/passfile or child environment, not URI arguments. Preinstall required extensions locally only. Review restore SQL before running it. This verifies data/schema recovery, **not** original ACL restoration, which needs a separate permission comparison/rehearsal.
9. Verify representative row counts/checksums, constraints, spatial types/functions, relationships, sequences and application-readable data. Verify role/ACL mapping separately. Managed auth/storage recovery requires a compatible disposable Supabase environment/platform recovery procedure, not an ordinary PostGIS container. Record actual gaps and platform evidence. Do not declare full project recovery from an app-only restore.
10. Store the signed-off restore report and bundle externally. Only then populate the runner's `Backup` fields with real paths/hashes, `restored_on_disposable=true`, and a verification timestamp under 24 hours old. These are owner-attested evidence references; hashes prove identity, not semantic restorability by themselves.

Storage file bytes, authentication provider settings/API keys, Edge Functions, Realtime configuration, platform-managed roles/ownership, extension binaries and project settings are not fully reconstructed by a logical application backup. Do not automatically restore their SQL over a live Supabase project. A recovery plan must identify the supported platform option and manual steps for these gaps.

On an error before commit, the runner rolls back its single transaction. On ambiguous connection loss/commit, reconnect read-only and inspect schema/history before deciding anything. After commit, no automatic downgrade or reset is allowed: stop for owner-reviewed forward repair or supported recovery. A zero-data-loss project recovery guarantee is **not** established by this task.

## 4. Cloud runner implementation

Added only:

- `services/api/app/infrastructure/cloud_bootstrap.py`: typed manifest/backup/authorization contracts; artifact and target validation; explicit single-transaction Alembic execution.
- `services/api/scripts/supabase_bootstrap.py`: dedicated plan/apply CLI, separate cloud URL selection, strict apply TLS and sanitized errors.
- `services/api/tests/test_cloud_bootstrap.py`: 22 safety/rehearsal cases.
- This report.

Default command, executed successfully read-only:

```powershell
.\services\api\.venv\Scripts\python.exe services/api/scripts/supabase_bootstrap.py
```

The plan transaction issues `SET TRANSACTION READ ONLY`, bounded local statement/lock settings and SELECT metadata. Output contains only sanitized identity/version/hashes and a draft manifest. `backup: null` is deliberate; the plan is not execution authorization. Standard owner `postgresql://` URIs are normalized to the installed Psycopg 3 driver in memory; root `.env` is never rewritten. No ordinary `DATABASE_URL` reassignment occurs.

Apply has separate boundaries:

- Only explicit Supabase direct or Session hosts on 5432; reject Transaction pooler 6543, non-Psycopg targets and URL query overrides. No fabricated direct endpoint.
- Exact clean tracked release HEAD; all four canonical artifact hashes; literal production environment, base origin and `0002_atelier` destination. Existing schema/history aborts, without adoption or stamping.
- A separately supplied authorization file and process-only `ADORA_CLOUD_APPROVAL_SECRET` of at least 32 characters. No signing secret is generated or stored by the runner. HMAC-SHA256 binds canonical Pydantic JSON to the complete manifest; approval has a reference, fresh nonce, aware timestamps and maximum 15-minute validity.
- Backup bundle and restore-report files must exist outside the repository, match their hashes and have a recent verification attestation. Missing evidence is rejected **before connection**. The runner cannot independently prove a human's intent or a restore report's truth; the owner must control the signing secret and inspect that evidence before signing.
- `--ca-file` optionally supplies an independently trusted public CA file, whose SHA-256 is bound in the manifest and checked on apply. Production always uses `verify-full`; system trust is used only if no CA file is specified. No insecure apply fallback exists.
- One clean SQLAlchemy connection owns one transaction; 30s statement timeout, 3s lock timeout, advisory transaction lock `7549210831701`, reinspection of target fingerprint/versions/empty state under that lock. Concurrent starts fail rather than queue behind deployment.
- Explicit Alembic `EnvironmentContext`, public version table, transactional DDL, no per-revision commit. Only the committed single chain base → 0001 → 0002 runs. The localized ScriptDirectory `_upgrade_revs` API is exercised by real integration tests; review it if Alembic is upgraded later.
- Reuse only the pure exact `adapt_statement` function: `SET search_path TO adora, public` becomes `SET search_path TO adora, public, extensions`, exactly once. No canonical edits, regex substitutions or weakening of local attestation/env guards. Existing PostGIS is required so the canonical `CREATE EXTENSION IF NOT EXISTS` is a no-op, confirmed in the restricted-role rehearsal.
- Run the real schema audit before commit; compare non-system/non-adora namespace, relation, type and routine inventories, excluding only Alembic's intended public objects. Remove the interceptor in `finally`. Exceptions roll back and emit only an error class at CLI level.

The protected inventory is an object-identity inventory, **not** a complete definition/ACL/data fingerprint. Pinned SQL and the test sentinel supplement it; it does not certify every possible Supabase event-trigger side effect. Exact cloud 17.12/3.3.7 DDL is not yet executed. Authorization is not a persistent consumed-nonce service: successful replay is prevented by initial-state rejection; an unsuccessful rolled-back run could use the still-valid authorization until expiry. Operationally, stop for review after any failure and issue a fresh approval for any retry.

## 5. Local rehearsal environment and results

Only task-owned loopback containers with verified IDs/labels and tmpfs storage were used. No persistent Docker volume or existing database was deleted.

- PostgreSQL container: `adora-pe01r-20261126-pg17-34`, ID `31f63a0d60e70b7c9c8ae14850fa38ce62643b4f7e519aaafbb6b47a06002c3e`, loopback 16551.
- Cached image ID: `sha256:27eb3c7a111b05554613a38a404d8f9787bdce30f6d508b5445c37a17445c3ad`.
- Actual PostgreSQL **17.0**, PostGIS **3.4.3**, namespace extensions. This differs from cloud **17.12/3.3.7**; prior PE-01R additional replicas remain historical evidence.
- Task-owned Redis: loopback 16550, tmpfs, persistence disabled.
- Parent test database was attested with the committed local guard; child fixture databases/roles were created only through that verified local admin target. Random fixture names/credentials never selected cloud configuration.
- Migration role under rehearsal: `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`. Only local database CREATE and required public/extensions access were granted by the fixture administrator. This demonstrates capability needs, not an instruction to modify cloud roles.

| Rehearsal | Result |
|---|---|
| Restricted-role bootstrap base → 0001 → 0002 | PASS; 30 tables, revision 0002_atelier |
| Exact compatibility substitution | PASS; required exactly once |
| Full schema audit | PASS; 272 columns, 8 critical composite FKs, 10 critical indexes |
| Geography execution | PASS; real extensions ST_Distance query |
| Existing schema / existing history separately | PASS; rejected |
| Missing approval / expiry / bad signature / changed manifest | PASS; rejected |
| Wrong target / wrong release / missing backup | PASS; rejected |
| Changed canonical artifact / changed backup evidence | PASS; rejected |
| Wrong PostGIS namespace | PASS; rejected using a separately initialized public-namespace fixture |
| Concurrent deployment | PASS; second connection rejected while transaction lock held |
| Injected post-migration audit failure | PASS; schema and version table both absent after rollback |
| Protected unrelated schema | PASS; inventory unchanged and local auth sentinel row retained |
| CLI missing approval | PASS; rejected before engine construction |
| Default CLI read-only plan / explicit CA option | PASS; only SET/SELECT statements; CA hash bound |
| Apply CA mismatch | PASS; rejected before engine construction |

Backup files in these tests are explicitly marked **TEST ONLY MOCK EVIDENCE**. They test guard mechanics and are **not** exported data, valid backup archives or actual restore proof. A mock attestation must never be used in a Gate B manifest.

## 6. Commands and actual outcomes

Scratch driver: `F:\Coding\Adora System Mega Project\pe01d-a2-scratch\run_rehearsal.py`. It verifies the existing task container identity, constructs only a loopback test environment, redacts generated local credentials and retains logs outside Git.

Commands below used `services/api/.venv/Scripts/python.exe`; pytest/Alembic ran from services/api through that driver:

| Command / action | Actual outcome |
|---|---|
| `run_rehearsal.py local-upgrade -m alembic -x baseline_compat=postgis_extensions_v1 upgrade head` | PASS; unchanged local workflow, 0001 then 0002 |
| Focused pytest on `tests/test_cloud_bootstrap.py` | Earlier 14/19-case blocks passed after fixture fixes; final suite includes all **22** cases |
| `run_rehearsal.py full-release -m pytest -q --tb=short` | **404 passed in 23.71s; 0 failed; 0 skipped** |
| `run_rehearsal.py alembic-check -m alembic check` | PASS; no new upgrade operations; known computed-column nullability handling remains visible |
| `run_rehearsal.py schema-audit .../inspect_local.py` | PASS; SchemaAuditResult(30, 0002_atelier, 272, 8, 10) |
| `python -m ruff check services/api/app services/api/tests services/api/scripts` | PASS |
| `python -m mypy --strict services/api/app` | PASS; 68 source files |
| `python -m mypy --strict services/api/scripts/supabase_bootstrap.py services/api/tests/test_cloud_bootstrap.py` | PASS; 2 source files |
| Default cloud plan | PASS, read-only Session inspection |
| Separate strict system-root TLS read-only probe | FAIL; sanitized certificate-verification category, no authentication/quota inference |
| `git diff --cached --check` and explicit staged inventory review | PASS for implementation checkpoint |

Initial development checks caught UTC signature canonicalization in the test signer, a wrong-namespace fixture that tried unsupported PostGIS relocation, formatting/type issues and the owner's standard URI driver spelling. All were corrected without changing accepted migration/domain/provider behavior. A broad `mypy app scripts` experiment exposed the pre-existing smoke script's dual module naming; the actual repository app check and the explicitly scoped new files pass. No unrelated Gemini code was changed to resolve that invocation artifact.

Existing auth, Catalog, partner, spatial, Atelier, immutable trigger, rate-limiter and offline SDK tests ran as part of the 404-case campaign. This task does not claim new live provider inference, real-device tests or hosted CI results. No frontend changes occurred; frontend browser regressions were not rerun.

## 7. Cloud recheck, privileges and connection choice

The unchanged bounded preflight plus SELECT-only inventory again confirmed PostgreSQL **17.12**, PostGIS **3.3.7**, namespace extensions, Session 5432, TLS active, read-only transaction. No adora schema, relations/routines/types, or public.alembic_version existed. Protected auth/storage/realtime/extensions exist: the database is application-empty, not globally empty.

Capability flags `[true,false,true]` mean geography exists, adora exists, database CREATE respectively. The false flag is an absence observation, not a denied permission. Checked public USAGE/CREATE, extensions USAGE, plpgsql USAGE, geography/geometry USAGE and relevant spatial EXECUTE permissions are available. The connected administrative role has CREATEDB/CREATEROLE/BYPASSRLS and is not the intended least-privilege runtime role.

Sanitized target fingerprint: `acc193f0e6eb49d192c23c778cf0f8c9da2099fef4f821748f4545678069b28b`. It binds the configured endpoint/port plus authenticated database/role, without publishing them. This is not a cryptographic server certificate identity; strict TLS validation is a separate requirement.

No owner-confirmed `SUPABASE_MIGRATION_DATABASE_URL` was available. No direct URL was derived or fabricated; no direct authenticated session was claimed. Session fallback is consistent with [Supabase connection guidance](https://supabase.com/docs/guides/database/connecting-to-postgres), but must be explicitly approved in the Gate B manifest. Transaction pooling is rejected.

Read-only plans use TLS encryption (`require`) by default. A separate `verify-full`/system-root probe failed and its fixed sanitized diagnostic specifically identified **certificate verification failure**; it did not identify whether the issuer chain, local interception or hostname validation is responsible. No raw provider/connection exception, hostname or credentials were logged. Do not infer authentication failure from this result.

Before Gate B, obtain an independently trusted owner/Supabase CA chain and test `--ca-file` through the read-only plan, or resolve system trust through a separately authorized procedure. Do not download/trust an unverified certificate merely to obtain success. Apply retains verify-full without fallback. No global trust store, cloud SSL setting, role or grant changed here.

Future runtime credentials must exclude DDL/CREATEROLE/BYPASSRLS, with reviewed schema/table/function permissions and default-ACL checks. Do not use this privileged migration credential as the default API connection. Do not expose adora in Supabase Data API or create broad public grants. Detailed role/default-privilege configuration remains a separately approved operational step.

## 8. Immutable artifacts and migration effects

Hashes use the existing Windows checkout convention: normalize CRLF to LF, then SHA-256. No other normalization is permitted. All four files remain unchanged from starting HEAD.

| Canonical artifact | SHA-256 |
|---|---|
| `infrastructure/db/sql/0001_adora_baseline.sql` | `b28d2c1877dc88adef6b04c1e424ef324308897ca5a1aba1b92c6254a7f56fe9` |
| `services/api/alembic/versions/0001_adora_baseline.py` | `6dd49c8b2f6d8d6ed0eff2f5acbb71de80135ca181482da3145d8afbbffc22b3` |
| `infrastructure/db/sql/0002_atelier_and_provenance.sql` | `9b3c54cba413fe5ab304e5e7685c1134c1e6e8b135528872c3d8108b47e5413a` |
| `services/api/alembic/versions/0002_atelier_and_provenance.py` | `faacb9bd935447294595332c93a5b8fd01fd1a62d0a2c95c40adebcf00bbe87e` |

Planned effects: create adora and its 24 baseline tables; add data_sources, place_provenance, pricing_profiles, atelier_sessions, atelier_messages and itinerary_revisions; add reviewed nullable provenance/itinerary/AI-log fields, constraints and indexes, append-only function and immutable triggers. Final target: **30 business tables**, revision **0002_atelier**. Create only the Alembic-owned version table/row and its supporting public objects outside adora. No existing business rows, seed fixtures, extension relocation/upgrade, managed-schema definitions or role grants are planned. No alternate migration history is introduced.

## 9. Owner Approval Manifest — review copy, NOT AUTHORIZED

| Field | Proposed value / unresolved condition |
|---|---|
| Environment | Owner-configured primary Supabase PRODUCTION database |
| Target identity | Fingerprint `acc193f0e6eb49d192c23c778cf0f8c9da2099fef4f821748f4545678069b28b` |
| Release | Implementation `9fa67798a839ecd950c9154e032595bf6c7fdf4f`; regenerate manifest against **final documentation HEAD** before approval |
| Artifacts | Exact four SHA-256 values in section 8 |
| Current observed state | PostgreSQL17.12/PostGIS3.3.7 in extensions; adora/version table absent; managed schemas present |
| Range | base → 0001_adora → 0002_atelier only |
| Planned operations | Section 8; one transaction and one compatibility substitution; final 30-table audit before commit |
| Existing data | No adora data observed; no managed/user row changes authorized; no seeds |
| Connection | Session 5432 proposed fallback; direct owner configuration unavailable |
| TLS CA identity | **PENDING**; system-root verify-full failed; default draft has null CA hash |
| Backup location/reference | **PENDING**; no approved destination, real export, platform recovery proof or isolated restore evidence |
| Recovery | Pre-commit rollback; uncertain/committed state stops for read-only diagnosis and owner-reviewed recovery; no auto downgrade/reset |
| Authorization | **NONE**. Require final manifest hash, fresh owner reference/nonce, signed authorization and expiry ≤15 minutes |
| Execution | Guarded command below, only AFTER prerequisites and separate explicit Gate B approval |
| Decision | **NO-GO**. Missing backup/recovery proof and strict TLS trust block cloud execution |

Generate/review the final plan only, with a trusted CA after it becomes available:

```powershell
.\services\api\.venv\Scripts\python.exe services/api/scripts/supabase_bootstrap.py --mode plan --connection session --ca-file <owner-verified-CA-path>
```

Store the emitted `result` object as external manifest JSON; populate **real** Backup evidence and re-review the complete JSON. Approval must refer to that exact canonical JSON hash and final committed release. The operator validates/serializes `Authorization` using Pydantic JSON (UTC uses `Z`), excludes `signature`, serializes sorted keys with compact separators, and signs those bytes with HMAC-SHA256 using the separate process-only secret. Do not sign tests' mock evidence, reuse local attestation, create long-lived approvals or have the runner automatically self-approve.

Future controlled action, **NOT EXECUTED OR AUTHORIZED**:

```powershell
.\services\api\.venv\Scripts\python.exe services/api/scripts/supabase_bootstrap.py --mode apply --connection session --ca-file <owner-verified-CA-path> --manifest <approved-external-manifest.json> --authorization <fresh-external-authorization.json>
```

The signing secret must already be supplied through a protected process environment, never as a literal command argument or committed file. Recheck actual HEAD, artifacts, target, versions, schema absence, backup age/integrity, CA trust/hash and approval immediately before invoking. Any changed fact requires a new manifest/review. After a successful future run, perform only bounded read-only metadata inspection and access checks, not production pytest, seeders or trigger mutation probes.

## 10. Remaining blockers and operational boundaries

1. Owner-confirmed backup entitlement/usable recovery evidence and approved secure destination are missing.
2. Real logical export, integrity checks and an appropriately scoped restore rehearsal remain pending; mock test evidence is not a substitute.
3. Strict cloud TLS trust needs independent correction and a successful read-only verify-full check.
4. Session fallback needs owner approval; no authenticated direct configuration exists in this task.
5. Review runtime/migration credential separation, default ACL exposure and managed-platform side effects before deployment. Exact cloud minor/PostGIS-version DDL remains untested until separately authorized Gate B.
6. Final executable manifest and fresh explicit owner approval do not exist. The present draft intentionally cannot pass apply guards.

No root .env, accepted frontend, provider, dependencies/locks, local Alembic safety configuration or historical report changed. No live AI call, cloud DDL/DML/seed/grant/role change, restore, deployment, merge or push occurred. **SUPABASE CLOUD WRITES: 0.**

## 11. Evidence and final repository handling

Raw sanitized local logs and scratch helpers are outside Git at `F:\Coding\Adora System Mega Project\pe01d-a2-scratch`. The existing PE-01R helper was reused without changing its source. Dedicated temporary runtime credentials are removed at cleanup; task container IDs/labels are verified before removal. No unrelated process, persistent volume or user file is removed. The final read-only release plan is retained externally as `final-plan.json`; its release SHA must equal the final documentation commit returned in chat. Its backup/CA fields remain null, explicitly blocking execution.

The protected archive `docs/reports/assets/unrestricted-creative.zip` remains untouched and untracked. Only the three new code/test files and this report are committed. Final tracked tree is checked clean; expected exact remaining status is:

```text
?? docs/reports/assets/unrestricted-creative.zip
```

This is **not** a claim of a fully clean working tree. Final full documentation HEAD and actual status are checked after commit and returned in the handoff. Gate B is not started; no PE-03 work is begun.

**ADORA PE-01D A2 — PREPARATION COMPLETE / PREREQUISITES PENDING**
