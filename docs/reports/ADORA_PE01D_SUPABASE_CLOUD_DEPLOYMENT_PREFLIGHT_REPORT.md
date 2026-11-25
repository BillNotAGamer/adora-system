# ADORA PE-01D — Gate A cloud deployment preflight

Date: 2026-11-26, Asia/Bangkok. **Read-only preflight complete; deployment NO-GO pending recovery evidence and reviewed cloud execution tooling.** Gate B is not authorized. SUPABASE CLOUD WRITES: **0**.

## 1. Executive verdict

Actual host-level read-only inspection succeeded against PostgreSQL 17.12/PostGIS 3.3.7. The application namespace and version table do not exist. Checked migration prerequisites are present. However, no usable backup/restore proof is available, and the existing migration runner correctly refuses cloud targets. A dedicated cloud runner is designed below, not implemented or enabled. Do not approve execution until these conditions are resolved and a final executable manifest is reviewed.

## 2. Git and release identity

Branch: `feature/adora-pe01-deterministic-backend-foundation`; starting HEAD/release source: **`3abdf27a3c7411122c3965f01298cd3fe5de3905`**. Main and origin/main: `3a28b222345679445f878c182b265e0234f574e0`. Ancestry checks passed for PE-00 `f9d6849198ccf4ccb46a8d8941e07a95daaf56e7`, PE-01 `ef1704a740312c7b3c019ae7b43288f6744b4fed`, PE-01R `b096a6f966b6faf50a1a344c6a6e4c68cb3cb9b2`.

Initial tracked tree clean; only untracked owner archive `docs/reports/assets/unrestricted-creative.zip`. Root AGENTS, PE-00 discovery/architecture ADRs, PE-01/PE-01R reports, configuration, immutable SQL/runners, safety guards, adapter and audit were inspected. One existing worktree; no fetch/merge/push or global configuration change.

Canonical SHA-256 (CRLF normalized to LF as in the accepted adapter):

| Artifact | SHA-256 |
|---|---|
| 0001 SQL | `b28d2c1877dc88adef6b04c1e424ef324308897ca5a1aba1b92c6254a7f56fe9` |
| 0001 Python revision | `6dd49c8b2f6d8d6ed0eff2f5acbb71de80135ca181482da3145d8afbbffc22b3` |
| 0002 SQL | `9b3c54cba413fe5ab304e5e7685c1134c1e6e8b135528872c3d8108b47e5413a` |
| 0002 Python revision | `faacb9bd935447294595332c93a5b8fd01fd1a62d0a2c95c40adebcf00bbe87e` |

ScriptDirectory inspection confirms the committed single chain **base → 0001_adora → 0002_atelier (head)**. No Alembic command targeted Supabase.

## 3. Actual cloud connection verification

The unchanged existing preflight failed generically inside the sandbox. Host-level execution of the same preflight connection, extended by a task-local SELECT-only inventory wrapper, returned `readonly_success` twice. Observed: shared Session pooler 5432, Psycopg 3, PostgreSQL **17.12**, PostGIS **3.3.7**, namespace **extensions**, client TLS active, transaction_read_only **on**.

Connect timeout 5s, statement timeout 5s and lock timeout 2s remained enabled. Only read-only transaction settings and SELECTs were issued, followed by rollback. Raw search-path text was withheld because it differed from the owner's SQL Editor string; boolean inspection independently confirms both public and extensions are in the runtime effective path. SQL Editor and runtime settings must not be equated. No host, project identifier, username, password, URL or raw connection exception is retained in this report.

## 4. Exact capability-flag meanings

The existing script's ordered SELECT maps `[true, false, true]` as follows:

| Position | Actual expression | Meaning |
|---|---|---|
| 1 | `to_regtype('extensions.geography') IS NOT NULL` | Geography exists: true |
| 2 | `to_regnamespace('adora') IS NOT NULL` | Business schema exists: false |
| 3 | `has_database_privilege(current_database(),'CREATE')` | Connected role may create schemas: true |

The middle flag is an existence check, **not** a permission check. Its false value supports fresh-bootstrap scope only after the separate relation/history inventory below. It is not sufficient on its own to declare the database empty or deployable.

