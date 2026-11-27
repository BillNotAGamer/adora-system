# DATA-01B-02B national rollout plan - proposed, not execution authorization

2026-11-27. Accepted engineering release: `20eee188863909295c47d4cfb3daf771a0b449c3`. No B02B-02/03 execution is authorized by this document. Historical `DATA01B_02B_EXECUTION_CONTRACT.md` is unchanged. Resource details and approval register are companion documents.

## Geographic contract

Use the accepted HDX COD-AB registry and ZIP (`coverage-20261126-final-v2/manifests/batch.json` -> boundaries input; `docs/data/data01b01-source-registry.json`). Producer as reported: GSO Vietnam; contributor OCHA ROAP; publication HDX. Version v02; creation as reported 2025-07-01; valid_on 2025-09-25; CRS84 longitude/latitude. This is the accepted humanitarian reference, not certification of cadastral accuracy, sovereignty or complete offshore coverage. COD P-codes below are not another administrative-code standard.

Five separate identities: COD administrative unit; grid processing owner; tourism cluster (e.g. Da Nang-Hoi An); namespaced OSM node/way/relation or Overture source record; operational ADORA Destination UUID. No operational UUIDs are assigned here. Legacy place names remain aliases, never province-assignment evidence.

The matrix was computed read-only from all 34 validated derived geometries using the accepted adapter. Candidate tiles are closed-box intersections, including edge contacts; canonical ownership still uses half-open cells and complete geometry point-on-surface. `+105/+20` means `grid1-v1:+105:+20`; enumerate these exact candidates before freezing a future execution manifest. There are 97 unique candidate cells across the matrix, not 97 completed cells. A cell can appear in several provincial rows but is processed once globally. These are a coverage reference envelope, not evidence that the PBF covers every island or cell.

Legend: C = target categories attraction/POI, accommodation identity, transport reference and geographic identity where supported; no guaranteed presence or commercial facts. E = partition ledger/checksums, provider/category/geometry counts, failures and zero-result reasons, province-assignment accounting, source-policy notices, global identity/conflict audit and input/policy identity. B60 = accepted approximate 60m boundary-clearance review, outside/ambiguous assignments unresolved. Every row uses the source/version above; multipart counts refer to COD components, not OSM relation complexity.

Prior counts are assigned **source rows**, recomputed from accepted final-v2 normalized records, not distinct verified entities or province completeness. Eight accepted source rows have no province and are not forced into this matrix. R2 geometry samples separately have 412 Hanoi, 74 Da Nang, 8 Quang Ngai and one unresolved; do not add those reference-only records to the pilot.

## Complete 34-unit coverage matrix

