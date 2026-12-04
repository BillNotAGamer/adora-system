# DATA-01B-02A resource benchmark

2026-11-26. Three bounded windows, not a national data campaign. External evidence: `adora-data-workspace/data01b02a-national-engineering/`, sibling to the repository. All files are new; accepted batches are unchanged.

## Environment and preflight

Windows, existing Python3.12 environment at services/api/.venv, existing osmium4.3.2 and Shapely2.2.0, SQLite from Python standard library;20 logical CPUs. No package installs/upgrades. Final run preflight:12,456,394,752 available memory bytes and289,430,794,240 free disk bytes. Planned process ceiling2,147,483,648 bytes, run storage32MiB,5000 observations, one job/native thread pool1. No database service, network or cloud credential is used. Local SQLite file handles are embedded intermediate storage, not application database connections.

## Sample selection

| Sample | WGS84 bbox | Rationale | Nodes retained |
|---|---|---|---:|
| hanoi-dense |105.75,20.95,105.90,21.10|Dense urban overlap with accepted pilot|785|
| kontum-nonpilot |107.95,14.25,108.05,14.40|Lower-density inland nonpilot window|29|
| hoian-coastal |108.25,15.82,108.40,15.95|Coastal/river/multipart context|343|

The sample labels are processing windows, not official province identifiers. The source snapshot predates this experiment. No claim of exhaustive current tourism coverage or current operational availability follows.

Pinned PBF:334185859 bytes; SHA256 `57eb223a549739f402c0911ac6db3450470d651e76003c6b2049f34446ba1ccc`; snapshot2026-11-24T21:21:23Z. Cached complete-geometry pool: `data01b01-extraction-replay/all-geometry-envelopes.json`, SHA256 `4e3dc0858735bb1d4f7612058d1f9015e45e764fe0eacfb5ddc74efd7aa18790`. Only its intersecting geometries are staged. Source and policy references are retained in each run checkpoint.

## Actual execution and results

```powershell
services/api/.venv/Scripts/python.exe tools/travel-data/benchmark_scale.py --workspace ../adora-data-workspace --run sample-03
services/api/.venv/Scripts/python.exe -m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests/test_scale.py -q --junitxml=../adora-data-workspace/data01b02a-national-engineering/failure-tests.xml
```

| Measurement | Final sample-03 |
|---|---:|
| Elapsed processing including input verification |6.4379553s|
| CPU time |8.640625s|
| Peak process working set |67,936,256 bytes (~64.79MiB)|
| PBF decode passes |1|
| Additional full PBF hash reads before resume |2|
| Filtered national nodes examined |81564|
| Retained sample nodes |1157|
| Retained already-complete cached geometries |540|
| Total observations / distinct source identities |1697 /1697|
| Duplicate observations / conflicting identities |0 /0 in real sample; exercised synthetically|
| Final JSONL size |2945504 bytes|
| SQLite intermediate size |1961984 bytes|
| Completed resume/replay elapsed (includes source rehash) |0.3060614s|
| Status |COMPLETE **sample only**|

Output SHA256 `2c8af5924d5f167a1836f2d866eca3bf80eccaae02dff288fcde5a7159b91f97` was identical in all three engineering runs despite adapter/policy-version changes. Each run has its own untouched checkpoint. sample-01:5.6723867s/68,259,840 peak bytes; sample-02:6.3146660s/68,284,416 peak bytes. sample-03 is authoritative for final code identity; earlier runs remain diagnostic evidence, not extra acquired records.

Each run stages about1.96MB and publishes2.95MB. During publication the pending output replaces the final path, so it is not an extra permanent output copy; SQLite journals and serialization cause additional transient writes not measured as physical I/O. The32MiB cap includes directory files at checkpoints, not an OS quota. Physical disk read/write counters and true cold-cache behavior were **not measured**. OS caches were uncontrolled and sources had already been hashed/read: these are warm-cache-eligible observations, not cold-cache certification. No native allocator or OS hard memory limit was installed.

An isolated100-write fsync+replace checkpoint microbenchmark took0.1788254s (mean1.788254ms). This is synthetic local-file overhead, not instrumentation of each checkpoint in the PBF run. Actual processing includes checkpoint work; intermediate high-water disk usage and per-checkpoint CPU attribution remain uninstrumented.

## Comparison and scaling model

The historical accepted extractor's1,827,065,856-byte peak/22.759s and offline build376,684,544-byte peak/5.504s have different work: complete geometry member reconstruction and province/quality enrichment. The new sample avoids national geometry reconstruction by reusing its bounded complete pool and performs no R2/R3 or province enrichment. **No speedup factor or nationwide runtime is claimed.**

Observed memory reduction supports incremental disk staging for nodes; it does not prove a bounded national geometry join. Proposed cost model separates PBF decode volume/passes, indexed node-reference fanout, number of distinct variants, geometry complexity and boundary joins. Disk staging trades RAM for writes and hashing. Reusing one shared scan avoids34 province scans; national way/reference/node joins still need measurement. Cached JSON geometry parsing is only acceptable for this small retained pool, not a national implementation.

## Caps, failures and replay

16 new synthetic scaling tests pass, including cap exhaustion as INCOMPLETE_CAP, interruptions before checkpoint/during staging/before publication, corrupt/missing state, hash mismatches, lock exclusion, completed resume, order-independent duplicates, empty partitions, atomic replacement failure and CRLF/LF behavior. Full suite:72 passed, including all56 accepted tests. Failure-case names/results are retained in failure-tests.xml. Fixtures are TEST ONLY and never appended to a real batch.

New outputs remain unassessed source observations. No acquired records are added to the1141-record accepted pilot. Resume is coarse reprocessing of a bounded incomplete run, not mid-PBF seek recovery. Strong-ID merging and national province attribution are not benchmarked. These gaps prevent declaring B02B execution-ready.
