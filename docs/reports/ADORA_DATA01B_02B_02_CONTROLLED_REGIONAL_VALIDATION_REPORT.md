# DATA-01B-02B-02 controlled regional validation

2026-11-27 (Asia/Bangkok). **REGIONAL VALIDATION PASSED - bounded scope only.** Two real-source runs completed under the approved limits and produced deterministic required artifacts. One local checkpoint is authorized after final staging/integrity checks. Its full introducing-commit SHA is reported in the final handoff and external final Git evidence; this document does not embed its own commit hash.

## 1. Baseline and exact implementation delta

Branch `feature/adora-data01-travel-knowledge`; starting HEAD/commit parent `a3fcb8ce82a2431004122e5bc59513fd70f5a9a3`, subject `docs(data): approve nationwide rollout readiness plan`. Initial status contained only the protected untracked archive. Root AGENTS, accepted A2 closure, all four B02B-01 documents and current geometry/scaling/execution-safety modules/tests were reviewed. No unexpected owner changes were present.

No accepted source or historical policy/report was edited. Four new code/test files:

- `tools/travel-data/run_regional.py`: fixed regional run/replay/inspect/scope CLI, durable attempt reservation, one wave admission lock and conditional repeat admission. Exactly attempts1/2; a failed or warning-bearing first attempt cannot be retried or automatically followed by run2.
- `tools/travel-data/travel_data/regional.py`: versioned canonical scope, source/code/georeference contract, worker admission identity, shared geometry orchestration, accounting and read-only replay. Reuses shared_scan, connect/initialize, materialize, indexed_review, publish_partitions, record_partition_failure and accepted COD adapters. Historical WINDOWS is never reassigned; no cached geometry pool is used.
- `tools/travel-data/travel_data/regional_supervisor.py`: Windows process-object monitoring, ownership checks, bounded cancellation, resource admission and telemetry.
- `tools/travel-data/tests/test_regional.py`: thirteen new parameterized cases, including native synthetic geometry, scope/pin tests, actual child identity/timeout/cancel/disk behavior, wrong-identity protection, pre-launch resource rejection and failed-reservation retry rejection.

The fifth proposed commit file is this report. No new library/framework, dependency/lockfile, frontend/backend, migration, .env or operational importer changed. Some orchestration is new to keep byte-pinned historical runners immutable; the expensive scan/join/geometry/publication algorithms are reused rather than copied or refactored.

## 2. Approved scope and immutable identities

Schema `b02b02-geometry-v1`; scope version `b02b02-regional-v1`. Canonical scope uses sorted-key UTF-8 JSON with one LF, via accepted scale.encoded. Unauthorized values/version/extra windows fail equality validation. Window insertion order does not change the digest.

| Processing label | WGS84 [west,south,east,north] |
|---|---|
| VN79 | [106.590,10.836,106.740,10.986] |
| VN04 | [106.181,22.663,106.331,22.813] |
| VN22 | [107.438,20.893,107.588,21.043] |

Scope SHA-256: `99761c0cfc4f7c1a0f2a713df9d9370466df38a1329e751965b265d99eeda152`.

These are processing windows, not verified entrances, tourism destinations or an assignment of each record to the label's province. Source pins, read from authoritative accepted manifest inputs and checked physically:

- PBF `pilot-20261126-c/raw/vietnam.osm.pbf`, 334,185,859 bytes; `57eb223a549739f402c0911ac6db3450470d651e76003c6b2049f34446ba1ccc`.
- COD `data01b01-discovery/boundaries.zip`, 28,415,237 bytes; `0a74e8ee18eb84b21f980fa4bd2a3135d2bc42fbd6e31450472368ff48abe41b`.

Each contract binds those logical paths/hashes, scope/windows, twelve code/policy file hashes (including the new runner/supervisor and historical primitives), sample_only=true and quality_promotion=false. COD source hash and accepted administration code hash bind reference version/repair semantics; boundary evidence is stored with each run. Policy/code identities were frozen before real execution and remained unchanged through both runs.

## 3. Supervisor safety and synthetic evidence

The worker writes PID, Windows creation FILETIME, parent PID, scope digest and random run-specific ownership nonce before processing sources, then waits for supervisor admission. The supervisor opens/retains the worker process handle, validates creation and nonce, and verifies actual process ancestry using Toolhelp. Only then does it admit processing. The Windows venv launcher is explicitly separate: run1 launcher15916 / worker33780; run2 launcher33492 / worker26008. Creation identities are retained externally; no nonce value is needed in this report.

A retained process handle pins the verified process object against PID reuse. Termination rechecks ownership, token, creation and parent relationship; wrong token/creation or unrelated launch identity is rejected. The supervisor never terminates an owner application. Before launch it probes essential APIs, requires >=3GiB available RAM, >=1GiB free disk, allocation reserve and exclusive wave admission; known historical root execution locks with live/uncertain ownership block admission and are never stolen.

