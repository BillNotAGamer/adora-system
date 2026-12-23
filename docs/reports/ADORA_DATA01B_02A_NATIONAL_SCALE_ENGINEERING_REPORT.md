# ADORA DATA-01B-02A — National-scale engineering

2026-11-26. **PARTIAL ENGINEERING / FURTHER HARDENING REQUIRED.** A working disk-staging and coarse-checkpoint prototype was implemented and measured offline. National way/relation reconstruction, per-partition scheduling and indexed entity resolution are not complete. No nationwide campaign or B02B execution readiness is claimed.

## 1. Git and workspace baseline

Repository F:\Coding\Adora System Mega Project\adora-system; branch feature/adora-data01-travel-knowledge; initial and final HEAD `311a070c98d747a34aabac8b7ba009c17f14e09f`. Initial status was only the protected untracked archive. No branch change, staging, commit, merge, push or destructive Git operation occurred. Root AGENTS and accepted closure/report, mapping, gap analysis, registries and pipeline modules were consulted. Existing56 tests and dependencies were preserved.

## 2. Accepted inheritance

Both accepted batches replayed identically before new implementation. Parent curated digest remains `2410c2acc940b22b1e36f7ddf79508b2863f4a0697988404360ab34d801a3ef2`; final manifest remains `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`. Accepted1141 source records/1139 entities,120 R0/1013 R1/6 R2/0 R3 entities,1133 assigned/8 unresolved province records and9 ambiguous pairs are unchanged. No new benchmark observation is appended to them.

## 3–5. Bottlenecks, alternatives and decision

Existing geometry extraction performs three source decode passes and retains national dictionaries of way/member/node data; node extraction also collects before sampling. Normalization/resolution materializes lists, and same-name/proximity review is quadratic. FullJSON serialization creates additional copies. Historical1.827GB native peak is not a national budget guarantee. Existing freshness/source constraints remain valid and untouched.

[Architecture specification](../data/DATA01B_02A_NATIONAL_SCALE_ARCHITECTURE.md) compares in-memory, native partition streaming and disk-backed staging. Chosen direction: shared source scan with SQLite local intermediate files, stable identity ordering and atomic JSONL publication. It uses existing Python/OSM/Shapely libraries and stdlib SQLite, without installing dependencies. No Spark, Kafka, distributed service or competing backend is introduced.

## 6–8. Partitions, implementation and resource controls

New `travel_data/scale.py` provides stable half-open1-degree grid ownership from complete point-on-surface geometry, references to intersected tiles, exact source namespaces, indexed observations/conflicts, canonical JSONL, checksummed coarse checkpoints, lock exclusion and fail-closed caps. It does not clip geometry or infer an entrance. Province identity remains a separate COD enrichment boundary. New `benchmark_scale.py` scans nodes for three fixed windows in one PBF decode pass and reuses only retained complete geometries.

Final preflight saw12.456GB available RAM and289.431GB free disk. Budget:2GiB sampled process peak, one job/native pool1,5000 observations,32MiB run files,64KiB record and64-cell fanout limits. Disk checks permit small overshoot and memory checks are not OS hard limits; these must be hardened before national execution. FAILED/INCOMPLETE_CAP do not represent complete coverage. No all-province tourism inventory was acquired.

## 9–11. Checkpoints, identity and serialization

RUNNING → CHECKPOINTED → COMPLETE records input/implementation/policy identity, counts, failure, checksums and last successful checkpoint. Exclusive locks prevent duplicate workers. Atomic binary writes fsync then replace; pending files are not accepted. Completed resume verifies source/output/intermediate hashes. Interrupted staging restarts only its bounded run; a post-rename/pre-checkpoint orphan requires operator inspection. This is not seekable national extraction or a durable multi-partition scheduler.

One canonical source identity retains all conflicting observations in digest order, with a review flag. Source and entity counts are not equated. No cross-source strong-ID merge or independent verification promotion occurs. The existing conservative resolver remains unchanged; scalable indexed strong-ID/proximity candidate review is deferred.

New canonical UTF-8/LF JSON utilities are tested against CRLF/LF fixtures; physical hashes remain distinct while logical serialization agrees. Historical byte hashes/policy files remain strict and untouched. Absolute input paths and physical SQLite version sensitivity prevent claiming fully portable checkpoint resume; those limitations are explicit, not bypassed.

## 12. Source policy

The architecture includes a source-policy matrix for internal research, public display, derived database and commercial publication. ODbL, per-provider CDLA/Apache/CC0, COD-AB CC BY3.0 IGO and first-party annotations retain separate scopes and restrictions. No legal consultation, source refresh or public redistribution clearance is claimed.

## 13–14. Actual bounded benchmarks

See [resource report](../data/DATA01B_02A_RESOURCE_BENCHMARK.md) for all commands, source hashes, hardware, repeated runs and limitations. Final sample-03:

- Hanoi dense785 nodes; nonpilot Kon Tum29; coastal Hoi An343;540 complete cached geometry observations. Total1697 retained source identities,81564 filtered national nodes examined, no duplicate/conflict observations in the real sample.
- Processing6.4379553s, CPU8.640625s, peak67,936,256 bytes; SQLite1,961,984 bytes; JSONL2,945,504 bytes. Completed resume0.3060614s including input rehash.
- Output SHA256 `2c8af5924d5f167a1836f2d866eca3bf80eccaae02dff288fcde5a7159b91f97` identical in all three engineering runs. Final code identity belongs to sample-03; earlier run checkpoints are retained, not rewritten.
- One PBF node decode pass plus full source hashing. Physical disk I/O/cold-cache behavior and actual per-checkpoint overhead were not instrumented. Synthetic100-write atomic checkpoint microbenchmark:0.1788254s total. No speedup factor versus the different accepted geometry/enrichment workload is asserted.

