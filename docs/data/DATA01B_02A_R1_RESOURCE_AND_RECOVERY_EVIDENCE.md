# DATA-01B-02A-R1 — Resource and recovery evidence

2026-11-26. Offline bounded reconstruction only. External evidence root: `adora-data-workspace/data01b02a-national-engineering/`. Initial A2 reports and sample-01/02/03 outputs are unchanged. R1 diagnostics use fresh `r1-geometry-01` through `r1-geometry-06`; final-code comparison is **05 versus06**. No cached pilot geometry pool is an input to this adapter.

## Inputs, scope and source passes

Logical source keys map under the supplied external workspace root:

- `vietnam-pbf` → `pilot-20261126-c/raw/vietnam.osm.pbf`, SHA256 `57eb223a549739f402c0911ac6db3450470d651e76003c6b2049f34446ba1ccc`,334185859 bytes, retained snapshot2026-11-24T21:21:23Z.
- `cod-v02` → `data01b01-discovery/boundaries.zip`, SHA256 `0a74e8ee18eb84b21f980fa4bd2a3135d2bc42fbd6e31450472368ff48abe41b`. Accepted COD v02 geography/repair adapter reused unchanged.

Windows are exactly the original bounded engineering samples: Hanoi [105.75,20.95,105.90,21.10]; inland legacy Kon Tum [107.95,14.25,108.05,14.40]; coastal Hoi An [108.25,15.82,108.40,15.95]. These are processing samples, not province identities. No new official travel dataset or all34-province tourism inventory was published/acquired.

Three **shared** decoding passes per run, independent of province count:

1. Named relevant ways/relations, preserving source ID/type/version/timestamp/tags. Store way reference sequences and relation members in SQLite, not national Python geometry dictionaries.
2. Native ID-filtered member-way pass; complete required member reference sequences and populate the unique required-node index.
3. Native ID-filtered node pass; update indexed node coordinates. Coordinates are loaded into Python only for one bounded way/relation reconstruction at a time.

The native ID filter uses bounded ID lists, not a national node-location map. Each run also physically hashes the PBF and COD source once before processing; source hash time is outside the reported reconstruction timer. Replay rehashes sources and outputs without PBF decoding. Six engineering runs total18 decode passes; these are repeated bounded experiments, not separate scans per province. Four earlier code revisions remain diagnostic evidence; no prior run is overwritten.

## Measured final runs

Existing Windows workstation, Python3.12, osmium4.3.2, Shapely2.2.0/GEOS3.14.1 and stdlib SQLite. One job, native worker pool1. First R1 preflight available RAM13,927,198,720 bytes; each plan records its actual available RAM. Code requires at least3GiB available before execution. It also checks at least128MiB free disk before staging and repeatedly during work; prior inspected free disk was over289GB. No installs/upgrades or OS configuration changes.

| Measurement | r1-geometry-05 | r1-geometry-06 |
|---|---:|---:|
| Reconstruction/enrichment/publication elapsed |24.924126s|24.871216s|
| Process CPU time |25.546875s|25.578125s|
| Peak process working set |1926967296 bytes|1926529024 bytes|
| Observed run-directory high-water |5423136 bytes|5423136 bytes|
| Final SQLite spool |4734976 bytes|4734976 bytes|
| Named way candidates |3981|3981|
| Named relation candidates |160|160|
| Additional member ways |290|290|
| Stored supported-relation member references |298|298|
| Required / located nodes |54424 /54424|54424 /54424|
| Supported geometries reconstructed before sample filter |4064|4064|
| Source geometries retained in sample |495|495|
| Grid-owner partitions |5|5|
| Indexed review pairs |8|8|
| Unresolved province assignments |1|1|

Peak is about1.795GiB against a2GiB preliminary ceiling, leaving roughly220MB, **not** a generous national-scale margin. Memory is sampled using Windows peak-working-set counters, not limited by a Windows Job Object. Native allocator peaks between checks can exceed a threshold before detection. A memory cap exception prevents run acceptance; no national memory guarantee is claimed.

SQLite has a24MiB page ceiling and2MiB cache. The run budget is32MiB with4MiB reserved for journals/pending output; sampled directory guard stops at28MiB. Observed high-water was5.42MB, observed overshoot0. Checks sample file sizes and do not prove instantaneous journal high-water. Physical disk I/O counters, cold-cache performance, worst-case cap overshoot and hard process-kill recovery were not measured. SQLite engine disk-full failures are fail-closed errors; they are not converted into successful sample completeness.

All runs are warm-cache eligible: retained sources had already been hashed/read; no OS cache flush was performed. These are different workloads from both the historical1.827GB pilot extractor and prior68MB node/cached-geometry prototype. No speedup or national runtime extrapolation is made.

## Geometry, province and identity accounting

495 distinct canonical source identities: **481 ways and14 relations**;485 polygons,3 multipolygons and7 lines. All complete geometry is retained separately from point-on-surface, which is explicitly not a verified entrance. No source geometry is clipped to a window or tile.