| COD current name | COD code | Reference | Candidate grid cells | Categories | Accepted pilot coverage | Limitations | Proposed wave | Required evidence |
|---|---|---|---|---|---|---|---|---|
| Hà Nội | VN01 | v02/2025-09-25 | +105/+20, +105/+21, +106/+20, +106/+21 | C | 402 source rows | B60; single polygon | W2 + W3 | E |
| Cao Bằng | VN04 | v02/2025-09-25 | +105/+22, +105/+23, +106/+22, +106/+23 | C | 0 source rows | B60; single polygon | W1 proposed + W2 + W3 | E |
| Tuyên Quang | VN08 | v02/2025-09-25 | +104/+21, +104/+22, +104/+23, +105/+21, +105/+22, +105/+23 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Điện Biên | VN11 | v02/2025-09-25 | +102/+21, +102/+22, +103/+20, +103/+21, +103/+22 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Lai Châu | VN12 | v02/2025-09-25 | +102/+22, +103/+21, +103/+22 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Sơn La | VN14 | v02/2025-09-25 | +103/+20, +103/+21, +103/+22, +104/+20, +104/+21, +105/+20 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Lào Cai | VN15 | v02/2025-09-25 | +103/+21, +103/+22, +104/+21, +104/+22, +105/+21 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Thái Nguyên | VN19 | v02/2025-09-25 | +105/+21, +105/+22, +106/+21, +106/+22 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Lạng Sơn | VN20 | v02/2025-09-25 | +106/+21, +106/+22, +107/+21 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Quảng Ninh | VN22 | v02/2025-09-25 | +106/+20, +106/+21, +107/+20, +107/+21, +108/+21 | C | 0 source rows | B60; multipart 1774 | W1 proposed + W2 + W3 | E |
| Bắc Ninh | VN24 | v02/2025-09-25 | +105/+21, +106/+20, +106/+21, +107/+21 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Phú Thọ | VN25 | v02/2025-09-25 | +104/+20, +104/+21, +105/+20, +105/+21 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Hải Phòng | VN31 | v02/2025-09-25 | +106/+20, +106/+21, +107/+20 | C | 0 source rows | B60; multipart 173 | W2 + W3 | E |
| Hưng Yên | VN33 | v02/2025-09-25 | +105/+20, +105/+21, +106/+20, +106/+21 | C | 0 source rows | B60; multipart 8 | W2 + W3 | E |
| Ninh Bình | VN37 | v02/2025-09-25 | +105/+20, +106/+19, +106/+20 | C | 0 source rows | B60; multipart 14 | W2 + W3 | E |
| Thanh Hóa | VN38 | v02/2025-09-25 | +104/+19, +104/+20, +105/+19, +105/+20, +106/+19, +106/+20 | C | 0 source rows | B60; multipart 18 | W2 + W3 | E |
| Nghệ An | VN40 | v02/2025-09-25 | +103/+19, +104/+18, +104/+19, +105/+18, +105/+19 | C | 0 source rows | B60; multipart 6 | W2 + W3 | E |
| Hà Tĩnh | VN42 | v02/2025-09-25 | +105/+17, +105/+18, +106/+17, +106/+18 | C | 0 source rows | B60; multipart 10 | W2 + W3 | E |
| Quảng Trị | VN44 | v02/2025-09-25 | +105/+17, +105/+18, +106/+16, +106/+17, +106/+18, +107/+16, +107/+17 | C | 0 source rows | B60; multipart 6 | W2 + W3 | E |
| Huế | VN46 | v02/2025-09-25 | +107/+15, +107/+16, +108/+16 | C | 0 source rows | B60; multipart 2 | W2 + W3 | E |
| Đà Nẵng | VN48 | v02/2025-09-25 | +107/+14, +107/+15, +107/+16, +108/+14, +108/+15, +108/+16, +111/+16, +111/+17, +112/+16, +112/+17 | C | 500 source rows | B60; multipart 32 | W2 + W3 | E |
| Quảng Ngãi | VN51 | v02/2025-09-25 | +107/+13, +107/+14, +107/+15, +108/+14, +108/+15, +109/+14, +109/+15 | C | 0 source rows | B60; multipart 14 | W2 + W3 | E |
| Gia Lai | VN52 | v02/2025-09-25 | +107/+13, +107/+14, +108/+12, +108/+13, +108/+14, +109/+13, +109/+14 | C | 0 source rows | B60; multipart 25 | W2 + W3 | E |
| Khánh Hòa | VN56 | v02/2025-09-25 | +108/+11, +108/+12, +109/+07, +109/+08, +109/+11, +109/+12, +110/+07, +110/+08, +111/+07, +111/+08, +112/+08, +112/+09, +113/+06, +113/+07, +113/+08, +113/+09, +113/+10, +114/+07, +114/+08, +114/+09, +114/+10, +114/+11, +115/+08, +115/+09, +115/+10, +115/+11, +116/+08, +116/+09, +116/+10, +116/+11, +117/+10, +117/+11 | C | 0 source rows | B60; multipart 393 | W2 + W3 | E |
| Đắk Lắk | VN66 | v02/2025-09-25 | +107/+12, +107/+13, +108/+12, +108/+13, +109/+12, +109/+13 | C | 0 source rows | B60; multipart 24 | W2 + W3 | E |
| Lâm Đồng | VN68 | v02/2025-09-25 | +107/+10, +107/+11, +107/+12, +108/+10, +108/+11, +108/+12, +109/+09 | C | 231 source rows | B60; multipart 11 | W2 + W3 | E |
| Đồng Nai | VN75 | v02/2025-09-25 | +106/+10, +106/+11, +106/+12, +107/+10, +107/+11, +107/+12 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| TP. Hồ Chí Minh | VN79 | v02/2025-09-25 | +106/+08, +106/+10, +106/+11, +107/+10 | C | 0 source rows | B60; multipart 40 | W1 proposed + W2 + W3 | E |
| Tây Ninh | VN80 | v02/2025-09-25 | +105/+10, +105/+11, +106/+10, +106/+11 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Đồng Tháp | VN82 | v02/2025-09-25 | +105/+10, +106/+10 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Vĩnh Long | VN86 | v02/2025-09-25 | +105/+09, +105/+10, +106/+09, +106/+10 | C | 0 source rows | B60; multipart 2 | W2 + W3 | E |
| An Giang | VN91 | v02/2025-09-25 | +103/+09, +103/+10, +104/+09, +104/+10, +105/+09, +105/+10 | C | 0 source rows | B60; multipart 113; repaired VN91 | W2 + W3 | E |
| Cần Thơ | VN92 | v02/2025-09-25 | +105/+09, +105/+10, +106/+09 | C | 0 source rows | B60; single polygon | W2 + W3 | E |
| Cà Mau | VN96 | v02/2025-09-25 | +104/+08, +104/+09, +105/+08, +105/+09 | C | 0 source rows | B60; multipart 23 | W2 + W3 | E |

