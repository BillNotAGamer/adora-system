# DATA-01B-02A national engineering architecture

2026-11-26. Prototype, not authorization for national extraction or publication. Accepted DATA-01A/B-01 modules, policy bytes and batches remain unchanged. New code: `travel_data/scale.py`, `benchmark_scale.py`, `tests/test_scale.py` under tools/travel-data.

## Decision and alternatives

| Approach | Memory and passes | Recovery/determinism | Decision |
|---|---|---|---|
| A: existing in-memory pipeline | Geometry extraction scans ways/relations, member ways, then needed nodes: three decode passes plus hashing. National dictionaries retain ways, relations, references and node coordinates. Full JSON lists and quadratic entity review follow. Historical geometry peak1.827GB. | Fresh-directory batches and hash replay are sound; interrupted extraction needs restart. Prefix-era inputs remain biased. | Preserve for accepted pilot, not suitable unchanged for national processing. |
| B: streaming by province/tile | Bounded partition working sets, but naive per-province scans cause34× national I/O. Cutting geometry loses cross-border members. | Stable ownership possible, source joins and independent worker consistency remain complex. | Do not rescan national PBF separately for each province. |
| C: shared streaming scan + disk staging | One node decode pass can serve all requested windows; disk-backed identity/order replaces Python source dictionaries. Full geometry needs a later shared way/member/node spool, not one huge location index. | Indexed unique identities, bounded file outputs, checksummed checkpoints. More disk and transaction logic, fewer new dependencies. | Chosen direction. SQLite stdlib is a local staging-file engine; no application/PostgreSQL connection. Parquet is a future immutable export, not a checkpoint authority. |

DuckDB already exists, but SQLite gives explicit primary-key conflict handling, small configurable page cache and transactions without another dependency. Neither is a reason to build distributed services. Disk space, geometry fanout and source reading still require limits.

## Boundaries and flow

```mermaid
flowchart LR
  P[Pinned local PBF] --> S[Shared bounded source scan]
  G[Accepted complete geometry pool: prototype only] --> S
  S --> I[SQLite identity and observation spool]
  I --> O[Sorted canonical JSONL pending file]
  O --> V[Checksums and atomic finalization]
  V --> C[COMPLETE sample checkpoint]
  B[34-unit COD reference] -. independent enrichment .-> I
  C -. later separately authorized review .-> Q[Quality and entity review]
```

This phase does not acquire national records, import to ADORA, assign destination UUIDs, merge different source identities or promote R2/R3. Raw unknown prices remain null. Province identity, travel clusters, processing tiles and operational Destination UUIDs are distinct.

## Partition ownership specification

Use a versioned 1-degree half-open grid anchored at integer WGS84 longitude/latitude. Stable ID `grid1-v1:+105:+20` means [105,106)×[20,21). Geographic worker IDs remain stable even if administrative labels change. Province-only partitioning follows meaningful reporting boundaries but complicates geometry member joins and coastal ambiguity; tiles alone simplify storage but do not provide current provincial identity. Choose hybrid: tile-owned source records plus independently reviewed COD province enrichment/reporting.

The complete valid geometry's point-on-surface selects exactly one canonical owner using floor(lon),floor(lat). All intersected grid cells are retained as references, sorted; touching-edge references may include a neighbour, but never cause a second canonical record. Multipart features are retained whole. No clipping, verified-entrance inference or silent exclusion for crossing a tile. Fanout over64 cells is an explicit unsupported/cap failure. Invalid/empty/out-of-grid geometry fails; it does not receive invented coordinates. The implemented owner grid excludes exact180/90 degree points; those require review, irrelevant to these Vietnamese samples.

Administrative assignment keeps the existing34-unit COD v02 provenance, disclosed An Giang repair, independent name/code validation and60m ambiguity rule. It must not use tourism clusters or old address strings to guess provinces. The new benchmark does not redo province classification for its unassessed records; wiring the accepted validated province adapter into a national worker is deferred. Existing province evidence remains authoritative for the accepted pilot.

## Spool and identity

`observations(id,digest,payload)` has a composite primary key. Namespaces are OSM node/way/relation and Overture source type/ID. Equal numeric IDs across types never collapse. Identical observations are counted once; conflicting observations of one identity are retained, sorted by digest, with a deterministic canonical representative and review flag. Canonical output is ordered by source identity. Observation memberships and raw lineage survive. Sample scope/window references must be normalized identically before insertion; arbitrary differing worker context would otherwise be a conflict, not independent evidence.