## 15. Tests and verification

Executed project-local Python commands:

```powershell
services/api/.venv/Scripts/python.exe -m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests -q
services/api/.venv/Scripts/python.exe -m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests/test_scale.py -q --junitxml=../adora-data-workspace/data01b02a-national-engineering/failure-tests.xml
services/api/.venv/Scripts/python.exe -m ruff check tools/travel-data
services/api/.venv/Scripts/python.exe -m ruff format --check tools/travel-data
services/api/.venv/Scripts/python.exe -m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data/benchmark_scale.py tools/travel-data/harden.py tools/travel-data/export_hardening.py tools/travel-data/extract_nodes.py tools/travel-data/extract_geometry.py tools/travel-data/collect_boundaries.py tools/travel-data/run.py tools/travel-data/travel_data tools/travel-data/tests
services/api/.venv/Scripts/python.exe tools/travel-data/run.py replay --workspace ../adora-data-workspace --batch pilot-20261126-final-v1
services/api/.venv/Scripts/python.exe tools/travel-data/harden.py replay --workspace ../adora-data-workspace --batch coverage-20261126-final-v2
git -c safe.directory='F:/Coding/Adora System Mega Project/adora-system' diff --check
```

Full focused suite: **72 passed** (all56 accepted tests plus16 new), no failures/skips;1.24s. New suite separately16 passed,0.77s; JUnit retained externally. Ruff passes; format22 files already formatted; strict mypy20 source files pass. No existing assertion was removed or weakened. Initial new-code typing/style defects were repaired before the final benchmark.

Tests cover namespace/ownership/multipart/order, conflicting observations, provenance/unknown prices, interruptions before checkpoint/during staging/before publication, atomic checkpoint failure, corrupt/missing state, wrong input/policy/adapter, locking, cap failure, empty/completed resume, orphan output and historical versus canonical newline bytes. Failure fixtures are synthetic, not real records or production seeds. Benchmark resume revalidated checksums; no second source decode pass occurred. Full application tests were unnecessary because accepted application code/dependencies were untouched.

## 16–17. Source inventory and integrity

Only new source files: `tools/travel-data/travel_data/scale.py`, `tools/travel-data/benchmark_scale.py`, `tools/travel-data/tests/test_scale.py`. Four new documents: this report and architecture/resource/B02B contract under docs/data. No accepted source file was edited, including README or existing policy modules. No immutable batch/output checksum was changed. No dependencies or shared application lock changed.

External evidence root: `F:\Coding\Adora System Mega Project\adora-data-workspace\data01b02a-national-engineering`. Includes sample-01/02/03 plans, SQLite staging, output JSONL, checkpoints, metrics, failure-tests.xml and synthetic checkpoint overhead artifacts. No full geometry/source library was duplicated into Git. The32MiB budget applies per sample run, not the retained historical source workspace.

Protected archive remains untracked, unstaged and SHA256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`. Runtime application/PostgreSQL database connections, Supabase writes, Gemini calls, external requests, downloads, migrations, deployments, imports and commits are zero. Embedded SQLite staging-file handles were used as documented; they are not cloud/application database connections.

## 18–19. Risks and B02B readiness

**Not ready to execute B02B.** [Proposed execution contract](../data/DATA01B_02B_EXECUTION_CONTRACT.md) requires disk-backed national geometry joins, partition-level scheduling/offset recovery, indexed entity review, province enrichment integration, measured hard cancellation/disk high-water controls, logical path mapping, source/license review and explicit owner authorization. The current geometry-pool JSON reader is bounded only because the retained pilot pool is small. National complexity cannot be extrapolated from these measurements. New stages are unassessed, never R2/R3, and carry no national quality or public-use claim.

## 20. Final gates and Git status

| Gate | Result |
|---|---|
| A architecture |PASS for a documented prototype direction and explicit national gaps|
| B engineering |PARTIAL: working disk staging/coarse recovery; national joins/indexed resolution/per-partition scheduling deferred|
| C benchmarks |PASS for bounded samples, not complete national processing|
| D regression |PASS for focused/static checks and accepted replay|
| E safety |PASS within declared local-file staging scope; no cloud/application DB/network operations|
| F preservation |PASS; accepted HEAD/source/batches/archive retained, nothing staged or committed|

Expected final status, verified at handoff:

```text
?? docs/data/DATA01B_02A_NATIONAL_SCALE_ARCHITECTURE.md
?? docs/data/DATA01B_02A_RESOURCE_BENCHMARK.md
?? docs/data/DATA01B_02B_EXECUTION_CONTRACT.md
?? docs/reports/ADORA_DATA01B_02A_NATIONAL_SCALE_ENGINEERING_REPORT.md
?? docs/reports/assets/unrestricted-creative.zip
?? tools/travel-data/benchmark_scale.py
?? tools/travel-data/tests/test_scale.py
?? tools/travel-data/travel_data/scale.py
```
