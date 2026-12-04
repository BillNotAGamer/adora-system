# DATA-01B-02A-R2 resource and recovery gate

Status: bounded engineering evidence; no national execution authorization. Read alongside the R2 execution safety report. Historical A2/R1 documents and accepted batch policies remain unchanged.

## Workload and resource contract

One worker; the same pinned Vietnam PBF and COD v02 ZIP; the same Hanoi-dense, Kon Tum nonpilot and Hoi An coastal windows from `benchmark_scale.WINDOWS`. Three shared PBF decode passes, not one scan per tile. National candidate discovery is an internal prerequisite of this bounded geometry reconstruction; only the three-window sample is retained. Five canonical owner tiles are expected, not 34 acquired provincial inventories.

Keep the 2 GiB preliminary process ceiling, 32 MiB logical per-run file envelope and 4 MiB reserve (28 MiB normal-work threshold). No OS hard quota was introduced. The engineering target is at least 20% *observed* peak working-set headroom for this unchanged sample. Peak working set is not the same as private committed memory or system-wide memory. Disk accounting uses logical file lengths, including visible SQLite journals and pending files; it is not physical allocated-block accounting. Checks are sampled, so overshoot is possible. Never infer national safety from this target.

R2 replaces only the two native `IdFilter` instances with `SimpleHandler` filters backed by a `frozenset`, preserving original source order, way/node namespaces and membership. The maximum referenced-node count is checked in SQLite before creating the Python ID collection. This trades native filtering speed for storage bounded by ID cardinality. Candidate limits remain 6,000 named ways, 256 named relations, 256 members/relation, 4,096 references/way and 200,000 referenced nodes. Existing 16,384 relation-reference fanout, 64 intersected tiles and 65,536-byte output-record limits remain. Unsupported/oversized geometries retain explicit failure dispositions; COMPLETE_SAMPLE never means exhaustive acquisition.

## Read-only inspection and conservative recovery

```powershell
services/api/.venv/Scripts/python.exe -B tools/travel-data/run_geometry_r1.py inspect --workspace "F:\Coding\Adora System Mega Project\adora-data-workspace" --run RUN-ID
```

Inspection never creates/deletes a lock, opens SQLite for writing, renames output, or alters a checkpoint. It reports source stage, each partition disposition, lock presence and a conservative owner-process check. A live PID or reused PID blocks the explicit restart helper. Unknown/legacy lock ownership requires operator review. An exited Windows process object is distinguished from a running process with `GetExitCodeProcess`. No lock theft is permitted.

| Observed state | Decision |
|---|---|
| RUNNING source / incomplete staging | Start full three-pass reconstruction in a fresh run after operator approval; do not seek a PBF offset |
| CHECKPOINTED source, no materialized marker | Unpublished; fresh-run reconstruction |
| Materialized spool with matching checksum, no partitions | Completed-but-unpublished staging; review, then fresh run |
| Pending partition with matching checkpoint digest | CHECKPOINTED_UNPUBLISHED; keep evidence, review, then fresh run |
| Final file exists but checkpoint is not COMPLETE | RENAMED_ORPHAN_REQUIRES_REVIEW; never silently adopt or overwrite |
| Missing/corrupt spool, checkpoint, pending or COMPLETE artifact | CORRUPT_REVIEW_NEW_RUN; no acceptance |
| Valid COMPLETE_SAMPLE, all partition and artifact checks pass | Verify only; never overwrite |
| INCOMPLETE_CAP / FAILED | Cannot satisfy a completion manifest; retain failure and restart with a new identity only after resolving the cause |

An explicit fresh-run helper is available:

```powershell
services/api/.venv/Scripts/python.exe -B tools/travel-data/run_geometry_r1.py run --workspace "F:\Coding\Adora System Mega Project\adora-data-workspace" --run NEW-RUN-ID --restart-from OLD-RUN-ID --authorize-restart
```

It rejects COMPLETE source runs, absent authorization, present/uncertain lock owners, changed source/policy/window/schema identity, and an existing destination directory. It records the old inspection decision in the new plan, rehashes the retained sources, and reconstructs from the beginning. Old locks, SQLite files, outputs and partial files remain untouched. It is intentionally not an in-place spool-resume command. If the policy changed, obtain operator review and use a separately identified new run; never relabel an old spool as compatible.

## Publication and failure protocol

The materialized-spool marker binds its physical checksum and full contract. Each partition advances RUNNING ? fsynced pending ? CHECKPOINTED with hash ? atomic rename ? COMPLETE checkpoint. A crash between rename and COMPLETE is an orphan requiring review. The per-run manifest is written last. Replay now first validates source completion, every partition state, sample-only/no-promotion scope, required manifest inventory and all artifact hashes. A forged COMPLETE wrapper over an INCOMPLETE_CAP partition is rejected.

Diagnostic flags are allowed only for new `r2-*` run identities. `--diagnostic-fault` exits the current isolated process with code 93 at the selected deterministic boundary; it does not target another process. Boundaries include initialized, source-staging, discovery-complete, scan-checkpoint, materialized, partition-pending and partition-renamed. Never use this on owner services. `--diagnostic-cap` can only lower effective limits or request cancellation; it cannot raise a ceiling. Fault/cap identities are recorded in the run contract. There is no force, stale-lock removal, generic unsafe resume or COMPLETE overwrite mode.

## Acceptance evidence and remaining gate

See the companion R2 report and external `data01b02a-national-engineering/r2-*` evidence for exact observed results, process exits, resource samples and hashes. Synthetic CLI fixtures are conspicuously TEST ONLY; their monkeypatched source pins and tiny province geometry exist only in the test child, never as a production CLI option. They are not real-data verification or R2/R3 entities. Real-source final comparisons use the unchanged retained PBF/COD pins and original windows.

B02B still needs separate owner authorization, a wider bounded resource-validation plan, explicit source-policy/publication decisions, and an agreed operational recovery process. This gate authorizes no nationwide run, acquisition, promotion, importer or public redistribution.
