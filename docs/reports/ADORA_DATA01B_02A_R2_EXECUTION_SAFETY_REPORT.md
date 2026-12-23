# ADORA DATA-01B-02A-R2 ? execution safety report

Date: 2026-11-27 (Asia/Bangkok).

## Verdict and bounded scope

**ADORA DATA-01B-02A-R2 ? EXECUTION SAFETY READY FOR ACCEPTANCE REVIEW**

The tested three-window foundation meets the proposed 20% observed working-set headroom target, preserves byte-identical retained geometry output, and demonstrates fail-closed CLI crash/cap handling. This is acceptance-review readiness for this bounded sample only. It is not B02B authorization, national scalability proof, production readiness or public redistribution clearance.

The memory improvement has a substantial measured CPU/time cost: approximately 98 seconds instead of 25 seconds. No hard Windows Job Object or filesystem quota was installed. Sampled checks remain advisory fail-closed controls with possible overshoot. These trade-offs require owner review before wider workloads.

## 1. Baseline and preservation

Branch: `feature/adora-data01-travel-knowledge`. Starting and final HEAD: `311a070c98d747a34aabac8b7ba009c17f14e09f`. The accepted DATA-01B-01 closure is already at that HEAD. Nothing was staged. Starting status contained the twelve expected A2/R1 work files plus the separate protected archive; no unexpected tracked/staged changes were present.

Read root AGENTS.md, A2 engineering/architecture/resource reports, R1 hardening/resource/recovery evidence, B02B contract and the current scale/spool/runner/tests. No nearer tools/docs AGENTS.md was found. A new external `r2-baseline/files.json` captured physical hashes of 30 existing engineering documentation/Python files before edits. Final comparison: 28 unchanged; only the two explicitly scoped pre-existing untracked implementation files, `run_geometry_r1.py` and `travel_data/geometry_spool.py`, changed. All pre-existing test files and A2/R1 documents remain byte-identical. The tracked Git diff is empty.

The archive `docs/reports/assets/unrestricted-creative.zip` remains untracked and unstaged, with SHA-256:

`ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`

Accepted DATA-01A and DATA-01B-01 replays passed before edits and after source hardening. The accepted 1,141-source-record / 1,139-entity dataset was not rebuilt, extended or overwritten.

## 2. Retained source identity and workload

| Input | Physical SHA-256 | Bytes |
|---|---|---:|
| `pilot-20261126-c/raw/vietnam.osm.pbf` | `57eb223a549739f402c0911ac6db3450470d651e76003c6b2049f34446ba1ccc` | 334,185,859 |
| `data01b01-discovery/boundaries.zip` | `0a74e8ee18eb84b21f980fa4bd2a3135d2bc42fbd6e31450472368ff48abe41b` | 28,415,237 |

The runner physically verifies both pins before run/replay. PBF snapshot remains `2026-11-24T21:21:23Z`; COD v02 remains the accepted 34-unit CRS84 reference, with the accepted boundary repair/60m ambiguity policy. No accepted DATA-01A/B-01 source-policy bytes or accepted batch manifests were rewritten; new R2 implementation hashes intentionally differ from R1.

Unchanged windows: Hanoi `[105.75,20.95,105.90,21.10]`; Kon Tum `[107.95,14.25,108.05,14.40]`; Hoi An `[108.25,15.82,108.40,15.95]`. One shared three-pass way/relation/node join per run; no province-by-province scans, node-only substitution, altered filters or reduced sample. A physical input-hash read is additional to the three decode passes. No national campaign occurred: discovery traverses the pinned PBF internally, then retains only the same bounded windows.

## 3. Measured root cause and minimal change

An instrumented **unmodified R1** run, `r2-profile-01`, reproduced 1,926,643,712-byte peak working set and all reference counts. Wrapper instrumentation sampled Windows `GetProcessMemoryInfo` before/after native source processors and each runner phase; raw events are in `r2-baseline/phases.json`. Peak rose during the referenced-node stage, before COD loading. This diagnostic run is separate from the two final hardened runs.

An isolated allocation experiment constructed each membership structure in its own child from the exact 54,424 retained node IDs (range 75,216,875?14,408,135,500), with no PBF scan:

| Structure | Working set before | Working set after | Increase | Construction seconds |
|---|---:|---:|---:|---:|
| Installed native `osmium.filter.IdFilter` | 37,679,104 | 1,746,452,480 | 1,708,773,376 | 0.346151 |
| Python `frozenset` | 37,863,424 | 39,759,872 | 1,896,448 | 0.002941 |

`r2-baseline/actual-filter-allocation.json` preserves full samples. Earlier single-ID probes at 100 million and one billion each allocated about 4.2 MB natively; they do **not** establish a simple largest-ID/dense-bitset formula. The actual distributed ID-set experiment establishes the dominant observed allocation. The native storage layout itself was not inspected or reverse-engineered. Do not extrapolate a universal per-ID memory cost.

Change: replace the member-way and node native `IdFilter` with `SimpleHandler` callbacks using immutable sparse membership. The installed SDK's callback behavior was tested locally; `True` rejects a nonmember. Source order, geometry reconstruction, three decode passes, node/way/relation namespaces and all 82 inherited assertions remain intact. Count referenced nodes in SQLite before allocating their Python ID collection. No external library or dependency changed.

### Phase attribution, first final run

These are process-level snapshots/cumulative OS peaks, not exact ownership accounting for individual Python/GEOS objects. SQLite's configured page cache is 2 MiB; source/geometry lists are bounded as before. Native decoding, Python allocation, allocator retention and GEOS cannot be fully separated from these counters alone.

| Phase | Elapsed s | Current working set | Cumulative peak | Private committed bytes |
|---|---:|---:|---:|---:|
| initialized | 0.028 | 32,604,160 | 32,604,160 | 21,475,328 |
| discovery-complete | 10.601 | 40,665,088 | 122,822,656 | 29,110,272 |
| members-complete | 19.954 | 41,881,600 | 125,538,304 | 30,556,160 |
| sparse-node-filter-after | 19.979 | 49,598,464 | 125,538,304 | 38,502,400 |
| nodes-complete | 93.170 | 72,196,096 | 125,538,304 | 58,380,288 |
| boundaries-complete | 96.029 | 139,960,320 | 389,984,256 | 758,583,296 |
| materialize-complete | 96.680 | 143,355,904 | 389,984,256 | 762,089,472 |
| review-complete | 96.688 | 143,372,288 | 389,984,256 | 762,089,472 |

The source-stage peak is now about 126 MB. The final working-set peak occurs during accepted COD JSON/Shapely loading, while private committed memory remains larger than resident working set. Materialization/review/publication do not raise that peak. No speculative boundary-loader rewrite was introduced after the headroom target was met.

## 4. Final repeatability and resource evidence

Exactly two new final hardened real-source runs: `r2-final-01`, `r2-final-02`, executed sequentially using frozen hashes of all Python source/test files. No source/policy changes occurred between them. All processes completed with exit 0; no safety termination occurred. Cache state was uncontrolled/warm-cache eligible, not claimed cold. No competing benchmark was launched.

Environment: Windows 11 build 26100, AMD64, Python 3.12.3 from `services/api/.venv`, Intel i7-12700H, 20 logical processors. Starting available memory was 15,294,873,600 / 15,269,113,856 bytes; post-run free disk 288,683,945,984 bytes. Hardware CIM lookup was denied; processor identity was read from the local registry without elevation or OS changes.

| Run | Elapsed s, excluding startup/input hash | Process CPU s | Peak working-set bytes | Headroom under 2 GiB |
|---|---:|---:|---:|---:|
| r1-geometry-05 | 24.924126 | 25.546875 | 1,926,967,296 | 10.27% |
| r1-geometry-06 | 24.871216 | 25.578125 | 1,926,529,024 | 10.29% |
| r2-profile-01 | 24.982023 | 25.359375 | 1,926,643,712 | 10.28% |
| r2-final-01 | 97.563146 | 97.421875 | 389,984,256 | 81.84% |
| r2-final-02 | 98.079607 | 99.359375 | 376,164,352 | 82.48% |

Relative to the same-session unmodified profile, working-set peaks fell about 79.8% and 80.5%; elapsed time rose about 290.5% and 292.6%. The sparse Python per-entity callbacks add substantial CPU cost, particularly the node pass (~73?74s versus the original native-filter stage). Small instrumentation/publication overhead also differs, so do not attribute every millisecond solely to filtering. These are two bounded observations, not national performance guarantees.

