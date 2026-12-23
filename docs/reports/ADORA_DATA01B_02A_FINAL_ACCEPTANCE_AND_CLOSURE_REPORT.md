# DATA-01B-02A final acceptance and local closure

Date: 2026-11-27, Asia/Bangkok.

## 1. Acceptance verdict

**ACCEPTED AND LOCALLY CLOSED - bounded engineering foundation.** The introducing commit for this report is the authorized A2/R1/R2 checkpoint. Its full SHA and post-commit status are recorded in the final handoff and external closure evidence; a commit cannot contain its own hash. Retrieve it with `git log -1 --format=%H -- docs/reports/ADORA_DATA01B_02A_FINAL_ACCEPTANCE_AND_CLOSURE_REPORT.md`.

All mandatory bounded acceptance checks passed. No implementation repair, new feature, new full-source benchmark, dependency installation, branch switch or historical-report edit was performed in closure. The only new repository file is this report. The accepted memory-for-CPU trade-off is recorded explicitly below.

**Acceptance does not authorize DATA-01B-02B, nationwide extraction, production import, public publication or redistribution.** No national resource/completeness or cold-cache certification is made.

## 2. Starting Git baseline

Repository: `F:\Coding\Adora System Mega Project\adora-system`; branch `feature/adora-data01-travel-knowledge`; starting HEAD `311a070c98d747a34aabac8b7ba009c17f14e09f`, subject `feat(data): harden Vietnam pilot coverage and entity verification`. Its parent is `4e54e353c61605b995c2a19136b997f55037d9b0`.

Starting status exactly matched the sixteen authorized untracked files listed in section 14, plus `docs/reports/assets/unrestricted-creative.zip`. No tracked or staged differences. Root AGENTS.md applies; no additional tools/docs AGENTS.md was found. All eight A2/R1/R2 documents and all eight source/test files were reviewed. No unexpected owner changes were discovered.

The closure snapshot records all original 16 working-file physical hashes and lengths, original Git status and archive hash. Source hashes also match the frozen final R2 source inventory. Historical A2/R1 document hashes match the pre-R2 preservation snapshot; both R2 documents match the final R2 integrity evidence. Historical descriptions of missing features remain unchanged as stage-specific evidence.

## 3. Complete A2/R1/R2 inventory

| Files | Role and stage |
|---|---|
| `travel_data/scale.py` | A2 canonical UTF-8/LF encoding, streamed physical hashes, atomic checkpoints, grid ownership, namespaced identities and SQLite observation staging |
| `benchmark_scale.py` | A2 three-window node scan plus retained cached-geometry demonstration; kept as historical bounded prototype, not the real reconstruction adapter |
| `tests/test_scale.py` | Sixteen A2 cases/parameterizations: ownership, namespaces, deterministic conflicts, caps, corruption, coarse restart, atomic publication and newline distinctions |
| `travel_data/geometry_spool.py` | R1 three-pass disk-backed reconstruction, indexed review and per-owner publication; R2 sparse membership/resource/fault hooks |
| `run_geometry_r1.py` | R1 real retained-source run/replay orchestration; R2 fixed-source contract, telemetry, read-only inspect and explicit fresh-run restart |
| `tests/test_geometry_spool.py` | Ten R1 cases/parameterizations, including native synthetic joins, missing nodes, holes/multipart, indexed ordering, partition resume and resource failures |
| `travel_data/execution_safety.py` | R2 Windows worker telemetry and read-only recovery classifier |
| `tests/test_execution_safety.py` | Seventeen R2 subprocess/CLI cases; six self-exit fault boundaries, cap/cancellation, explicit restart, corruption, orphan and active-lock checks |
| Five `docs/data` files | A2 architecture/resource benchmark, historical B02B proposal and R1/R2 resource/recovery specifications |
| Three historical `docs/reports` files | A2 partial prototype findings, R1 reconstruction hardening and R2 measured safety results |

Source paths in this table are relative to `tools/travel-data`. Exact individual document paths are listed in section 14. Closure adds only this seventeenth text file.

## 4. Architecture decision and trade-offs

Accept shared streaming passes with a stdlib SQLite intermediate spool, deterministic whole-geometry ownership and canonical JSONL partition outputs. Keep embedded staging separate from application/PostgreSQL persistence. Do not replace it with a distributed stack or one national PBF scan per province.