## Wave 0 - baseline only

Verify release/source/policy hashes, both accepted historical replays, compatible final R2 manifests and archive. Retained closure has 99 tests/zero failures/skips; code must still match that checkpoint, or run focused regressions after an authorized change. This readiness assessment replays historical batches but does not rerun stress tests. No acquisition or quality promotion.

## Wave 1 - proposed B02B-02 scope, DO NOT RUN NOW

Exactly three disjoint nonpilot 0.15-degree-square windows, derived from COD geometry (point rounded to .001 degrees, +/- .075 degrees). Their centers are reference anchors, not entrances, city centers or tourist destinations.

| Region | WGS84 bbox [west,south,east,north] | Existing referenced nodes | Selection evidence |
|---|---|---:|---|
| Cao Bằng / VN04 | [106.181, 22.663, 106.331, 22.813] | 127 | COD point-on-surface; inland lower-density hypothesis |
| Quảng Ninh / VN22 | [107.438, 20.893, 107.588, 21.043] | 38 | Second-largest COD component; coastal/island edge and multipart context |
| TP. Hồ Chí Minh / VN79 | [106.59, 10.836, 106.74, 10.986] | 345 | COD point-on-surface; city/high-density hypothesis |

Counts come from read-only `SELECT count(*) FROM nodes WHERE lon>=west AND lat>=south AND lon<east AND lat<north` on retained `r2-final-01/spool.sqlite`. They are the 54,424-node geometry-reference subset, not a fresh PBF query, all POIs, visitors or measured workload density. The 345/127/38 contrast supports hypotheses only. Quang Ninh has 1,774 COD components and a selected non-mainland component; OSM multipart complexity inside that window remains to be measured, not promised. If a later window adjustment is needed, approve it explicitly rather than substituting a famous place.

Proposed experimental block: one grouped three-window run, inspect results, then at most one exact same-code/input/policy repeat (maximum two complete runs). Do not add the old three windows to this scope. Expect three shared PBF decode passes per run plus source hashing; candidate discovery still traverses the pinned source before window filtering. Keep all existing global candidate caps and 2GiB/32MiB/4MiB budgets. No threshold increase to force success. A cap is a useful measurement, never a pass. See budget for a proposed 300-second wall stop, monitor semantics and evidence-retention allowance. No actual wave time/disk outcome is predicted.

Before running: authorize the exact scope, file/worker identity, cancellation and retention policy; implement/review only the minimal separately authorized scope adapter, preserving the immutable R2 runner. Current CLI imports fixed WINDOWS, so it cannot run this proposal unchanged. Scope hash must change explicitly; no monkeypatching benchmark windows as accepted evidence.

Required measurements: worker RSS/OS peak/private commit, host available memory, worker CPU/time, validated host CPU intervals, logical and measurable physical disk/journals, records examined/staged/reconstructed/retained/excluded, node/member completeness, tile references and province ambiguity. Capture worker PID and creation identity, not launcher PID. Record hashes and per-phase timers. Stop on mismatched input/policy, unexpected target/files, cap, insufficient disk/RAM, corrupt checkpoint, monitor blindness, runtime failure or cancellation. No automatic repeat after failure; owner/operator review decides a fresh run.

Bounded acceptance: every requested sample cell accounted for (including empty cells), all declared outputs hash-verified, counts reconciled and deterministic on a permitted repeat; no silent geometry/category loss, no overwrite or promotion. A zero-result window needs source/geometry-stage explanation, not a claim that tourism is absent. If there are no multipart OSM examples, record this validation gap and seek a separately bounded case; do not enlarge the wave silently.

