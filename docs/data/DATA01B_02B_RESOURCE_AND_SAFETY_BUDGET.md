# DATA-01B-02B resource and safety budget - proposal

2026-11-27. Planning only. No ceiling increase, new benchmark, native-filter substitution or OS configuration is authorized here. Read the rollout plan for the exact three proposed nonpilot windows and the owner register for approval dependencies.

## A. Existing measured evidence and implemented thresholds

| Item | Accepted evidence / current code | Meaning |
|---|---|---|
| Worker | One run, osmium ThreadPool(1) | Preserve sequential execution |
| Process memory | 2,147,483,648-byte sampled peak-working-set ceiling; startup available RAM >=3GiB | Not an OS Job Object or host commit limit |
| Observed final R2 peaks | 389,984,256 / 376,164,352 bytes | 81.8399% / 82.4835% headroom, only original three windows |
| Observed R2 time / CPU | 97.563146 / 98.079607 seconds; 97.421875 / 99.359375 CPU seconds | Excludes startup/hash; no national extrapolation |
| R1 time / peak | 24.924126 seconds / 1,926,967,296 bytes, reference05 | R2 elapsed ratios 3.9144 / 3.9351; accepted bounded trade-off |
| Logical run storage | 32MiB envelope, 4MiB reserve; work guard >28MiB; >=128MiB free disk | Sampled size checks, no hard file quota |
| SQLite | max_page_count=6144, 24MiB at current page size; cache 2MiB; temp_store=FILE | Engine disk-full fails closed; verify actual page size before future use |
| Observed spool/files | Spool 4,734,976 bytes; externally sampled total ~5.43MB; journal+pending ~1.46MB | Logical lengths, not allocated blocks or physical I/O |
| Global staging limits | 6,000 named ways; 256 relations; 200,000 referenced nodes | Global, not fresh allowances for every province |
| Feature limits | 4,096 references/way; 256 members/relation; 16,384 relation references; 64 candidate grid cells; 65,536 encoded bytes/record | Explicit unsupported-feature dispositions or global failure as implemented |
| Review limit | 10,000 pairs | No national unlimited all-pairs review |
| A2 prototype | 5,000 observations, node+cached-geometry workload | Different adapter; its ~68MB peak is not a reconstruction forecast |

Source: accepted closure/R1/R2 reports and retained metrics/manifests, cross-checked read-only. Native filter construction for 54,424 actual IDs added ~1.709GB working set versus ~1.896MB for frozenset. Storage layout was not reverse engineered. Private committed memory rose to roughly 0.76-0.77GB in COD processing, larger than resident working set; never substitute one measure for another.

## B. Proposed experimental budgets, require B02B-02 approval

- At most one active extraction worker; at most two complete grouped runs of the three proposed 0.15-degree windows, with inspection between runs. No concurrent pytest, builds or unrelated benchmark. No automatic reruns after failure.
- Preserve 2GiB process ceiling and every current candidate/record/fanout cap. Require >=3GiB host available memory before start (one GiB beyond the worker ceiling); stop/pause admission if host available memory drops below a proposed 1GiB safety floor. This is an admission policy, not a guaranteed reservation.
- Preserve 32MiB per-run logical storage and 4MiB reserve. Propose >=1GiB free disk before the experimental block, stricter than current 128MiB guard. Also account for all retained sources, old evidence and OS needs; none may be removed to meet this threshold. No swap/pagefile/OS changes.
- Proposed new-wave evidence allocation: <=256MiB total across two run directories, short bounded diagnostic fixtures and logs/monitor traces. This allocation is not permission to grow a single 32MiB run. Archive prior evidence unchanged. If traces need more space, reduce sampling volume only with recorded policy or seek approval; never silently truncate measurement evidence.
- Proposed 300-second per-run wall-time stop includes startup and input hashes. This is a protective experiment limit, not a predicted duration. A timeout is FAILED/CANCELLED, not a faster completed sample. New bytes, memory or time budgets require explicit owner approval before use.
- Proposed warning at 1.6GiB OS peak (20% headroom target); stop admission to a repeat and review if exceeded. A supervisor may stop only its verified own worker at the approved safety threshold. The 2GiB ceiling is never raised. If reliable child identity/monitoring cannot be established, do not launch.

These are planning values, not implemented controls. B02B-02 must define and test the supervisor/cancellation path before real stress work. No monitoring guarantee exists merely because a script samples frequently.

## C. Costs and unknowns

Every current reconstruction run discovers candidates from the full retained PBF in three shared decode passes regardless of output windows, plus at least one full physical hash read. Source hash time is outside the internal reconstruction timer but must be included in wall reports. Current input is 334,185,859-byte PBF plus 28,415,237-byte COD ZIP. Future node-POI capture must share a pass without losing untagged required nodes. Do not scan once per province.

The spool already holds source-wide selected references while only sample features are materialized; new windows primarily change geometry/output/enrichment/review work, not proportional PBF decode volume. Do not multiply 98 seconds by 34 or scale 5.43MB linearly by province area. New output complexity, JSON size, relation fanout, source density and review-candidate counts are unknown. The 24MiB SQLite maximum can be reached before the run directory threshold. Journals and pending files coexist, and cleanup requires an explicit retention decision.