The original A2 benchmark uses a different node-plus-cached-geometry workload: its roughly 68MB peak is not comparable with the R1/R2 reconstruction workload. R1/R2 reconstruct complete supported ways/relations from actual retained PBF references in three shared passes. All use the same three windows; province enrichment is independent of processing tile and operational destination identity.

R2's sparse Python membership substantially lowers observed resident memory at the cost of approximately 3.9x runtime. This trade-off is accepted for this bounded foundation only; it is not the final nationwide performance decision. One worker, the original 2GiB preliminary process budget, 32MiB logical file envelope and 4MiB reserve remain unchanged.

## 5. Actual source-code review findings

- `shared_scan` stages named ways/relations, member ways and referenced node coordinates in separate SQLite tables; the node count is checked before creating its Python membership collection. `SparseIds` uses a frozenset and returns rejection for nonmembers through supported SimpleHandler callbacks. Source order is retained.
- `reconstruct`/`way_geometry` resolve complete references from disk with the accepted geometry helpers. Missing members/nodes and unsupported/invalid geometry get explicit source-ID/reason records. Full geometry is never clipped or called a verified entrance. Multipart/hole tests are preserved.
- `ownership` assigns one half-open one-degree owner using point-on-surface and retains intersected tile references. Node/way/relation source namespaces remain distinct. Shared QID/name/proximity candidates never auto-merge or count as independent evidence.
- `indexed_review` uses the name/category/spatial and QID indexes through explicit indexed UNION queries and deterministic ID ordering, with a 10,000-pair cap. It discovers review candidates, not certified distinct real entities.
- The accepted COD adapter is reused unchanged. The 34-unit reference, An Giang repair evidence, separate province identity and 60m boundary ambiguity rule remain. Representative-point assignment is not a claim about every part of a cross-province polygon.
- `encoded` uses sorted keys, compact UTF-8 JSON, finite numbers and one explicit LF. Physical input/code/SQLite hashes are distinct from canonical logical JSON digests; historical expectations are never normalized away.
- Partition publication uses fsynced pending output, checksum-bearing CHECKPOINTED state, atomic rename and then COMPLETE state; the sample manifest is last. A crash after rename leaves an unaccepted orphan. Replay verifies eligibility/contracts/artifact hashes before checking completed outputs.
- `inspect_run` is read-only and never removes a lock or adopts an orphan. `--restart-from` requires explicit authorization, fresh destination identity, unchanged input/policy/window/schema, a non-COMPLETE source and absent verified lock owner. It restarts from the beginning, not a PBF seek offset, and preserves all old files.
- Normal CLI budgets cannot be raised by diagnostic flags. Native source worker pool remains one. Sampled resource checks are not OS enforcement. Unsupported per-record geometry dispositions are separate from global INCOMPLETE_CAP failures; COMPLETE_SAMPLE is not an exhaustive national inventory.

No material integrity/safety/correctness defect was identified within the accepted bounded scope. Current source corresponds to final R2. Older A2/R1 statements about absent native joins/province/indexing/recovery or native filtering describe those historical stages; they are reconciled here rather than rewritten.

## 6. Memory root-cause evidence

Retained unmodified-code `r2-profile-01` reproduces a 1,926,643,712-byte peak before boundary loading, in the referenced-node stage. The isolated construction experiment uses the exact same 54,424 retained node IDs in separate children:

| Structure | Working-set increase | Construction time |
|---|---:|---:|
| Native IdFilter | 1,708,773,376 bytes | 0.346151s |
| Python frozenset | 1,896,448 bytes | 0.002941s |

Verified retained evidence: `r2-baseline/phases.json`, `actual-filter-allocation.json` and final-run phases/metrics. The native implementation's storage layout was not reverse-engineered; single-ID probes do not justify a largest-ID/dense-bitset formula. The measured same-ID-set allocation is the basis for attributing the dominant memory reduction.

After hardening, source-stage peak is about 126MB; accepted COD JSON/GEOS loading raises the peak to 376-390MB. Private committed memory is larger than resident working set. Process-phase counters cannot allocate every byte among Python, native decoding, GEOS and allocator retention.