## Wave 2 - future B02B-03 nationwide traversal design

Freeze a versioned scope manifest: sorted unique candidate grid IDs from the reference matrix; approved PBF source footprint, any offshore exclusions and any extra owner cells must be explicit. Use integer (longitude,latitude) traversal order and encode stable grid1-v1 identifiers; do not rely on incidental polygon/file order. Do not process one full PBF per province.

Proposed lifecycle: checksum preflight -> one shared discovery/member/node spool for an approved run generation -> complete supported geometry -> one canonical source owner + cross-tile references -> accepted COD enrichment -> indexed review -> immutable per-tile JSONL/checkpoint -> global registry and province aggregates. Add node POI capture to a future shared node pass using needed-coordinate OR relevant-POI logic, without filtering out untagged referenced nodes. Current real runner emits ways/relations only; the old node benchmark plus cached geometry is not a national integrated adapter. Overture expansion remains separate and unauthorized.

Cross-border features remain whole. If representative-point owner lies outside the frozen candidate set but the geometry intersects requested scope, retain an out-of-scope-owner review entry, freeze a scope amendment and obtain approval before counting it; never clip, discard or publish duplicate copies. Cross-tile references and provider-correlated observations are not new independent identities/evidence. Maintain a global source-ID registry and deterministic conflict queue across run generations; only one accepted generation owns a source identity. Do not sum overlapping retries or repeat samples.

A scheduler must record requested, pending, running, checkpointed, complete, incomplete-cap, failed and review-required dispositions. Existing five-tile publication is a foundation, not this national scheduler. A shared staging failure can affect the generation: preserve every artifact and restart the scan in a fresh directory after approval. Publication failure leaves valid COMPLETE cells immutable; reuse only through verified references to the same source/policy/scope and global identity registry. This reuse/coordinator is not implemented. Until independently tested, fresh full staging plus separately identified output generation is the conservative fallback. No mixed-policy manifest merging.

## Wave 3 - coverage audit and machine-checkable outputs

Proposed artifacts (external only, implementation deferred): scope manifest, source/policy lock, run/partition ledger, source identity registry, geometry exclusion queue, conflict/review queue, province-source-category cube, unresolved-geography report, resources/monitor report and final coverage manifest. Hash every immutable artifact physically; record canonical logical hashes separately and serialization versions. Each run links its parent and replay compatibility, without modifying accepted pilot batches.

Machine invariants for a national acceptance label:

1. Approved requested set equals the union of verified COMPLETE cells; every other terminal status is visible and blocks exhaustive completion. COMPLETE_SAMPLE/sample_only manifests cannot satisfy this condition by renaming a status.
2. Every output, source snapshot, scope, schema, implementation and policy has a pinned identity; mismatches fail closed. Replay all accepted artifacts, including unchanged historical batch policies.
3. Each source identity is unique globally by namespace; reference appearances and retries do not inflate canonical counts. Conflicting observations are retained for review; source counts do not certify distinct real-world entities.
4. Examined = accepted/retained + explicitly scoped-out + unsupported/missing/invalid/quarantined outcomes at each appropriate stage; count duplicates separately, never use this formula across different denominators. No unresolved cap or silent prefix truncation.
5. All 34 COD units have provider/category/geometry/assignment summaries, including explicit zero, out-of-PBF, unresolved or missing-coverage reasons. Names present in a table are not a completeness test. Offshore source gaps remain gaps, not verified absence.
6. Source lineage, field enrichment, snapshot, notices, geometry completeness, unresolved provinces and reviewed boundary policy survive every stage. Valid geometry does not imply current operating status or an entrance.
7. Unknown monetary values/hours/availability remain unknown; no R2 promotion from confidence/shared QID and no R3 from geometry. R0 stays quarantined; UNASSESSED benchmark rows do not automatically become R1. Publication stays false.
8. Independent audit reconciles all requested/completed cells, per-province/source/category counts, source identities, failures and physical hashes. Review severity thresholds must be approved before the campaign, never chosen after seeing failures.

A bounded wave produces a SAMPLE engineering manifest with its exact bboxes and measurements. A future national source dataset needs the full coverage manifest plus independent audit and owner acceptance; neither implies commercial or public-use clearance. No production importer or operational destination allocation is included.