Limits unchanged: one worker, peak working set <=2GiB, warning>=1.6GiB, host available floor1GiB, normal work threshold28MiB inside32MiB with4MiB reserve, unchanged SQLite/candidate/geometry/review caps, 300-second run wall gate including startup and source hashing. Total new-wave evidence <=256MiB. Memory warning blocks repeat admission. Cancellation writes a cooperative flag, allows up to2s grace, then may terminate only the verified own worker; hard-stop cleanup time is distinguished from trigger time. No OS hard quota is claimed.

Thirteen new cases plus the inherited99 all passed. New child tests demonstrate normal completion, timeout, cancellation and logical disk cap, retain monitor/failure files, and show a separate controlled process survives rejected termination attempts. Admission tests prohibit launch on insufficient memory/disk, insufficient wave allocation or an increased timeout. Native synthetic fixtures exercise whole cross-tile geometry and both way/relation namespaces, deterministic outputs, corrupt/mismatched replay rejection and read-only verification. Existing tests retain orphan/corrupt/cap/restart/holes/multipart behavior. Failed reservation prevents reusing attempt1 or admitting attempt2; interrupted real execution would stop this wave, preserving evidence for owner review, not silently use historical fixed-scope restart machinery on a new scope.

Synthetic evidence is TEST ONLY. Real raw source pins are never overridden by production CLI options. The initial targeted harness lacked its scratch parent directory; that setup error was corrected before targeted8/full112 passing runs. Style/type issues were corrected before the source freeze. No source fix, optimization or retry occurred after launching the real workload.

## 4. Run admission, results and exact commands

External wave: `F:\Coding\Adora System Mega Project\adora-data-workspace\data01b02b02-regional-v1`.

Run1 preflight: available RAM10,446,848,000 bytes, free disk291,004,899,328 bytes, wave logical evidence120,870,337 bytes. It passed source/code/scope, conflict, monitor and allocation gates. After completion, read-only verification checked outputs and accounting; repeat admission saw RAM10,432,782,336, disk291,569,508,352 and wave125,247,908 bytes. First result had no warning/failure. Only then was run2 launched.

```powershell
services/api/.venv/Scripts/python.exe -B tools/travel-data/run_regional.py run --workspace ../adora-data-workspace --run 1
services/api/.venv/Scripts/python.exe -B tools/travel-data/run_regional.py run --workspace ../adora-data-workspace --run 2
```

Both exited0, supervisor status COMPLETE, reason normal, no cancellation or warning. `attempts.json` contains exactly two COMPLETE reservations; no third run was launched. The durable results/manifests and post-run assertions, not a truncated terminal display of CPU sample arrays, establish acceptance.

## 5. Actual resource measurements

| Run | Wall incl preflight/startup/hash s | Worker processing wall s | OS worker CPU s | OS peak working set bytes | Observed private commit max bytes | Host available minimum bytes | Sampled logical high-water bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 283.960734 | 282.851442 | 260.484375 | 376,057,856 | 996,884,480 | 8,316,940,288 | 4,362,320 |
| 2 | 272.421943 | 271.315207 | 251.859375 | 376,700,928 | 997,531,648 | 10,097,299,456 | 4,348,779 |

Worker internal processing CPU was260.046875 /251.343750 seconds; this excludes startup/hash costs before the worker timer. Complete CLI replay including source hashing took0.515505 /0.507688 seconds; the separately measured artifact-only read-only verify took0.009135 /0.009075 seconds. Do not conflate those timers.

Current working-set observed ranges:32,821,248-376,057,856 and32,374,784-376,700,928 bytes. Both memory peaks leave approximately82.49%/82.46% headroom under2GiB and no1.6GiB warning. Private committed memory is a separate PROCESS_MEMORY_COUNTERS commitment observation, not RSS or an OS private-memory quota.

Coarse host CPU:259 valid >=1s interval samples in run1, mean29.25%, range8.71-53.01%;249 samples in run2, mean22.23%, range7.69-61.12%. Out-of-range/nonpositive deltas are not accepted as utilization; per-row nulls also represent non-CPU-sampling intervals. No synthetic normalization. The workstation was not certified idle or isolated.

Monitor polls nominally every100ms plus work; actual largest gaps0.353556 /0.330921 seconds. Peak-working-set counters retain earlier peaks; short-lived private-memory/file activity may still be missed. Sampled journal/pending high-water1,458,248 bytes both runs; final logical run sizes4,367,804 /4,354,098 bytes. No observed resource-limit overshoot in real runs. Physical allocated storage and physical disk IO are NOT measured; logical file lengths are not those metrics. Supervisor traces, tests and evidence are included in the wave allowance; reconciliation observed129,611,517 bytes before final summary/Git metadata, well below256MiB. Final total is retained in external preservation evidence.