## 7. R1/R2 benchmark reconciliation

No new full real-source benchmark was run during closure. Each of the five retained complete real-sample manifests and all referenced output files was checked physically. R1 manifest policy hashes match the pre-R2 code snapshot; final R2 policy hashes match current source. The A2 sample-03 adapter/policy, cached pool, PBF, SQLite intermediate and JSONL also verify, but its different workload remains separate.

| Retained run | Peak working-set bytes | Headroom under 2GiB | Elapsed seconds | Process CPU seconds | Runtime / R1-05 |
|---|---:|---:|---:|---:|---:|
| r1-geometry-05 | 1,926,967,296 | 10.2686% | 24.924126 | 25.546875 | 1.0000x |
| r1-geometry-06 | 1,926,529,024 | 10.2890% | 24.871216 | 25.578125 | 0.9979x |
| r2-profile-01 | 1,926,643,712 | 10.2837% | 24.982023 | 25.359375 | 1.0023x |
| r2-final-01 | 389,984,256 | 81.8399% | 97.563146 | 97.421875 | 3.9144x |
| r2-final-02 | 376,164,352 | 82.4835% | 98.079607 | 99.359375 | 3.9351x |

Both final R2 runs exceed 80% observed headroom. Recomputed elapsed ratios are **3.9144x / 3.9351x**. Final source/geometry/accounting scope is identical, not reduced to gain memory. R2 file high-water observations remain approximately 5.43MB, with sampled journal/pending peaks approximately 1.46MB; the spool is 4,734,976 bytes in every run.

Windows worker GetCurrentProcess telemetry is accepted. The R2 launcher-PID memory/IO samples and invalid high-frequency host-CPU samples were explicitly excluded in the original report; closure does not rehabilitate them. The separate run-02 observer identified the actual worker through its lock PID and confirms 376,164,352 bytes. No OS-enforced limit, physical disk-I/O accounting, measured cold cache, perfectly matched host contention or national resource guarantee is claimed.

## 8. Output determinism and hash verification

PBF physical SHA-256: `57eb223a549739f402c0911ac6db3450470d651e76003c6b2049f34446ba1ccc` (334,185,859 bytes).

COD ZIP physical SHA-256: `0a74e8ee18eb84b21f980fa4bd2a3135d2bc42fbd6e31450472368ff48abe41b` (28,415,237 bytes).

All final-v2 manifest's 31 referenced inputs and both accepted batches' output inventories physically match their recorded hashes. All eleven immutable policy files match both their working bytes and accepted HEAD Git blobs. Accepted parent manifest SHA remains `96c2d4c1a7ca1c373ad99634e2216b326925fc776749b0a3d63fc51de8090a94`; final-v2 manifest remains `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`. Parent curated logical digest remains `2410c2acc940b22b1e36f7ddf79508b2863f4a0697988404360ab34d801a3ef2`.

Five partition payloads match byte-for-byte across R1-05, R1-06, unmodified-code profile and both final R2 runs:

| Artifact | Records | Physical SHA-256 |
|---|---:|---|
| `grid1-v1_+105_+20.jsonl` | 73 | `607d9dc6a8a4b05de6fb5507fd72ce5e6a74557d6abff96632917c03d458b6b9` |
| `grid1-v1_+105_+21.jsonl` | 339 | `e4599f02b9523d5bdabe235f68540ea90486b4e0e466db276d01110496556fa3` |
| `grid1-v1_+107_+14.jsonl` | 3 | `ccfdc688bb6a30aa90bb8ae0204f6cd1388ca875d304d7dfc5fbe76a2dd02ff4` |
| `grid1-v1_+108_+14.jsonl` | 5 | `b8bbdd2ef160d8ec86b1b73ef4dfea62aac3eb1d94648c3822c520bcf15f5307` |
| `grid1-v1_+108_+15.jsonl` | 75 | `19668480713a76f200587407fa8592e1dcedf957bf6b3e4e91e7bf1b47c12b4d` |

SQLite spool, failure/review queues and boundary evidence are also byte-identical across the five runs. R2 ledgers match each other; old R1 contracts intentionally differ by code version. Timers/telemetry/whole manifests are not expected identical.