| Resource | Final 01 | Final 02 |
|---|---:|---:|
| External elapsed, including startup/hash | 98.118798s | 98.661952s |
| SQLite spool | 4,734,976 bytes | 4,734,976 bytes |
| 20ms sampled logical file high-water | 5,432,304 bytes | 5,432,282 bytes |
| Sampled journal + pending-file high-water | 1,458,283 bytes | 1,458,248 bytes |
| Runner logical file high-water | 5,429,206 bytes | 5,429,184 bytes |
| Replay, including startup/hash | 0.503720s | 0.503541s |

### Instrumentation limitations discovered and retained

The external launcher's `Popen.pid` identified Windows' small venv redirector, not the actual Python worker. Its ~6MB memory and process-I/O samples are **invalid for worker attribution and excluded**. In-worker telemetry/metrics call `GetCurrentProcess`, yielding the actual worker's OS peak counter. A separate observer attached to the PID recorded by the worker's execution lock during run 02 and confirmed the exact 376,164,352-byte peak (`r2-final-02-worker-monitor.json`). Run 01 has in-worker OS telemetry, not a claimed independent full-lifetime external worker trace.

The launcher monitor's directory-size samples are valid for the named run directories. They are observations, not a hard quota; transient files shorter than the 20ms interval can be missed. Its high-frequency `GetSystemTimes` CPU samples produced invalid maxima of 400%/700%; those utilization readings (including the raw ~9.9%/10.1% arithmetic means) are **not accepted workstation-utilization evidence**. Raw samples remain available. Actual worker process CPU time above is valid (roughly one core's work); matched workstation contention is not independently certified. Physical disk I/O/allocated blocks were not measured. No normalized substitute or fabricated utilization was introduced.

## 5. Source/geometry accounting and checksum comparison

All final counts equal both R1 reference runs and the diagnostic unmodified profile:

- 3,981 named candidate ways; 160 candidate relations; 290 additional member ways.
- 54,424 referenced and resolved nodes; three decode passes.
- 4,064 reconstructed geometries before window filtering; 495 retained identities (481 ways / 14 relations).
- 485 Polygon, 3 MultiPolygon, 7 LineString; five owner partitions.
- Eight unmerged review pairs; one unresolved province. Province counts: Hanoi 412, Da Nang 74, Quang Ngai 8, unresolved 1.
- 77 traceable failure dispositions: 75 unsupported relation/member cases, one missing member way and one unclosed ring. The materialization counter reports two geometry failures; the earlier 75 are separately recorded during discovery.

The five output payload files are byte-identical across R1-05, R1-06, the original-code diagnostic profile, and both final R2 runs. SQLite spool, failures, review pairs and boundary audit files are also byte-identical across those runs. R2 partition ledgers match each other; their embedded code/policy contract intentionally differs from R1. Timer/phase/resource files and whole manifests are not expected byte-identical.

| Owner artifact | Records | SHA-256 (both R2 runs and R1 references) |
|---|---:|---|
| grid1-v1_+105_+20.jsonl | 73 | `607d9dc6a8a4b05de6fb5507fd72ce5e6a74557d6abff96632917c03d458b6b9` |
| grid1-v1_+105_+21.jsonl | 339 | `e4599f02b9523d5bdabe235f68540ea90486b4e0e466db276d01110496556fa3` |
| grid1-v1_+107_+14.jsonl | 3 | `ccfdc688bb6a30aa90bb8ae0204f6cd1388ca875d304d7dfc5fbe76a2dd02ff4` |
| grid1-v1_+108_+14.jsonl | 5 | `b8bbdd2ef160d8ec86b1b73ef4dfea62aac3eb1d94648c3822c520bcf15f5307` |
| grid1-v1_+108_+15.jsonl | 75 | `19668480713a76f200587407fa8592e1dcedf957bf6b3e4e91e7bf1b47c12b4d` |

Every retained row was checked for unique namespaced identity, `quality=UNASSESSED`, `price_vnd=null`, `entrance_verified=false`, `publication_approved=false`. No R2/R3 promotion, price inference or Catalog publication occurred. The R2 sample's eight review pairs are distinct from the accepted pilot's nine ambiguous pairs.

## 6. CLI recovery, crash and orphan decisions

