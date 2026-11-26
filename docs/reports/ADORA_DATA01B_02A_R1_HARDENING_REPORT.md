# ADORA DATA-01B-02A-R1 — Foundation hardening

2026-11-26. **PARTIAL / FURTHER HARDENING REQUIRED.** The missing real disk-backed geometry join is implemented and measured, integrated with per-tile outputs, indexed review discovery and current-province assignment. Remaining interrupted-run orchestration and resource/recovery validation gaps prevent an unrestricted readiness claim. DATA-01B-02B remains unstarted and unauthorized.

## Baseline and preservation

Branch `feature/adora-data01-travel-knowledge`; starting/final HEAD `311a070c98d747a34aabac8b7ba009c17f14e09f`. Initial status was the seven expected untracked DATA-01B-02A files plus `docs/reports/assets/unrestricted-creative.zip`; no staged or tracked changes. Root AGENTS, initial four engineering documents, closure evidence, current pipeline and accepted manifests were inspected. The malformed earlier attachment was not executed; the corrected complete R1 request supplied the valid retained PBF hash.

PBF and archive hashes matched before engineering. Both accepted batches replayed identically before edits. Existing A2 files were byte-snapshotted in the new external `r1-preservation/initial-files.json`; all remain byte-identical. Initial A2 architecture/report/benchmarks and the accepted DATA-01A/B-01 source/policies are not rewritten. No branch change, staging, commit, push, merge, installation, dependency upgrade, application change or migration occurred.

## Exact implementation delta

Only three new code files:

- `tools/travel-data/travel_data/geometry_spool.py`: bounded disk joins; indexed source/name/QID candidates; partition ledger/publication; resource/failure guards.
- `tools/travel-data/run_geometry_r1.py`: fixed three-window local run/replay orchestration, explicit source-root mapping, PBF/COD verification, resource preflight, source/partition checkpoints and output manifest.
- `tools/travel-data/tests/test_geometry_spool.py`:10 additional R1 tests/parameterizations, preserving all72 inherited cases.

Only two new repository documents: this report and [resource/recovery evidence](../data/DATA01B_02A_R1_RESOURCE_AND_RECOVERY_EVIDENCE.md). The existing prototype is reused through canonical encoding, atomic writes and half-open ownership; accepted geometry functions and administrative adapter remain unchanged. No alternative processing framework, new package or production importer was added.

## Shared geometry spool

Three shared PBF passes stage named relevant ways/relations, resolve member ways, then required node coordinates. Indexed SQLite tables replace national Python way/location dictionaries. Per-way coordinate lookup is bounded at4096 references; relations at256 members/16384 combined references; source scope at6000 named ways,256 named relations and200000 required nodes. Native ID-filter lists are bounded; they are not national location dictionaries. Original ways/relations retain ID, type, version, timestamp and raw tags; complete reference sequences and member origins remain in the spool and pinned PBF. Referenced coordinate rows retain node IDs and source snapshot lineage; they are not independently verified POIs.

Each source is reconstructed before spatial filtering, preserving whole geometry across sample/tile boundaries and inner rings/multipart structure. Missing members/nodes, unsupported relation kinds and invalid rings become retained source-ID/reason records. Full geometry and conservative point-on-surface are separate. This adapter never reads the old cached geometry pool.

## Partition lifecycle and identity

Five actual processing tiles cover three sample windows. Stable half-open grid ownership is independent of province and operational destination identity. Full geometry is never clipped; all intersected tile references remain. Requested empty tiles are represented explicitly. A source identity appears once globally, so overlapping references do not inflate canonical source counts.

Per-owner ledger records PENDING, RUNNING, CHECKPOINTED, COMPLETE, FAILED or INCOMPLETE_CAP, contracts, count, output digest, failure and last successful checkpoint. Exclusive local operation locks are never stolen. Pending files are not accepted outputs; finalized partition files cannot silently append/overwrite. Corruption/contract mismatches fail closed. Root scan state and sample acceptance manifest remain distinct from individual partition state.

Shared scan insertions are idempotent under fixed input/policy; native synthetic rescan tests confirm stable counts. Source restart is a documented fresh-run three-pass rescan, not seek-based resume. Completed CLI replay and partial publication API resume are demonstrated. Automatic CLI recovery of every interrupted source/materialization phase is still absent; an orphan after rename requires operator inspection, not destructive rollback.

## Indexed candidate behavior

New feature indexes cover normalized name/category/spatial cells and valid QIDs. Explicit indexed UNION queries discover neighbouring name/category candidates and shared-QID claims, replacing an all-pairs national discovery loop in the new sample. A10000-review-pair ceiling fails closed. Vietnam-specific spatial cell size is not a global polar-distance guarantee.

Synthetic reverse-order fixtures produce identical review pairs. Shared QID, category and <=100m compatibility only produce a review candidate; incompatible strong-ID claims produce a conflict. Name/proximity and provider confidence never auto-merge. No new cross-source resolved-entity merge, R2/R3 promotion or price/availability inference occurs. Real sample:495 distinct source identities,8 unresolved name/proximity review pairs; no distinct-real-entity count is certified.

## Province and provenance integration

The accepted34-unit COD adapter, source ZIP digest, disclosed An Giang repair and >60m boundary clearance are applied to actual reconstructed points. Current assignment is Hanoi412, Da Nang74, Quang Ngai8 and unresolved1. The nonpilot window's legacy Kon Tum label does not override current province geometry. Source ODbL and COD CC BY3.0 IGO enrichment remain distinct, with no public redistribution clearance. No Destination UUID or live Catalog record is created. All new observations remain UNASSESSED, reference-only, price null and publication unapproved.

