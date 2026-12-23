# ADORA PE-01D Gate B — Supabase cloud bootstrap

Date: 2026-11-26, Asia/Bangkok.

## 1. Executive outcome

**ADORA's initial application schema was deployed successfully to the owner-configured Supabase database.** One cloud apply attempt completed, its single migration transaction committed, and a fresh read-only connection independently verified the resulting schema.

| Acceptance item | Observed result |
|---|---|
| PostgreSQL / PostGIS | 17.12 / 3.3.7, PostGIS remains in extensions |
| Connection | Owner-configured Session pooler, port 5432, strict TLS verify-full |
| Alembic revision | **0002_atelier**, exactly one version row |
| Business table set | **30 expected tables**, no extra/missing application tables |
| Mapped columns | **272**, schema audit passed |
| Critical ownership foreign keys | **8** audited composite FKs passed |
| Critical audited indexes | **10** passed |
| Geography / spatial index | Geography POINT/SRID4326 reflected correctly; ix_places_location_gist valid and ready |
| Immutable triggers | Both expected triggers enabled and verified |
| Business rows | **0 in every one of the 30 tables** |
| Protected metadata | Pre/post object inventory and catalog-definition digests equal |
| Apply attempts / committed transactions | **1 / 1**, no retries or rollback/recovery attempt |
| Backup / restore rehearsal | **Not performed**, explicitly accepted by the owner |
| Gemini / seed imports / frontend changes | **0 / 0 / 0** |

This verifies cloud schema deployment and bounded read-only spatial/metadata access. It does not claim full application integration, live planning, credential least-privilege completion or recovery readiness.

## 2. Git baseline and release

Branch: `feature/adora-pe02-gemini-atelier-api`.

- Initial HEAD: `7d1edb46ca1997cd4b29fc3d5b87ce5f14900383`.
- Deployment implementation/release commit: **`c7b352314cb906162593bd9b9ec89c4e5208024d`**, `fix(db): bind owner-approved initial bootstrap exception`.
- Report checkpoint: the separate commit adding this report, discoverable with `git log -1 --format=%H -- docs/reports/ADORA_PE01D_GATE_B_SUPABASE_CLOUD_BOOTSTRAP_REPORT.md`; its full SHA/final HEAD is returned in the handoff after commit. It does not change the recorded executed release.

The PE-02 and PE-02L-R2 history is preserved; R2 ancestry was checked. No branch switch, merge, fetch, push, history rewrite or global Git change occurred. Main/origin/main remained outside this change. Initial tracked tree was clean; the only untracked path was the protected owner archive. Root AGENTS and the accepted Gate A/A2 reports were reviewed.

## 3. Explicit owner authorization and no-backup decision

Authority is the Lead Developer's **2026-11-26 PE-01D Gate B instruction in this session**, authorizing the initial base → 0001_adora → 0002_atelier bootstrap and explicitly accepting execution without backup or restore rehearsal.

Recorded truthfully in the manifest and execution result:

```json
{
  "backup_performed": false,
  "owner_accepted_no_backup_risk": true,
  "approval_reference": "ADORA-PE01D-GATE-B-OWNER-2026-11-26"
}
```

`backup` remained null. No Backup object, archive, restore report, successful restore claim or owner digital signature was fabricated. The owner instruction supplies authority. A **real executor-generated HMAC** sealed the exact execution manifest under a fresh process-only secret to satisfy the existing runner's integrity protocol; this MAC is not represented as a cryptographic signature produced by the owner. The secret was not persisted, printed, passed in command arguments or written into .env.

No separate waiver phase or further approval request was introduced. Normal deployments still require real backup/restore evidence.

## 4. Focused runner change and guard tests

Only two existing source/test files changed:

- `services/api/app/infrastructure/cloud_bootstrap.py`: added the typed InitialBootstrapNoBackup acceptance contract, exact target/CA/approval constants, dated expiry and conditional no-backup acceptance after all normal authorization/artifact checks. The execution result reports the two truthful risk fields.
- `services/api/tests/test_cloud_bootstrap.py`: retained all original 22 cases and added 17 focused acceptance/mismatch tests.

There is no generic force/disable-safety flag. This path requires the specific approval reference, literal true risk acceptance/false backup claim, matching release in the manifest and acceptance record, pinned cloud fingerprint and CA hash, PostgreSQL17.12/PostGIS3.3.7, exact base-to-0002 scope and absent schema/history. It expires at **2026-11-26 17:00 UTC / 2026-11-27 00:00 Asia/Bangkok**. Each normal authorization also retains its maximum 15-minute validity; the actual execution authorization used a 10-minute validity and a fresh nonce.

The CLI, canonical SQL/Python migrations, local Alembic env/attestation guards and compatibility adapter were not changed. Existing release cleanliness, artifact checksums, strict TLS, exact compatibility transformation, advisory lock, transaction ownership and pre-commit schema audit remain enforced. Once schema/history exists, this initial-bootstrap path rejects further deployment rather than adopting/resetting it.