New read-only `inspect` mode classifies incomplete source scans, checksum-bound materialized staging, valid pending partitions, renamed-before-checkpoint orphans, corrupt artifacts and verified COMPLETE outputs. It never steals a lock, opens SQLite for writing, finalizes an orphan or changes any inspected byte. Inspection snapshots before/after are equal in subprocess tests and real-source probes.

An explicit `run --restart-from OLD --authorize-restart --run NEW` helper performs a fresh checksum-verified three-pass reconstruction in a new directory. It rejects an existing destination directory, COMPLETE source run, missing operator flag, mismatched source/policy/window/schema identity, and live/uncertain/reused lock PIDs. It preserves the old directory and lock. Native Windows process queries distinguish terminated processes from still-live process objects. Unknown historical lock formats require review; no automatic deletion is available.

No seek-based mid-PBF resume is promised or required. No incomplete spool is adopted. For valid pending or orphan output, the supported operational path is review and an explicitly identified fresh run. This intentionally prioritizes integrity over avoiding a repeated scan.

Actual isolated child `os._exit(93)` crashes were exercised through the CLI at initialized, committed discovery, source checkpoint, materialized staging, pending partition and final-rename-before-COMPLETE boundaries. Finally/atexit cleanup did not run; locks and failure artifacts remained. All six tests inspected without mutation, rejected missing restart authorization, completed a fresh synthetic reconstruction, replayed it, and rejected overwriting/restarting the completed run. Synthetic successful restart processing was 0.120?0.128 seconds; these tiny TEST ONLY fixtures are not real-source throughput measurements.

The same retained real PBF was also interrupted after committed first-pass discovery: `r2-real-crash-01`, exit 93, ~11.475s including startup/hash/inspection. It remains RUNNING, locked and without a completion manifest. Read-only inspection reports `INCOMPLETE_SOURCE_RESTART_NEW_RUN`; the actual exited worker is absent. A real explicit fresh restart (`r2-real-restart-cap-01`) verified the unchanged source/policy identity and restarted from the beginning, then intentionally hit the zero-way diagnostic cap (exit 1, ~4.969s). It did not adopt old staging or modify the original crash directory. A third complete real-source reconstruction was not run: the two allowed final runs already measured the full repeated-scan cost (~98s). Completed restart is proven with native synthetic CLI fixtures, not falsely claimed for that capped real-source restart.

Atomic publication remains pending fsync ? hashed CHECKPOINTED ledger ? rename ? COMPLETE ledger; manifest is last. A renamed orphan never becomes accepted automatically. This tests process interruption, not power failure or complete filesystem crash durability.

## 7. Caps, disk reserve and failure evidence

Normal limits remain 2 GiB process peak, 32 MiB logical files/run with 4 MiB reserve, SQLite max 6,144 pages (24 MiB), one worker; free-disk guard requires at least 128 MiB. No budget was silently increased. Partition writing now checks resource guards between records and after publication. Guard high-water is recorded before a cap exception so the observed failing size is retained.

Full-CLI synthetic tests lower each of these thresholds to force rejection: named-way count, relation count, relation members, referenced nodes, way references, output-record bytes, geometry/tile fanout and disk budget; cancellation is tested independently. Lowered diagnostics cannot raise normal caps and require a new `r2-*` identity. All capped runs lack a manifest and have INCOMPLETE_CAP partitions with `candidate_counts_complete=false`; cancellation produces FAILED. A deliberately forged completion manifest over a capped partition is rejected. Existing resource helper tests still exercise >2GiB memory, low free disk, normal disk threshold, cancellation, geometry/index fanout and corruption.

A separate full-CLI fixture exercised the **actual 28MiB work threshold**, not just a lowered threshold: a test-only sparse logical-length staging file plus plan reached 29,361,608 bytes, **1,480 bytes above 29,360,128**, then failed closed below the 32MiB total envelope. This is logical file-size accounting, not 28MiB physical disk allocation. The reserve accommodated failure metadata; this is not proof of a hard maximum overshoot under arbitrary future writes.

Real pinned-source CLI probes:

| Run | Exit | Result |
|---|---:|---|
| `r2-real-crash-01` | 93 | First-pass process death; no completion; stale lock retained |
| `r2-real-way-cap-01` | 1 | Zero-way diagnostic cap; INCOMPLETE_CAP (~5.027s including inspection) |
| `r2-real-disk-cap-01` | 1 | Lowered file budget; INCOMPLETE_CAP (~0.749s) |
| `r2-real-cancel-01` | 1 | Cancellation; FAILED (~0.731s), normal lock cleanup |
| `r2-real-restart-cap-01` | 1 | Explicit fresh restart, then cap; original failure evidence unchanged |