## 6. Source, geometry, province and identity accounting

Both runs have identical accounting:

| Stage / denominator | Observed count |
|---|---:|
| Eligible named way candidates |3981|
| Named relation candidates |160|
| Supported staged relations / unsupported relation dispositions |85 /75|
| Staged ways including additional member ways |4271 =3981 +290|
| Supported relation member references |298|
| Required / resolved node coordinates |54424 /54424|
| Supported complete geometries reconstructed before window filtering |4064|
| Retained source identities |43 ways;0 relations;43 polygons|
| Reconstructed but outside the approved windows |4021|
| Global failure dispositions |77 =75 unsupported +1 missing member +1 unclosed ring|
| Unmerged indexed review pairs |2|
| Distinct retained source identities with >1 tile reference |1|

3981+160 =4064+77 at this named-candidate stage. Reference nodes/member ways support reconstruction; they are not added as POIs or distinct verified real entities. Raw total PBF objects examined were not separately instrumented; candidate counts above describe the eligible named/tag-filtered universe. Failure queues apply before window filtering and are not claimed to be77 failures geographically inside these three windows.

Window counts: VN79=30; VN04=11; VN22=2. These are measured retained geometries, not the historical biased reference-node counts345/127/38. None of the three windows is empty. Four requested owner cells are COMPLETE; zero empty, failed or incomplete partitions. No silent truncation, automatic merge or duplicate output from cross-tile references.

Province point assignments:30 TP. Ho Chi Minh,11 Cao Bang,1 Quang Ninh,1 unresolved. The unresolved row has outside_or_ambiguous with matching_provinces0 in the derived COD reference; it is not forced into VN22 based on its window label. All source geometries remain whole, point-on-surface is not an entrance, unknown monetary values remain null and publication_approved=false. All43 records remain UNASSESSED/reference-only; no R0-R3 promotion or operational UUID allocation.

No relations or multipolygons are retained in these exact windows. Global reconstruction and synthetic fixtures exercise those mechanisms, but this is a real-scope coverage limitation, not evidence of their absence elsewhere. Scope was not enlarged to obtain complex cases.

## 7. Determinism and replay

The four partition payload SHA-256 values match physically across both runs:

| Artifact | Records | SHA-256 |
|---|---:|---|
| `grid1-v1_+106_+10.jsonl` | 30 | `f1fe0cc30775c1f93fca4723b8df3e5548c90fb41310a9c00ba6ee7be36283a7` |
| `grid1-v1_+106_+22.jsonl` | 11 | `eec9947651add7a7f008139c3438d76032b10455473d8bd66e1042df6063ab33` |
| `grid1-v1_+107_+20.jsonl` | 1 | `9eae71df1079ae002351080625d94a373c0dfc5a6b10e4e0464fab60c90f8e91` |
| `grid1-v1_+107_+21.jsonl` | 1 | `84fde589be52b06e1a2e9713efcdf5d2e38260d704ac1a63d05c437b6a56afb6` |

Also identical: spool.sqlite, failures.json, review.json, accounting.json, boundary-evidence.json, partitions.json and materialized.json. Counts, source namespaces, province assignments and contract/scope/policies match. Timers, process identities and monitor traces intentionally differ. Manifests remain COMPLETE_SAMPLE; they are not renamed national manifests.

```powershell
services/api/.venv/Scripts/python.exe -B tools/travel-data/run_regional.py replay --workspace ../adora-data-workspace --run 1
services/api/.venv/Scripts/python.exe -B tools/travel-data/run_regional.py replay --workspace ../adora-data-workspace --run 2
```

Both exited0/replay_identical. Replay rechecks physical source pins and code/scope identities, eligibility, spool and every declared output; existing COMPLETE publication branches verify without rewriting. Inspect is read-only through the accepted R2 classifier. Corrupt or mismatched synthetic output cannot satisfy the contract.

## 8. Regression and evidence

Pre-real gates used the existing Python3.12 environment, no installation:

| Command (after services/api/.venv/Scripts/python.exe -B) | Result |
|---|---|
| `-m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests -q --tb=short --basetemp=EXTERNAL/verification/fixtures --junitxml=EXTERNAL/verification/tests.xml` |112 passed,0 failed/errors/skips;51.44s;exit0|
| `-m ruff check tools/travel-data` |exit0|
| `-m ruff format --check tools/travel-data` |31 files formatted;exit0|
| `-m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data` |30 source files,strict;exit0|
| `tools/travel-data/run.py replay --workspace EXTERNAL --batch pilot-20261126-final-v1` |exit0/replay_identical|
| `tools/travel-data/harden.py replay --workspace EXTERNAL --batch coverage-20261126-final-v2` |exit0/replay_identical|
| `tools/travel-data/run_geometry_r1.py replay --workspace EXTERNAL --run r2-final-01` |exit0/replay_identical|
| Same historical runner, `--run r2-final-02` |exit0/replay_identical|