Offline/local checks before committing the release:

| Check | Actual result |
|---|---|
| Focused cloud-bootstrap tests | **39 passed in 6.88s**, 0 failed/skipped |
| Full Python suite | **421 passed in 24.08s**, 0 failed/skipped |
| Ruff app/tests/scripts | PASS |
| Strict mypy app | PASS, 68 files |
| Strict mypy new runner/tests scope | PASS, 2 files |
| Staged diff/check and explicit path review | PASS; only runner/test changes |

The local campaign used verified task-owned tmpfs PostgreSQL17.0/PostGIS3.4.3 in extensions and Redis on loopback, with committed disposable attestation. It exercised existing restricted-role migrations, schema/history conflict rejection, concurrency and rollback, plus new guard rejection for wrong target/version/CA/release/range/environment/state flags, missing risk acceptance, wrong reference/signature, expired exception and contradictory backup evidence. Normal no-backup rejection and backup-tampering tests remain passing. These were **not production pytest executions**.

## 5. Target identity, certificate and immutable artifacts

Sanitized target fingerprint:

`acc193f0e6eb49d192c23c778cf0f8c9da2099fef4f821748f4545678069b28b`

Owner-supplied CA: `F:\Coding\Adora System Mega Project\supabase-security\supabase-ca.crt`.

CA SHA-256: `700723581420dd1ac98fd7e9ac529f0ef210eadcaf87fc868a3ad7d114c2f3b7`.

Strict read-only TLS verification succeeded before implementation and again immediately before apply. The runner used SUPABASE_DATABASE_URL privately, normalized its URI driver in memory to Psycopg3, and did not replace ordinary DATABASE_URL or modify root .env. No connection URI, host/project identifier, username, password or key is included here.

The four unchanged canonical SHA-256 values use the accepted CRLF-to-LF checkout normalization only:

| Artifact | SHA-256 |
|---|---|
| infrastructure/db/sql/0001_adora_baseline.sql | b28d2c1877dc88adef6b04c1e424ef324308897ca5a1aba1b92c6254a7f56fe9 |
| services/api/alembic/versions/0001_adora_baseline.py | 6dd49c8b2f6d8d6ed0eff2f5acbb71de80135ca181482da3145d8afbbffc22b3 |
| infrastructure/db/sql/0002_atelier_and_provenance.sql | 9b3c54cba413fe5ab304e5e7685c1134c1e6e8b135528872c3d8108b47e5413a |
| services/api/alembic/versions/0002_atelier_and_provenance.py | faacb9bd935447294595332c93a5b8fd01fd1a62d0a2c95c40adebcf00bbe87e |

Exact executed manifest SHA-256: **`42ff7f5186abf79a7c6f65b10b5dce2cf31daee077a2130b3fc0dec75eb55c66`**.

## 6. Execution and transaction result

The external one-attempt driver reused the committed CLI and created a durable attempt reservation before invoking apply. It neither defined a competing SQL workflow nor changed the application target. The attempt reservation time was **2026-11-26 07:40:43 UTC / 14:40:43 Asia/Bangkok**; fresh post-deployment evidence was saved by **07:41:10 UTC / 14:41:10 Asia/Bangkok**. These times bound execution/verification, not an exact measured SQL transaction duration.

Executed controlled action, with actual external file arguments and no credentials on the command line:

```powershell
.\services\api\.venv\Scripts\python.exe services/api/scripts/supabase_bootstrap.py --mode apply --connection session --ca-file "F:\Coding\Adora System Mega Project\supabase-security\supabase-ca.crt" --manifest "F:\Coding\Adora System Mega Project\pe01d-gate-b-20261126\approved-manifest.json" --authorization "F:\Coding\Adora System Mega Project\pe01d-gate-b-20261126\authorization.json"
```

The process-only integrity secret is intentionally omitted. The driver captured sanitized CLI output and did not automatically retry.

Before migration: same target/version/namespace, adora absent and public.alembic_version absent, observed through live read-only transactions. During apply: the runner acquired advisory transaction lock **7549210831701**, revalidated these conditions under the lock, and used one explicit SQLAlchemy/Alembic transaction with statement timeout30s and lock timeout3s.

Canonical execution was **base → 0001_adora → 0002_atelier**. The exact single search-path statement became `SET search_path TO adora, public, extensions`; one and only one transformation was required. Pre-existing PostGIS remained in extensions; the canonical IF NOT EXISTS statement did not reinstall or relocate it. No stamp/create_all/reset/SQL Editor import was used.

The actual schema audit and protected object inventory comparison passed **before commit**. The CLI returned exit0 and:

```json
{
  "status": "applied",
  "connection": "session",
  "result": {
    "revision": "0002_atelier",
    "table_count": 30,
    "committed": true,
    "backup_performed": false,
    "owner_accepted_no_backup_risk": true
  }
}
```

No cloud SQL error, ambiguous commit, retry, downgrade or recovery operation occurred.

## 7. Fresh read-only post-deployment audit

A separate new verify-full connection used SET TRANSACTION READ ONLY, 5s statement timeout, 2s lock timeout and application/public/extensions search path. It independently observed adora/history present and returned:

`SchemaAuditResult(table_count=30, revision='0002_atelier', checked_columns=272, checked_foreign_keys=8, checked_partial_indexes=10)`.

The reflected set exactly matches the ORM registry. All 30 business-table row counts were zero. Constraint catalog totals: **97 CHECK, 43 foreign-key, 30 primary-key and 29 unique constraints**. These are observed totals; the existing audit verifies its defined critical constraints and metadata rather than claiming a new exhaustive behavioral test of every constraint on production.

Both geography columns retain POINT/SRID4326 metadata. The expected GiST index **ix_places_location_gist** is valid and ready. The baseline contains one GiST index; no new destination-center index was invented. A SELECT-only ST_Distance call on identical synthetic geography points returned **0.0**.

Enabled immutable triggers:

- itinerary_revisions → immutable_itinerary_revision, enabled O.
- pricing_profiles → immutable_pricing_profile, enabled O.

Trigger definitions passed the existing audit's BEFORE UPDATE/DELETE/function checks. No production mutation probe was used to test rejection behavior; those behavioral tests ran locally.

## 8. Protected Supabase schemas and cloud write scope

| Digest | Before | After |
|---|---|---|
| Object inventory | bd6fad041a6a5d4360fd0ec2b3eafbb3115bf5291c3b322cb48904783f22072c | same |
| Additional catalog definitions | 9eee1f16f641acbd02b2360e20a7597a8ceb975d3abfe8a5ef49f7900ed1ab02 | same |

The runner compared namespaces, relations, types and routines outside adora, excluding only the intended Alembic public objects, before committing. The independent read-only driver additionally compared schema ownership/ACLs, relation ownership/ACLs/RLS flags, routine metadata/source hashes, triggers, constraints and extension metadata. Raw protected function bodies/definitions were not persisted. No unexpected difference was observed.

These are catalog comparisons, not a complete hash/export of all Supabase-managed row data or every server property. The committed migration files contain no business INSERT/UPDATE/DELETE or seed import; no managed data mutation was requested or executed by the deployment workflow. External concurrent workloads are not certified absent by these observations.

Actual committed cloud write scope: **one application bootstrap transaction**, creating adora, the 30 canonical tables and their columns/constraints/indexes, the append-only trigger function/two triggers, and Alembic's public version table/supporting objects and revision tracking. No existing Supabase-managed schema object was intentionally changed, and no change was detected in the compared catalog inventory/definitions. Business row writes: **0**. Alembic performed its normal version-row bookkeeping. A per-statement write counter was not instrumented; no exact SQL-write count is invented.

## 9. Evidence, limitations and final repository state

Sanitized external evidence is retained at `F:\Coding\Adora System Mega Project\pe01d-gate-b-20261126`: before.json, approved-manifest.json, authorization.json, durable attempt.json, execution.json and after.json, plus the one-attempt driver. This is deployment evidence, not a backup. The MAC secret was process-only and is not in these files. The driver rejects an existing attempt reservation and is not to be rerun automatically.

The task-owned local tmpfs containers/ephemeral credentials are cleaned up after verification; no persistent volume or unrelated service is removed. Local regression logs remain outside Git in the existing A2 scratch directory under gate-b-prefixed names. The CA and protected owner archive were not modified or staged.

Only the two focused source/test paths and this report belong to this checkpoint. Canonical migrations, accepted frontend/Atelier, Gemini provider, travel-data contracts, booking logic, dependencies, .env and historical reports remain unchanged. No application service was deployed or switched to cloud DATABASE_URL. No new runtime role, grant, Data API exposure or least-privilege configuration was created.

The owner accepted proceeding without a backup; no recoverable backup/restore capability was established by this deployment. Runtime credential separation and actual API-to-cloud application integration remain future authorized work. Schema deployment must not be mistaken for populated tourism data, application authentication E2E or Gemini planning E2E.

After the separate report commit, the branch is unchanged and the tracked tree is verified clean. Exact remaining status:

```text
?? docs/reports/assets/unrestricted-creative.zip
```

The archive SHA-256 remains `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`, matching preflight. The full report commit SHA/final HEAD is returned in chat after commit; a report cannot contain its own resulting commit SHA. No push, merge, application deployment or PE-03 work occurred.

**ADORA PE-01D GATE B — SUPABASE CLOUD SCHEMA DEPLOYED**