Counts independently reconciled from retained JSONL, metrics and ledgers: 4,064 reconstructed geometries before filtering; 495 source identities (481 ways, 14 relations), 485 polygons/3 multipolygons/7 lines, five owners, eight unmerged review pairs, one unresolved province. Province counts: Hanoi 412, Da Nang 74, Quang Ngai 8, unresolved 1. All retained rows remain UNASSESSED, price null, entrance unverified and publication unapproved. The 75 earlier unsupported relations plus two reconstruction failures remain traceable in the 77-record failure queue. No records were added to the accepted 1,141-record pilot.

## 9. Crash/recovery evidence

Original `r2-verification/tests.xml` and closure JUnit both show 99 tests, zero failures/errors/skips. Retained and newly rerun native synthetic CLI cases cover six self-exit-93 boundaries: initialized, discovery-complete, scan-checkpoint, materialized, partition-pending and partition-renamed. They compare inspection hashes before/after, retain stale locks/old staging, reject missing authorization, complete a new synthetic restart, replay it, and reject overwriting/restarting COMPLETE output.

Pending and renamed-orphan dispositions are distinct. An orphan is never adopted automatically. Corrupt output/checkpoint/pending bytes and a forged completion wrapper over a capped partition are rejected. An active PID is conservatively rejected; unknown/legacy or reused lock owners require review, not theft. Read-only recovery inspection was repeated on retained crash artifacts without altering them.

Five real-source probe directories retain exactly their original artifact hashes: `r2-real-crash-01` (self-exit93 after committed discovery), `r2-real-way-cap-01`, `r2-real-disk-cap-01`, `r2-real-cancel-01`, `r2-real-restart-cap-01` (the latter four exit1). None has an accepted manifest. The real-source explicit restart intentionally caps early; it is **not** a completed real-source restart. Completed restart is demonstrated synthetically; two complete real-source runs establish repeatable fresh processing cost. No extra process termination or real-source run was added during closure. No power-loss durability claim follows.

## 10. Resource caps and incomplete-run safety

Normal thresholds remain: 6,000 named ways, 256 named relations, 256 members/relation, 4,096 references/way, 200,000 referenced nodes, 16,384 relation references, 64-cell geometry fanout, 65,536 encoded bytes/record, 10,000 review pairs; one worker. SQLite page cap is 24MiB with a 2MiB cache. The run's 28MiB normal-work threshold reserves 4MiB within the 32MiB logical envelope; free-disk checks require 128MiB. Memory ceiling remains the original 2GiB.

Nine parameterized full-CLI tests exercise lowered way/relation/member/node/reference/record/fanout/file limits and cancellation. Global cap failures are INCOMPLETE_CAP with incomplete accounting and no manifest; cancellation is FAILED. Existing tests retain over-budget memory/space/disk checks. Per-record policy exclusions remain explicit and do not certify exhaustive geometry coverage.

The original actual-28MiB CLI fixture reached 29,361,608 bytes, overshooting its work threshold by 1,480 bytes before failing below 32MiB. It is logical sparse-file length, not allocated disk blocks. Journals/pending writes may appear between samples. No hard memory/file quota or instantaneous cancellation guarantee is asserted; smaller future guard intervals alone would not create one.

## 11. Current regression commands/results

All commands used `services/api/.venv/Scripts/python.exe -B` from the repository. New artifacts are isolated in external `data01b02a-national-engineering/closure-20261127`; historical evidence was not overwritten. No dependencies were installed.

| Command after Python executable | Actual result |
|---|---|
| `-m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests -q --tb=short --basetemp=EXTERNAL/closure-20261127/fixtures --junitxml=EXTERNAL/closure-20261127/tests.xml` | Exit0; **99 passed, 0 failed, 0 skipped, 0 errors; 32.89s** |
| `-m ruff check tools/travel-data` | Exit0; all checks passed |
| `-m ruff format --check tools/travel-data` | Exit0; 27 files already formatted |
| `-m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data` | Exit0; strict checking, 26 source files |
| `tools/travel-data/run.py replay --workspace EXTERNAL --batch pilot-20261126-final-v1` | Exit0; replay_identical |
| `tools/travel-data/harden.py replay --workspace EXTERNAL --batch coverage-20261126-final-v2` | Exit0; replay_identical |
| `tools/travel-data/run_geometry_r1.py replay --workspace EXTERNAL --run r2-final-01` | Exit0; replay_identical |
| Same, `--run r2-final-02` | Exit0; replay_identical |