The source pipeline records **77 explicit failures/exclusions**:75 unsupported relation/member-policy cases,1 missing member way and1 unclosed relation ring. The `geometry_failures=2` metric describes reconstruction failures, not the75 earlier relation-policy exclusions. Both categories are retained in failures.json and reconcile with the named candidate universe; unsupported features are not silently called successful geometry. Detailed unsupported relation metadata can be recovered from the pinned original PBF; the compact failure queue itself carries source ID/reason.

Per-owner COMPLETE counts: grid1-v1:+105:+20=73, +105:+21=339, +107:+14=3, +108:+14=5, +108:+15=75. Ownership is independent of current provincial identity. COD assignment: Hanoi412, Da Nang74, **Quang Ngai8**, unresolved1. The inland sample's legacy name does not force an obsolete province. The accepted An Giang repair,34-unit validity evidence and >60m border clearance are copied to boundary-evidence.json without modifying the source ZIP or historic adapter.

The eight real review pairs are name/proximity candidates and remain unmerged. Source observation/identity count is495; no cross-source resolved-entity merge or R2/R3 decision is made. The generator emits a source only once; intersected tile references do not create extra observations or independent evidence. The original1141-record pilot is untouched.

## Recovery and determinism

Each owner has a PENDING/RUNNING/CHECKPOINTED/COMPLETE lifecycle, bound to logical input hashes, code/policy hashes and window definitions, with candidate count, output hash, failure and last successful checkpoint. Failure reporting supports FAILED/INCOMPLETE_CAP and incomplete candidate accounting. Requested empty tiles have explicit zero-count outputs. The root acceptance manifest is separate from scan-stage checkpoints; only a complete sample manifest plus verified partition outputs constitutes run acceptance.

SQLite primary keys make the shared scan's low-level inserts idempotent for unchanged inputs. Tests actually rescan synthetic OSM through the three native passes into the same spool and compare counts. No mid-PBF seek is claimed. Interrupted source scans require a fresh CLI run directory and repeat all three passes; a full same-scope restart measured approximately25s, excluding input hashing. Automatic same-directory interrupted-source recovery is **not implemented**. Partial partition publication has a tested low-level resume API; fully integrated interrupted-run CLI recovery still requires hardening.

Completed CLI replay revalidates logical source mapping, physical input hashes, all output/spool hashes and partition contracts, then verifies existing outputs without rewriting them. Two final run replays together took0.979733s; a separate run05 replay took0.502161s including startup. Both final runs have identical per-partition ledgers/output hashes and review queues. Exact hashes are retained in `r1-preservation/verification.json`; SQLite physical hashes are local integrity evidence, not claimed portable database encodings.

Canonical new output uses UTF-8/LF. Logical source keys avoid absolute-root-only identity. Synthetic tests publish identical ledgers/outputs under two different output roots; the caller maps logical sources to physical paths. A real multi-OS relocation of the334MB source was not executed. Historical raw hashes and newline-sensitive policies remain exact. Library-version portability beyond the tested environment is not certified.

## Executed commands and tests

```powershell
services/api/.venv/Scripts/python.exe tools/travel-data/run_geometry_r1.py run --workspace ../adora-data-workspace --run r1-geometry-05
services/api/.venv/Scripts/python.exe tools/travel-data/run_geometry_r1.py run --workspace ../adora-data-workspace --run r1-geometry-06
services/api/.venv/Scripts/python.exe tools/travel-data/run_geometry_r1.py replay --workspace ../adora-data-workspace --run r1-geometry-05
services/api/.venv/Scripts/python.exe tools/travel-data/run_geometry_r1.py replay --workspace ../adora-data-workspace --run r1-geometry-06
services/api/.venv/Scripts/python.exe -m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests -q --junitxml=../adora-data-workspace/data01b02a-national-engineering/r1-preservation/tests.xml
services/api/.venv/Scripts/python.exe -m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data
services/api/.venv/Scripts/python.exe -m ruff check tools/travel-data
services/api/.venv/Scripts/python.exe -m ruff format --check tools/travel-data
```

All final commands exited0. **82 tests passed,0 failures/skips**,1.31s, including all72 inherited tests and10 R1 cases/parameterizations. Ruff passed;25 files formatted; strict mypy passed24 source files. Synthetic tests cover native joins/missing nodes, unsupported nested members, multipart holes, repeated shared scans, indexed order-independent blocking/caps, partition interruption and last checkpoint, relocation, corrupt checkpoints/output, empty requested tiles, memory/disk/low-space/cancellation guards. Earlier inherited tests cover stale locks, input/policy/adapter mismatches and atomic-write failure. No assertions in those72 tests changed.

These are component and bounded-integration tests. They are not evidence of OS hard-kill recovery, every power-loss window, capped national completion or real commercial feasibility. No external source request, download, application database connection, cloud write or AI call occurred. Local SQLite staging is explicitly permitted.