All99 inherited tests and expected hashes remain unchanged. `verification/commands.json`, full gate-0..7 logs, JUnit and source-freeze.json retain untruncated results. `targeted-02` contains earlier eight-case synthetic probes. No full backend/frontend/database test or production fixture ran.

Real evidence: prelaunch.json; attempts.json; run-01-review.json; run-01-audit.json; each run's identity/admission, worker.log, monitor.jsonl, supervisor.json and data/{scan,plan,metrics,accounting,partitions,materialized,manifest,failures,review,boundary-evidence,phases}.json, SQLite spool and four JSONLs. `summary.json` and replays.json reconcile real measurements. All large/native payloads and tests stay external. Only authored synthetic fixture text, source and this aggregate report enter Git.

## 9. Cap/failure/recovery evidence

No real timeout, cap, warning, cancellation or worker exception occurred. No real failure retry was attempted. Synthetic tests forced timeout, cancellation and disk threshold breach through the supervisor, retained failure evidence and showed only the verified own child could be terminated. Pre-launch resource tests proved no child launch for invalid admission. Existing99 tests preserve staged/checkpoint/orphan/forged-COMPLETE and explicit fresh-run recovery protections.

A failed real attempt would reserve FAILED permanently for this wave and block a repeat/retry; operator review/new authorization is required. No seek-based PBF resume, lock theft, orphan adoption or COMPLETE overwrite is added. Sample resource checks are not OS enforcement, and untested power-loss or unexpected OS-monitor API fault behavior is not certified by these tests.

## 10. Comparison and limitations

Accepted historical R2 windows retained495 geometries with376-390MB peak, ~98s processing. New scope retains43 polygons with376MB peak but271-283s processing. Shared candidate discovery/member/node passes still cover the same pinned source before window filtering. Fewer output rows do not proportionally reduce source work. This is not a controlled CPU ablation: supervision, geographic output scope, timing context and workstation conditions differ. The exact reason for the increased processing cost was not isolated; do not blame regional density or claim a sparse-filter regression from these observations. R5 remains unapproved and no optimization experiment ran.

There is only16.04s /27.58s margin under the300s overall limit. That is a limited observed runtime margin, not national capacity assurance. No genuine cold-cache flush, hard process/file quota, measured physical IO, real stress sample with retained multipart relations, national requested-set coordinator, integrated national node-POI capture or public/commercial licensing clearance was demonstrated.

## 11. B02B-03 recommendation

Regional PASS supports owner review of the measured bounded foundation. **NO-GO for nationwide execution on this evidence alone.** N1-N6 still require explicit decisions: national/source footprint and offshore scope, node/provider integration, coordinator/identity/completeness audit, capacity/CPU strategy, retention/recovery and quality/freshness. The near-budget runtime and absence of retained complex cases should inform that review. Optional R5 CPU profiling/alternatives require separate authorization; none is assumed. L1-L4 public/commercial/redistribution permissions remain unresolved. No automatic B02B-03 start, publication or production import.

## 12. Git and preservation

The approved commit inventory is exactly the four new source/test paths in section1 plus `docs/reports/ADORA_DATA01B_02B_02_CONTROLLED_REGIONAL_VALIDATION_REPORT.md`. Stage explicitly only after mandatory PASS, scan text/secrets, preserve LF working-file bytes with command-local Git settings, verify staged blobs and whitespace, and create one local commit:

`feat(data): validate controlled regional OSM expansion`

The introducing commit's full SHA and exact final status are in the final handoff/external Git evidence. Parent remains a3fcb8ce82a2431004122e5bc59513fd70f5a9a3; no amend/merge/push/branch switch. Historical A2/R1/R2 and B02B-01 documents, original fixed WINDOWS, all11 accepted policy files and immutable batches remain unchanged. Final integrity checks revalidate old/new source and output hashes after staging.

Protected archive remains untracked/unstaged and unchanged, SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`. Expected sole post-commit status: `?? docs/reports/assets/unrestricted-creative.zip`. No new source payload, PBF/COD, SQLite, monitoring trace, credential or environment file is staged.

Supabase/PostgreSQL access/writes=0; Gemini calls=0; external requests/downloads/acquisition=0; nationwide campaign=0; production import=0; migrations/deployments/merges/pushes=0; CPU ablations=0; owner archive/historical batch mutations=0. Exactly two complete approved real-source regional runs; local SQLite and isolated synthetic test children only. No unrelated process terminated.