Unknowns for B02B-02: wider geometry/node-POI density, longest callback/guard gap, worst transient file overshoot, physical disk allocation/IO, paging/host commit pressure, private memory peak, unsupported relation distribution, empty-scope reasons, CPU sensitivity and monitor overhead. Two identical successful runs are useful engineering evidence, not statistical or nationwide guarantees.

## CPU comparison proposals - do not implement now

Baseline is unchanged sparse membership with identical source order and complete reconstruction. Candidate experiments, separately scoped: (1) sorted ID array + native bisect membership; (2) monotonic merge cursor only after validating PBF ID order and failing closed on order violations; (3) native IdFilter allocation on explicitly bounded ID sets to characterize risk. Do not retry the 1.7GB actual-ID native allocation as a routine full run without a reviewed safe supervisor/budget. No new dependency is proposed.

Compare filter setup and full-pipeline cost separately. Use identical windows, source snapshot, policy, CPU/native pool and cache disclosure; freeze code per comparison. Validate exact retained IDs/geometries, five-or-new-scope output counts, failure queues and bytes before interpreting timing. No alternative may omit geometry, drop incomplete records silently or reuse a cached pool as equivalent work. Hold fresh shared scans to an explicitly approved call/run count. If the current sparse approach meets regional safety, a CPU optimization is not automatically necessary before review.

## Monitoring contract

| Measure | Required method / caveat |
|---|---|
| Worker identity | Worker self-reported PID + creation time/run token, verified parent-child association; Windows venv launcher PID is insufficient |
| RSS / peak | GetProcessMemoryInfo on actual worker; in-worker peak counter retained at phases; account for short-lived peaks |
| Private committed memory | Separate private/commit counters; host commit headroom also checked; not RSS |
| Host RAM | GlobalMemoryStatusEx at preflight and during work; observed availability is not reservation |
| Worker CPU | Process CPU deltas and wall time; record monitoring overhead |
| Host CPU | Validated coarse intervals, proposed >=1s, on the same interval boundaries; reject invalid/out-of-range counters, do not normalize bad samples |
| Logical storage | Enumerate run files including SQLite journal/WAL/temp/pending; proposed 20-100ms external sampling and existing synchronous guards |
| Physical storage / IO | Allocated-block and OS process/disk counters only if available and their semantics verified; otherwise UNKNOWN, never call file sizes physical I/O |
| Cancellation | Cooperative stop at a safe bounded boundary; if unresponsive, only the supervisor's identity-verified own child may be terminated under separately approved B02B-02 policy |

Retain in-worker telemetry if external observation misses process lifetime. No matched workstation contention or cold-cache certification follows from accepted R2 data. Never clear system caches or modify OS settings for this checkpoint.

## Operator failure/recovery protocol

All cases preserve files and identity evidence. No lock stealing, automatic deletion, orphan adoption or COMPLETE overwrite.

| Event | Operator action / required approval |
|---|---|
| Normal completion | Verify manifest, every requested partition/hash/count and no global cap; then accept the bounded generation for internal review |
| Candidate cap | INCOMPLETE_CAP; exclude from completeness. Review density/coverage and authorize a new scoped run or separately approve a budget; do not increase cap in place |
| Disk pressure | Stop admission; preserve journal/pending files; FAILED or INCOMPLETE_CAP. Free space only outside protected evidence through owner action; no script cleanup |
| Memory ceiling/headroom breach | Stop own controlled worker per approved supervisor; preserve counters/checkpoints. No same-budget automatic retry |
| Cancellation | Record stage and cancellation reason; release only a normally owned lock on cooperative exit; no accepted manifest for incomplete work |
| Process termination | Read-only inspect; distinguish RUNNING source from partial publication. Treat any residual lock as evidence, not ownership permission |
| Incomplete staging | Explicit operator-authorized fresh directory reconstruction using same source/policy/scope; no seek requirement and no spool adoption |
| Missing/corrupt checkpoint | Quarantine/retain; no reconstructing an acceptance claim from filename or output alone. New identity after review |
| Stale/uncertain lock | Inspect PID/creation identity; no lock theft. Unknown/live/reused ownership blocks restart helper; operator resolves separately |
| Renamed orphan | Review-only, cannot auto-accept. Preserve final file and pending/checkpoint evidence; approved fresh generation |
| Source/policy mismatch | Stop; identify intended snapshot and approve new identity. Never change expected hashes or normalize historical bytes to pass |
| Already COMPLETE | Verify only. Repeated observation links the immutable accepted output; no append/overwrite/relabel |
| Interrupted national wave | Future coordinator freezes generation, lists completed/incomplete/unscoped partitions, and blocks aggregate completion. Verified immutable COMPLETE references may be reused only by a tested coordinator; current safe fallback is fresh reconstruction, not automatic merging |

Restart cost includes full source rehash/three-pass processing and a second retained evidence directory. Original real R2 processing was ~98s; a completed real-source restart was NOT demonstrated, only a capped real restart and completed synthetic restart. Time/storage for a wider restart remain B02B-02 measurements. Proposed retention keeps all failed runs until review; owner must set a finite disk/retention allocation before national execution. No backups, historical records or owner archives are removed automatically.