Different source IDs are NOT merged by this prototype. Existing compatible strong-ID checks remain the reviewed model; national indexed QID/category/geospatial blocking, competing-identity conflict rules and name/proximity queues must be implemented before B02B. The accepted resolver is O(n²), so invoking it unchanged on national output is rejected. Confidence/shared QIDs never create R2. No new quality assessment is claimed for benchmark outputs.

## Checkpoint contract and lifecycle

Schema `scale-v2` binds physical input hashes/paths, scale module hash, adapter hash, sorted sample partition names, candidate/disk budgets and sample_only=true. Checkpoints contain status, examined/retained/variant/duplicate/conflict counts, failure, last successful checkpoint, intermediate checksum and final output checksum. States implemented: RUNNING, CHECKPOINTED, COMPLETE, FAILED, INCOMPLETE_CAP. PENDING is a proposed scheduler state, not an implemented national scheduler.

An exclusive create-only local lock prevents concurrent execution. Stale locks require operator inspection; no automatic lock theft. Writes use UTF-8 bytes, fsync then same-directory replace. `.pending` files are never accepted as completed output. Complete replay verifies both intermediate and output checksums and all source/policy identities. Missing/corrupt artifacts fail closed. Resume after a failed staging run restarts its bounded staging transaction; it does not append duplicate output. Completed output is never overwritten. A crash after output rename but before COMPLETE checkpoint creates an unaccepted-output condition requiring inspection, not an automatic destructive rollback.

This is coarse run-level checkpointing, not per-source-offset recovery. A run may bind one partition or the bounded three-window sample. Durable shared national scan progress, per-partition worker ledgers, seek/offset strategy and independent partition finalization are still missing. SQLite itself is not a portable immutable byte format across engine versions; its physical checksum protects this retained intermediate, while JSONL is the logical replay contract. Cross-process/machine resumes on copied Windows paths are not claimed.

## Resource and recovery controls

Prototype limits: one benchmark job/native pool1,5000 observations,64KiB per encoded record,32MiB run directory,2MiB SQLite cache, disk temp storage,64-cell geometry fanout. Source hashing is streamed. Node scanning serves all three windows in one decode pass. Memory sampling uses Windows peak working set every10000 filtered nodes and before generator completion; final peak is checked again. This is sampled protection, not an OS-enforced memory limit. Disk checks every100 inserts and at finalization allow bounded overshoot; OS quotas are not implemented.

Every cap exception records INCOMPLETE_CAP and withholds COMPLETE output. Ordinary staging failures record FAILED. File/identity mismatches are rejected before staging. Failed data can be regenerated from unchanged pinned sources. No unknown source database or owner directory is reset. Remaining risks: exact power-loss directory durability on Windows, journal high-water disk usage, large variants per identity, stale locks and orphan outputs need hardening before national rollout.

## Serialization and backward compatibility

Future JSON uses explicit UTF-8, sorted keys, compact separators, finite numbers only and one LF terminator written in binary mode. JSONL is identity-sorted. Tests show CRLF/LF parses produce the same canonical logical bytes while their original physical hashes remain different. Unicode normalization is a separate source policy, not silently applied by serialization.

Historical files and byte-sensitive policy hashes remain exact: no old manifest, digest, external JSON, source script or accepted newline rule is rewritten. Git-normalized metadata copies are not the immutable raw artifact. New checkpoints version these semantics explicitly. Input physical hashes and implementation hashes remain strict. New checkpoint paths currently include absolute paths; relocation/Windows–Linux resume needs a future logical input-root mapping and new run identity. Logical JSON portability does not establish full checkpoint portability.

## Source policy decision matrix

| Source | Internal processing/research | Public map/catalog | Derived DB redistribution | Commercial publication |
|---|---|---|---|---|
| OSM/Geofabrik | Within reviewed internal pilot scope, retain ODbL/source IDs/snapshot | Attribution and produced-work obligations require review | ODbL derivative/collective database obligations unresolved | No blanket clearance; supplier rights/availability separate |
| Overture/providers | Preserve field/provider lineage and exact release | Review applicable CDLA/Apache/CC0 notices | Carry applicable agreements/notices, no universal license | Provider-specific review required |
| HDX COD-AB | CC BY3.0 IGO declaration, attribution, version and repair notice retained | Reference limitations and attribution must travel with enrichment | Preserve source/modification notices; no official-accuracy certification | Separate intended-use review, no endorsement implied |
| First-party annotations | Minimal attributed fact review, field scope only | Website content/images not generally licensed | No bulk website-text redistribution permission established | No commercial/supplier/price rights inferred |

No new legal consultation, source lookup or public-redistribution permission is claimed. A future export must attach per-field enrichment notices, not just the primary-source license.