No cap probe is counted as COMPLETE_SAMPLE or national coverage. Sampled cancellation/resource checks cannot guarantee instantaneous interruption inside arbitrary native work. No Job Object, process-priority change, administrative privilege or OS configuration modification was used.

## 8. Verification commands and actual results

Python below always means `services/api/.venv/Scripts/python.exe`. Full logs/exit records: external `r2-verification/commands.json`, `gate-0.log` through `gate-5.log`, `tests.xml`; final sample replay records: `r2-summary/replays.json`.

| Command | Exit | Result |
|---|---:|---|
| `python -B -m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests -q --tb=short --basetemp=EXTERNAL/r2-verification/fixtures --junitxml=EXTERNAL/r2-verification/tests.xml` | 0 | **99 passed, 0 failed, 0 errors, 0 skipped; 30.70s** |
| `python -B -m ruff check tools/travel-data` | 0 | All checks passed |
| `python -B -m ruff format --check tools/travel-data` | 0 | 27 files already formatted |
| `python -B -m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data` | 0 | Strict typing, 26 source files |
| `python -B tools/travel-data/run.py replay --workspace EXTERNAL --batch pilot-20261126-final-v1` | 0 | replay_identical, before and after edits |
| `python -B tools/travel-data/harden.py replay --workspace EXTERNAL --batch coverage-20261126-final-v2` | 0 | replay_identical, before and after edits |
| `python -B tools/travel-data/run_geometry_r1.py replay --workspace EXTERNAL --run r2-final-01` | 0 | replay_identical, 0.503720s |
| Same, `--run r2-final-02` | 0 | replay_identical, 0.503541s |
| `git diff --check`; `git diff --cached --check` | 0 / 0 | Empty tracked/staged diff; no whitespace errors |

All 82 existing tests/physical test-file hashes are preserved. Seventeen new parameterized subprocess cases cover the actual changes. Initial new-harness runs exposed a subprocess import-path error and then the Windows exited-process-object ambiguity; both were corrected without changing old assertions. Those failed development artifacts remain in `r2-tests-01/02`; `r2-tests-03` passed all 17 new cases before the final full 99-test run.

Untracked R2 text files were additionally checked with Git no-index whitespace checking and direct review. Git no-index returns 1 for differing added content even without whitespace errors; its empty diagnostic output is not misrepresented as exit 0. Git warned that a future checkout could convert LF to CRLF. No staging/normalization occurred. Physical code/policy hashes remain exact and intentionally fail closed across incompatible line endings. A later Git-closure checkpoint must revalidate raw policy bytes; R2 does not change historical newline/hash expectations.

Accepted parent curated semantic digest remains `2410c2acc940b22b1e36f7ddf79508b2863f4a0697988404360ab34d801a3ef2`; final-v2 manifest physical SHA remains `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`. Historical batches were never rebuilt or overwritten.

## 9. Exact repository changes and external evidence

Changed relative to the starting untracked implementation snapshot:

1. `tools/travel-data/run_geometry_r1.py`: inspection/restart/diagnostic CLI, code-pinned R2 contract, telemetry, checksum-bound materialized checkpoint, stronger replay eligibility and resource checks.
2. `tools/travel-data/travel_data/geometry_spool.py`: sparse membership filters, preallocation count cap, phase callbacks, lowered diagnostic caps, publication fault boundaries/guards and pre-failure high-water recording.

New R2 files:

3. `tools/travel-data/travel_data/execution_safety.py`: Windows in-worker memory telemetry and read-only recovery classifier.
4. `tools/travel-data/tests/test_execution_safety.py`: 17 subprocess/CLI cases and conspicuous synthetic-only child fixture harness.
5. `docs/data/DATA01B_02A_R2_RESOURCE_RECOVERY_GATE.md`.
6. `docs/reports/ADORA_DATA01B_02A_R2_EXECUTION_SAFETY_REPORT.md` (this report).

All other pre-existing untracked work remains preserved. No tracked application source, accepted backend/frontend, migration, dependency/lockfile, root environment file or accepted DATA-01A/B-01 source-policy file changed.