Full, untruncated command/stdout/stderr/exit records: external `commands.json`, `gate-0.log` through `gate-7.log` and JUnit. Independent integrity/recovery checks: `integrity.json`, `historical-source-reconciliation.json`, `recovery-review.json`. One initial audit printed Vietnamese names to cp1252 after all assertions had succeeded and exited1 during console encoding; its saved evidence was independently rechecked successfully using ASCII-safe output. It is not represented as a clean command exit.

Tracked/staged Git whitespace checks and per-added-file checks are required before the commit. The closure staging record documents their actual results and exact blob hashes. No assertion/test was removed, weakened or skipped. No full application regression was needed because accepted application code and dependencies are unchanged.

## 12. Remaining performance/operational limitations

No broad geographic workload/capacity campaign, exhaustive nested-relation support, national count completeness, real Windows/Linux replay or cross-version SQLite byte portability was established. Whole-file native work can outlast sampled checks. Failed source staging is reconstructed in a fresh run; there is no seek-based mid-PBF resume. This is an approved safe fallback, not an unresolved defect in itself.

The CPU trade-off needs a separate nationwide performance decision. External monitoring must follow actual worker PIDs and use validated host-CPU intervals for future comparisons. No automatic stale-lock cleanup/orphan adoption, backup cleanup or destructive recovery is included. Power failure, directory durability, disk worst-case overshoot and hard quotas remain unproven beyond the recorded process-exit/observed samples.

Source licenses remain distinct: OSM/Geofabrik ODbL, Overture provider-specific terms, COD CC BY3.0 IGO and field-scoped first-party annotations. No fresh legal research or public/commercial/derived-database clearance is asserted. Commit content contains authored tests, implementation, aggregate measurements and documentation only; raw PBF/COD/HTML/SQLite/third-party datasets stay outside Git.

## 13. B02B contract reconciliation and prerequisites

The old `DATA01B_02B_EXECUTION_CONTRACT.md` remains historical and explicitly unauthorizing. Its requirements reconcile as follows:

| Old requirement | Final A2/R1/R2 position | Outstanding national requirement |
|---|---|---|
| 1 source-policy decisions | Metadata/limitations preserved | Owner decisions on scope and display/derived/commercial rights remain |
| 2 disk-backed way/member/node join | Implemented, real pinned source, bounded three-window output | Wider bounded stress validation, unsupported geometry policy and national completeness |
| 3 partition checkpoints/shared source scan/recovery | Five partition ledgers, checksum contracts, inspect and authorized fresh-run restart implemented | National scheduling/traversal/retention decisions; no offset seek is required for the accepted fallback |
| 4 indexed deterministic review | Implemented on actual sample, no auto-merge or promotion | Wider cardinality/conflict validation and national review throughput |
| 5 COD integration | Implemented, 34-unit reference, repair and ambiguity evidence preserved | Broader boundary cases and per-province completeness reporting |
| 6 national scope/traversal/quotas | Stable owner tiles/references; sample-only flags enforced | Explicit owner authorization and an approved national scope/budget |
| 7 snapshot/network policy | Pinned sources and replays verified offline | New releases/external requests need separate authorization |
| 8 resource/cancellation/overshoot | >80% observed memory headroom, CLI caps/crashes/cancellation and sampled disk evidence | Wider stress/capacity tests, accepted monitoring/enforcement policy and CPU strategy |
| 9 final manifests | Source/policy/artifact bindings and sample failure/quality visibility implemented | National requested/completed scope and per-province/source/category completeness |
| 10 immutable replay/relocation | Physical hashes strict; logical source mapping and synthetic relocation tested | Cross-OS/library identity and any new release policy remain explicit |
| 11 national acceptance | 99 tests and bounded integrity/recovery gates pass | Exhaustive national accounting and independent source-policy review remain |

B02B prerequisites are decisions and separately authorized verification, not hidden A2 implementation work. No R2/R3 promotion, operational Destination UUID allocation, importer, live Catalog publication, Supabase/Gemini access or acquisition campaign is authorized by this checkpoint.