## 5. Existing cloud schema inventory

SELECT catalog results: `adora` absent; zero relations, routines or types in that namespace. Therefore no ADORA tables/data exist there; no table contents were exported. Protected `auth`, `storage`, `realtime`, `extensions` namespaces exist. This is **application-empty, not an empty database**. Their data counts and private contents were not inspected.

No public relation conflicted with the inspected names users/destinations/itineraries/atelier_sessions/alembic_version. Other public names were not exhaustively catalogued, but new business objects are explicitly created under adora; the relevant public version-table name is absent. Any unexpected application namespace, object or version history at deployment-time must abort bootstrap, not trigger adoption/reset.

## 6. Existing Alembic history

`public.alembic_version` absent; no ADORA revision history was read or fabricated. No stamping or direct version-table mutation occurred. Other platform migration histories remain unrelated/protected. Fresh base→head is a proposal tied to this observed state, not permission to overwrite a later changed state.

## 7. Migration role and privileges

All checked privileges returned true: database CREATE; public USAGE/CREATE (for Alembic's version table); extensions USAGE; plpgsql USAGE; geography/geometry type USAGE; geography ST_Distance and ST_DWithin EXECUTE. Required spatial objects exist. Role flags: superuser false; CREATEDB, CREATEROLE and BYPASSRLS true. These administrative capabilities must not become the permanent application credential policy.

New schema/table/function/index/trigger ownership would belong to the migration role; self-owned objects support the required FK/trigger operations. Managed event triggers, service permissions and complete cloud DDL behavior cannot be proven by SELECT privilege checks alone. No role or GRANT/REVOKE was created.

Recommend separate migration owner/DDL credentials; runtime DML credentials scoped to required adora tables/functions, with no CREATE/CREATEROLE/BYPASSRLS; and narrower inspection credentials where useful. Immutable revision/profile writes must retain append-only behavior. Exact grants/default privileges and auth-sensitive table access require a separately reviewed permission manifest. Do not expose adora through Supabase Data API or grant broadly to public.

## 8. PostGIS and connection choice

Actual cloud metadata verifies extensions geography/geometry, geography ST_Distance signature, type access and required distance-function execution privileges. PE-01R's 337-test local campaigns on PG18/3.6, PG17/3.5 and PG17/3.4 remain valid evidence; they were not repeated because Gate A changes no migration/application code. Exact cloud 17.12/3.3.7 DDL remains unexecuted.

A bounded TCP-only probe to the standard direct endpoint candidate derived privately from pooler configuration resolved IPv6 and connected to 5432. This proves candidate IPv6 TCP reachability, **not** authenticated direct TLS/role/target identity. Prefer owner-confirmed direct configuration, authenticated read-only verification and certificate validation before migration/backup. Do not infer a deployable direct URL merely from that probe.

The existing Session connection is verified and can retain one connection/session; it is the fallback if approved after rehearsal of the dedicated runner. Do not use Transaction pooler 6543. No paid networking add-on is needed or enabled by this task. [Supabase connection guidance](https://supabase.com/docs/guides/database/connecting-to-postgres)

## 9. Baseline adapter deployment strategy

Keep `baseline_compatibility.py`, local attestation and Alembic env guards unchanged. They intentionally refuse cloud URLs. Do not set DATABASE_URL to the cloud URI.

Proposed separate cloud-only EnvironmentContext entry point must use an explicitly selected target from SUPABASE_DATABASE_URL (or an independently confirmed direct migration credential), pin all four artifact hashes and exact revision range, validate private target identity plus the freshly observed empty state, and require a fresh approval bound to the final manifest and backup evidence. It must not accept local attestation as production authorization.

Reuse only the pure checksum verification and exact statement mapping:
`SET search_path TO adora, public` → `SET search_path TO adora, public, extensions`.
Require exactly one interception and remove it in finally. No broad rewriting, alternate schema definitions or new migration lineage. The canonical CREATE EXTENSION IF NOT EXISTS must be permitted only with preflight-confirmed existing PostGIS in extensions, where it is a no-op; never permit installation, upgrade or relocation. This assumption needs a local restricted-role rehearsal before enabling cloud execution.

## 10. Backup availability and recovery plan

**Actual backup entitlement, last successful backup, retention, PITR and usable recovery evidence: UNKNOWN.** SQL connectivity does not establish dashboard plan/backups. No management-plane account access or owner backup evidence was provided. No backup export or restore was performed. Gate B remains blocked.

Supabase documents daily backups for eligible paid plans and recommends logical exports for Free projects; database backups do not include Storage object bytes. These general capabilities do not prove this project's coverage. [Supabase backup documentation](https://supabase.com/docs/guides/platform/backups)

Before approval, obtain an owner-verified recent backup record/restore option, or make an owner-controlled logical export with a supported Supabase procedure. Record timestamp, scope, server/client versions, checksums, encrypted storage and restore rehearsal outcome. Installed pg_dump/pg_restore are **18.3**; they are not a verified PG17 restoration toolchain. Prefer a matching supported PG17 client for a PG17 recovery rehearsal, or validate the exact newer-tool/restore-target combination before relying on it. Do not install global tools automatically.

Scope must explicitly cover existing user-owned schemas/data and public objects/ACL definitions, plus required auth/storage metadata through the supported Supabase backup process. Record managed-schema exclusions, role definitions without password hashes, extension dependencies and separately protected Storage bytes as applicable. adora/version-table absence must be captured in the pre-release inventory. An app-only dump of a nonexistent schema is not a recovery plan for this project.

Proposed logical export pattern (NOT executed): pg_dump using a private service/passfile, custom archive format, no URL/password in command arguments, destination on an owner-approved encrypted backup volume **outside the repository**. Exact destination and backup schema exclusions remain unresolved and must be approved before exporting sensitive data. Use SHA-256 + pg_restore --list + isolated compatible restore with exit-on-error, representative counts and metadata/data checks. A listing or zero exit code alone is insufficient. Managed Supabase objects require supported project recovery procedures, not blind full-dump import over a live project.

On migration error, roll back the one transaction and inspect read-only. On ambiguous connection loss/commit, reconnect read-only and establish actual schema/history before any further action. After committed deployment, no automatic downgrade/reset: stop for owner decision on a reviewed forward fix or supported recovery. No suitable demonstrated recovery option currently exists.

## 11. Expected migration effects

Create schema adora and 24 baseline tables; apply 0002 to add six tables (data_sources, place_provenance, pricing_profiles, atelier_sessions, atelier_messages, itinerary_revisions), nullable media/provenance and itinerary/AI-log fields, required checks/FKs/uniques/indexes, append-only function and two immutable triggers. Final target: 30 tables/272 mapped columns/8 critical composite FKs/10 critical audited indexes. Public change is limited to Alembic-owned public.alembic_version and its revision row, only through the approved runner. No seed rows or existing business data updates are planned; no existing ADORA data was found.

## 12. Controlled execution design — not implemented/enabled

Use one dedicated cloud runner, not ordinary local alembic CLI or Supabase CLI migrations. Its default mode must be read-only plan; apply must require an exact separately approved manifest, release/artifact hashes, private endpoint/database identity binding, initial base state, backup proof and expiry-limited authorization. No write switch or cloud runner was added in Gate A.

After approval and local guard tests: one connection, verified TLS/direct or approved Session mode, fixed application search path, bounded statement/lock timeout, explicit transaction, deployment-scoped transaction advisory lock, recheck schema/history under lock, checksum-pinned adapter and Alembic EnvironmentContext with explicit public version table, exact base→0002 range and no per-revision commit. Fail on unexpected SQL/namespace/precondition or extra transformation. Commit only after bounded metadata verification; retain sanitized diagnostics. Platform namespaces stay protected; no global role settings or Data API exposure changes.

A separate runner must be locally tested for missing/expired approval, target mismatch, changed artifacts, missing backup proof, existing schema/history, unknown revision, concurrent launch, wrong extension namespace and exception rollback. Rehearse with a non-superuser role and preinstalled PostGIS on a disposable PG17/extensions target. Until then, there is **no authorized executable cloud migration command**. Proposed controlled action is the exact transaction described here, not an instruction to bypass local guards.

## 13. Post-deployment verification plan

SELECT-only inspection of revision=0002_atelier, exact 30-table set, mapped columns/types/defaults/computed columns, critical ownership FKs/checks/unique and partial/GiST indexes, PostGIS namespace/types/function access, enabled immutable triggers/function definitions; compare protected-schema inventory before/after. Use a separately reviewed read-only connection to existing audit logic, never ordinary DATABASE_URL reassignment or production tests. No row insertion, synthetic seeding, trigger-mutation probes or downgrade/re-upgrade on cloud. Metadata success is not end-to-end application integration proof.

## 14. Risks and approval manifest

| Manifest field | Proposed scope / actual evidence |
|---|---|
| Sanitized target | Owner-configured primary Supabase project, PRODUCTION; private identity must be bound in final runner |
| Versions | Verified PostgreSQL 17.12 / PostGIS 3.3.7, extensions |
| Initial state | adora absent; public.alembic_version absent; managed schemas present |
| Revision range | base → 0001_adora → 0002_atelier only |
| Changes | adora schema, 30 tables and reviewed constraints/indexes, append-only function/two triggers; Alembic public version table |
| Existing data | No existing ADORA data; no managed/user data edits intended |
| Backup proof | **MISSING**; no verified usable backup/restore rehearsal |
| Recovery | Transaction rollback before commit; ambiguous/committed result stops for owner-reviewed recovery; no auto-downgrade |
| Controlled action | Dedicated fail-closed single-transaction Alembic bootstrap in section 12; **not implemented/approved** |
| Supporting evidence | Successful read-only metadata/privileges; immutable hashes; prior local 337-case campaigns |
| Unresolved conditions | Backup/secure destination/restore proof; final cloud runner + restricted-role rehearsal; confirmed direct TLS identity or approved Session fallback; exact final manifest/role policy |
| Recommendation | **NO-GO for writes. Review preparation now; request fresh approval only after blockers and final executable manifest are resolved.** |

No success of automated checks or this prompt constitutes Gate B approval.

## 15. Exact changes and checks

Repository change: this report only. No production tooling/code was manufactured while recovery prerequisites are unresolved. Task-local inspect_release.py reuses the existing preflight via a connection wrapper, adds only bounded read-only SELECT inventory, then rolls back; direct_probe.py performs TCP only. Scratch is outside the repository at `F:\Coding\Adora System Mega Project\pe01d-scratch`. It stores no credential values in source. No local database runtime/rehearsal was needed because production execution code was not changed.

Executed: Git/ancestry/status checks; canonical hash and ScriptDirectory inspection; existing preflight; bounded host-level inventory twice; direct IPv6 DNS/TCP probe; pg_dump/pg_restore --version; diff/credential review. No application tests rerun for documentation-only changes. Prior PE-01R evidence remains historical, not claimed as a new campaign.

## 16. Feature checkpoint

Audited full feature/source SHA: **3abdf27a3c7411122c3965f01298cd3fe5de3905**. This report is committed separately as `docs(api): record Supabase Gate A preflight and deployment blockers`; actual full documentation/final HEAD is returned in chat after commit (a report cannot contain its own resulting commit SHA). No merge, push or amend.

## 17. Final state

Branch unchanged. After selective documentation commit, exact remaining status is checked to be `?? docs/reports/assets/unrestricted-creative.zip`. Archive and ignored owner .env remain untouched/untracked. Main/origin/main unchanged. No service/runtime configuration or cloud role/setting changed.

## 18. Mandatory stop

**SUPABASE CLOUD WRITES: 0.** All cloud SQL was read-only transaction configuration or SELECT; no DDL/DML, temporary DDL, migration, seed, grant, backup restore or configuration mutation occurred. Gate B is NOT authorized and was not started. Preparation concludes with blockers, not a recommendation to run the local migration command against cloud.

**ADORA PE-01D GATE A — PREFLIGHT COMPLETE / BLOCKERS REMAIN**