## Actual measurements

Detailed commands/metrics/limitations are in the resource report. Final repeated runs05/06 use identical final policy/adapter identities and produce identical five-partition ledgers, output hashes and review queues.

| Metric | Actual result |
|---|---|
| Source decode strategy |3 shared passes/run, no per-province rescan|
| Named ways / relations |3981 /160|
| Additional member ways / supported member references |290 /298|
| Required / resolved node coordinates |54424 /54424|
| Reconstructed supported geometries before sample filter |4064|
| Retained sample identities |495 =481 ways +14 relations|
| Geometry types |485 polygons,3 multipolygons,7 lines|
| Exclusions/failures |75 unsupported relation cases +1 missing member +1 unclosed ring|
| Indexed review pairs / unresolved provinces |8 /1|
| Final05 elapsed / CPU |24.924126s /25.546875s|
| Final06 elapsed / CPU |24.871216s /25.578125s|
| Final05/06 peak working set |1926967296 /1926529024 bytes|
| Observed run disk high-water / spool |5423136 /4734976 bytes|
| Completed two-run replay |0.979733s total, no PBF decoding|

The2GiB process ceiling and32MiB run budget were respected in observed runs. SQLite uses a24MiB page cap,2MiB cache and disk temp storage; the directory guard stops above28MiB with4MiB reserved. Memory and disk sampling are not OS quotas and do not prove worst-case overshoot; disk high-water is observed at guard points. No physical disk I/O or genuine cold-cache measurement is claimed. Native memory peak is close enough to the budget to require caution before larger jobs. No national runtime/RAM extrapolation or apples-to-apples speedup claim is made.

## Regression, replay and failures

Final focused suite **82 passed,0 failed,0 skipped** (72 preserved +10 R1),1.31s. Ruff passes;25 Python files already formatted. Strict mypy passes24 source files using the established configuration. No old assertion was changed. Component tests include real native synthetic geometry joins, holes/multipart, missing/nested geometry, repeat scans, indexed ordering/cap, per-partition interruption/resume, corruption, relocated output roots, empty/capped partitions, low-space/memory/disk/cancellation guards; inherited tests retain stale-lock, source/policy/adapter mismatch and interrupted atomic-write coverage.

Both historical replays remain mandatory and unchanged: parent curated digest `2410c2acc940b22b1e36f7ddf79508b2863f4a0697988404360ab34d801a3ef2`; accepted final-v2 manifest `fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159`. No historic bytes, policies or expected hashes are normalized away. New output is canonical UTF-8/LF; contracts use logical source keys plus physical content hashes, not absolute-path-only identity. Synthetic output-root relocation is verified; real Windows/Linux replay and SQLite binary portability are not claimed.

## Evidence, recovery limits and B02B readiness

External root: `F:\Coding\Adora System Mega Project\adora-data-workspace\data01b02a-national-engineering`. Six unique r1-geometry directories contain plans, SQLite spools, per-partition JSONL/checkpoints, failure/review queues, COD evidence, metrics and immutable sample manifests. Earlier four versions are diagnostic; final05/06 are the comparison pair. `r1-preservation/` contains initial-file hashes,82-test JUnit evidence, read-only verification script/results and exact partition output digests. Nothing large is added to Git.

The central missing real geometry capability is now demonstrated. Remaining hardening: automatic interrupted-run orchestration with verified intermediate boundaries; process-kill/power-loss failure testing and directory durability; worst-case memory/disk overshoot and cap triggers through the complete CLI; library-version pinning in portable run identity; richer unsupported-feature metadata/review and broader geographic workload validation. Resource helpers and partial publisher tests are not substituted for those unexecuted end-to-end cases. Safe source restart uses a new run; existing COMPLETE output is never replaced.

**B02B is not authorized or execution-ready on this evidence alone.** The separately proposed B02B contract remains unchanged. No all34-province tourism-data completion, commercial factual verification, resolved national entity count or production/publication readiness is claimed.

## Final preservation and Git status

Accepted HEAD remains unchanged. Existing tracked sources, the seven pending A2 files, initial reports and historical batches are preserved. Protected archive SHA256 remains `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`, untracked/unstaged. No Git closure is performed.

Final changed/new paths (all untracked; existing eight entries preserved):

```text
?? docs/data/DATA01B_02A_NATIONAL_SCALE_ARCHITECTURE.md
?? docs/data/DATA01B_02A_R1_RESOURCE_AND_RECOVERY_EVIDENCE.md
?? docs/data/DATA01B_02A_RESOURCE_BENCHMARK.md
?? docs/data/DATA01B_02B_EXECUTION_CONTRACT.md
?? docs/reports/ADORA_DATA01B_02A_NATIONAL_SCALE_ENGINEERING_REPORT.md
?? docs/reports/ADORA_DATA01B_02A_R1_HARDENING_REPORT.md
?? docs/reports/assets/unrestricted-creative.zip
?? tools/travel-data/benchmark_scale.py
?? tools/travel-data/run_geometry_r1.py
?? tools/travel-data/tests/test_geometry_spool.py
?? tools/travel-data/tests/test_scale.py
?? tools/travel-data/travel_data/geometry_spool.py
?? tools/travel-data/travel_data/scale.py
```

Supabase writes=0; application database connections=0; Gemini calls=0; external requests/downloads=0; migrations/deployments/production imports=0; Git staging/commit/push/merge=0. Local SQLite file staging is permitted and was used. Stop before B02B.