## 14. Exact authorized commit inventory

Exactly seventeen UTF-8 text files; no directories staged wholesale:

```text
docs/data/DATA01B_02A_NATIONAL_SCALE_ARCHITECTURE.md
docs/data/DATA01B_02A_R1_RESOURCE_AND_RECOVERY_EVIDENCE.md
docs/data/DATA01B_02A_R2_RESOURCE_RECOVERY_GATE.md
docs/data/DATA01B_02A_RESOURCE_BENCHMARK.md
docs/data/DATA01B_02B_EXECUTION_CONTRACT.md
docs/reports/ADORA_DATA01B_02A_NATIONAL_SCALE_ENGINEERING_REPORT.md
docs/reports/ADORA_DATA01B_02A_R1_HARDENING_REPORT.md
docs/reports/ADORA_DATA01B_02A_R2_EXECUTION_SAFETY_REPORT.md
tools/travel-data/benchmark_scale.py
tools/travel-data/run_geometry_r1.py
tools/travel-data/tests/test_execution_safety.py
tools/travel-data/tests/test_geometry_spool.py
tools/travel-data/tests/test_scale.py
tools/travel-data/travel_data/execution_safety.py
tools/travel-data/travel_data/geometry_spool.py
tools/travel-data/travel_data/scale.py
docs/reports/ADORA_DATA01B_02A_FINAL_ACCEPTANCE_AND_CLOSURE_REPORT.md
```

The first sixteen existed untracked at acceptance start; the final path is this new report. Full staged diff, name/status list, size inventory, credential-pattern scan and individual SHA-256/blob comparisons are recorded in the external closure evidence. Small authored TEST ONLY OSM strings are synthetic fixtures, not acquired source payloads. No protected archive, raw HTML, PBF, boundary library, SQLite file, cache, environment file or external benchmark artifact belongs to the commit.

## 15. Protected archive

`docs/reports/assets/unrestricted-creative.zip` remains owner-owned, untracked, unstaged and unchanged. SHA-256 before acceptance and again at closure:

`ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`

It was read only for hashing; never staged, moved, overwritten or deleted.

## 16. Non-destructive integrity evidence and staging representation

No accepted source, policy, manifest, batch, historical engineering report or application file was modified. The R2 baseline snapshot's only two historical source differences are the already approved R2 runner/spool changes; all final R2 source bytes match their frozen benchmark identities. Accepted policy blobs in HEAD and their physical working-file hashes are exact. All sixteen pre-existing work files remain byte-identical to the acceptance snapshot.

The system Git setting is `core.autocrlf=true`; all sixteen work files have LF bytes and no matching attribute rules. Staging is command-local with `core.autocrlf=false` to preserve exact bytes, without changing local/global configuration. Staged/new commit blobs must equal every working file physically. No checksum exception, reserialization, newline normalization or policy regeneration is permitted. Future checkouts must preserve these byte-sensitive policies or expect strict replay rejection; cross-platform logical serialization does not waive raw hashes.

Safety scope for this closure: Supabase writes=0; application database connections=0; Gemini calls=0; external network requests=0; acquisition=0; importer=0; migrations=0; deployments=0; nationwide extraction/B02B implementation=0; archive mutations=0; historical batch mutations=0. Local SQLite test/replay activity is permitted. There is exactly one authorized local Git checkpoint, no amend/merge/push/history rewrite.

## 17. Final closure status

Technical acceptance is bounded to the implemented foundation, with the limitations and B02B prerequisites above. The authorized commit subject is:

`feat(data): establish bounded nationwide processing foundation`

Parent must remain `311a070c98d747a34aabac8b7ba009c17f14e09f`; branch remains `feature/adora-data01-travel-knowledge`. The single commit's full SHA and verified seventeen-file inventory are in the final handoff and external `closure-20261127` Git evidence. No source changes were introduced to obtain acceptance.

The only permitted post-commit working-tree entry is:

```text
?? docs/reports/assets/unrestricted-creative.zip
```

Final Git verification must establish that exact state, empty staged/tracked diffs, unchanged eleven policy blobs and unchanged archive hash. If the commit or any mandatory gate fails, no successful Git closure is implied by this report alone.