All new external evidence is under `F:\Coding\Adora System Mega Project\adora-data-workspace\data01b02a-national-engineering\`:

- `r2-baseline/`: before-edit snapshot, original-code phase profile, allocation microtests and final-run driver source.
- `r2-profile-01/`: original-code diagnostic full same-window run.
- `r2-tests-01/02/03/`: retained development harness failures and targeted passing tests; no historical run overwritten.
- `r2-verification/`: final 99-test logs/JUnit, all CLI fixture crash/cap/restart artifacts and quality/replay logs.
- `r2-final-01/`, `r2-final-02/`: exactly two final real-source outputs, phase measurements, contracts and complete manifests.
- `r2-final-*-process.log`, `r2-final-*-monitor.json`, run-02 worker observations: raw monitors, including explicitly excluded launcher/CPU samples.
- `r2-real-failure-evidence/` plus the five named `r2-real-*` run directories: actual real-source interruption, capped restart and failure probes.
- `r2-summary/`: machine-readable comparison, exact partition/input/output hashes, environment, replay timings and final integrity results.

No large evidence, third-party payload, fixture PBF or SQLite database was added to Git.

## 10. Remaining B02B prerequisites and acceptance boundary

1. Owner acceptance of the memory-for-CPU trade-off and separate B02B scope authorization.
2. Wider explicitly bounded workload validation with unchanged resource ceilings or a separately reviewed budget; no national time/memory projection follows from these samples.
3. Correct worker-PID-aware external resource monitoring and coarse/validated host CPU measurement before future comparative campaigns; retain current in-worker telemetry. Hardware/sandbox limitations must remain visible.
4. An agreed operational policy for manual review, failed-run evidence retention and cost of fresh PBF restart. No automatic orphan acceptance, stale-lock deletion or in-place scan resume.
5. Decide whether future workloads need actual OS memory/disk enforcement; current sampled guard plus observed >80% headroom is evidence only for this scope.
6. Revalidate physical policy hashes and accepted replays at any future Git checkpoint; no silent LF/CRLF normalization.
7. Preserve separate ODbL/Overture provider/COD CC BY3.0 IGO/annotation obligations. This phase performs no new license research or publication clearance.
8. Keep sample records UNASSESSED; independent R2 review, R3 eligibility, operational destination UUID assignment and production import remain separate approvals.

Safety counts: **Supabase writes=0; application DB connections=0; Gemini calls=0; external network requests/downloads=0; nationwide acquisition campaigns=0; migrations=0; deployments=0; production imports=0; Git staging/commits/merges/pushes/branch switches=0; accepted batch mutations=0.** Local isolated SQLite operations occurred as authorized. No owner application or unrelated process was interrupted. Diagnostic processes exited themselves; benchmark workers exited normally.

## 11. Final Git state

HEAD remains `311a070c98d747a34aabac8b7ba009c17f14e09f` on `feature/adora-data01-travel-knowledge`. Staged and tracked diffs are empty. Exact `git status --short -uall`:

```text
?? docs/data/DATA01B_02A_NATIONAL_SCALE_ARCHITECTURE.md
?? docs/data/DATA01B_02A_R1_RESOURCE_AND_RECOVERY_EVIDENCE.md
?? docs/data/DATA01B_02A_R2_RESOURCE_RECOVERY_GATE.md
?? docs/data/DATA01B_02A_RESOURCE_BENCHMARK.md
?? docs/data/DATA01B_02B_EXECUTION_CONTRACT.md
?? docs/reports/ADORA_DATA01B_02A_NATIONAL_SCALE_ENGINEERING_REPORT.md
?? docs/reports/ADORA_DATA01B_02A_R1_HARDENING_REPORT.md
?? docs/reports/ADORA_DATA01B_02A_R2_EXECUTION_SAFETY_REPORT.md
?? docs/reports/assets/unrestricted-creative.zip
?? tools/travel-data/benchmark_scale.py
?? tools/travel-data/run_geometry_r1.py
?? tools/travel-data/tests/test_execution_safety.py
?? tools/travel-data/tests/test_geometry_spool.py
?? tools/travel-data/tests/test_scale.py
?? tools/travel-data/travel_data/execution_safety.py
?? tools/travel-data/travel_data/geometry_spool.py
?? tools/travel-data/travel_data/scale.py
```

No Git closure or B02B execution was performed.
