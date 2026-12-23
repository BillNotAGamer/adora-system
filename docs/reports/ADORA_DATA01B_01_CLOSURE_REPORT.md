# ADORA DATA-01B-01C — Acceptance and local Git closure

Date: 2026-11-26, Asia/Bangkok. Scope: offline acceptance of the existing DATA-01B-01 pilot, not new acquisition or DATA-01B-02 implementation.

## 1. Acceptance verdict

**All mandatory pre-commit acceptance gates passed.** The existing implementation is eligible for the single owner-authorized local closure commit. No material defect requiring source changes was found. This accepts a bounded, review-only pilot; it does not approve production import, independently certify every entity, or grant public redistribution clearance.

The resulting commit SHA and actual post-commit status are verified in the final handoff. This report belongs to that same single commit; resolve its SHA locally with:

```powershell
git log -1 --format=%H -- docs/reports/ADORA_DATA01B_01_CLOSURE_REPORT.md
```

## 2. Starting Git baseline

- Workspace: `F:\Coding\Adora System Mega Project\adora-system`.
- Branch: `feature/adora-data01-travel-knowledge`.
- Starting HEAD: **4e54e353c61605b995c2a19136b997f55037d9b0**.
- Starting inventory exactly matched the owner specification: **5 modified tracked files, 22 new DATA-01B-01 files, one separate protected untracked archive, nothing staged**.
- Root AGENTS and relevant DATA-01A acceptance evidence, DATA-01B-01 report, source registry, pipeline gap analysis, manifests, compact evidence, source and tests were reviewed.
- No unexpected owner change needed reconciliation. No branch change, stash, reset, clean, merge, push, fetch or history rewrite was performed.

The original implementation report remains byte-identical to its starting state. Its historical results, dates, network observations and pre-closure status are preserved rather than rewritten to describe this later checkpoint.

## 3. Implementation scope reviewed

All 27 existing proposed files were read and inspected; their total working-file size was **191033 bytes**. Only this closure report is newly added during acceptance. The final explicit commit inventory therefore contains **28 text files**.

The five tracked modifications are tool documentation, optional data-tool pins, a narrowly scoped untyped-Shapely import override under otherwise strict mypy, the corrected future Overture sample cap, and the new deterministic Overture sampling call. No dependency was installed or upgraded during closure. Existing optional tool versions were used unchanged.

New source files implement complete local OSM geometry handling, separate stratified node sampling, validated province assignment, reviewed field-scoped identity promotion, immutable batch/replay verification, bounded future boundary acquisition and compact aggregate export. Tests and data documentation accompany them. Acquisition-capable entry points were **reviewed but not invoked** in this checkpoint.

No application runtime source, accepted frontend/backend behavior, canonical migration, application dependency manifest/lockfile, original normalizer, root `.env` or historical DATA-01A evidence was modified. No full backend/frontend tests were necessary for the unchanged application scope.

## 4. Actual diff review findings

| Area | Acceptance finding |
|---|---|
| Mixed IDs | Node, way and relation IDs remain distinct namespaces. Final additions are 356 ways and 12 relations, rather than treating equal numeric IDs as the same source object. |
| Geometry | Required node locations and relation members/rings must be complete. Unsupported/incomplete geometries produce explicit retained issues. All 368 retained new geometries validate and contain their representative point. Points are labelled point-on-surface, **not verified entrances**. |
| Sampling | Stable SHA256 ranking within 4×4 geographic/category strata replaces future prefix selection. Two purposive museum additions are explicitly separate from the 366-record sample. Original prefix bias is disclosed. |
| Taxonomy | Exact current-taxonomy matching excludes substring false positives. All 120 historical quarantines remain identifiable and reasoned; they were not silently removed or relabelled as valid records. |
| Province assignment | Exactly one covering polygon and more than 60m approximate boundary clearance are required. Seven border/coastal points and one outside point remain unresolved. Names and legacy addresses are not used to guess current province. |
| Strong-ID resolution | Two same-category, compatible strong-ID node/way pairs are within 100m. Nine same-name/proximity pairs remain review items; a shared QID does not establish independent factual verification. |
| R2 evidence | Six dated, attributed, hash-verified first-party reviews support identity/category/locality/source-address fields only. All seven review decisions match retained HTTP metadata, URLs, dates, body sizes and hashes. Candidate/denied/conflicting evidence cannot promote. |
| R3 and publication | No R3 promotion path, database importer, live supplier claim or automatic publication is introduced. All source records remain hidden/reference-only and publication_approved=false. |
| Replay | Parent, retained inputs, policy bytes and output hashes are checked without normalizing away mismatches. Existing immutable batches are not rebuilt or overwritten. |
| Caps/failure handling | Explicit named-geometry, relation, referenced-node, in-window-node and HTTP body ceilings remain. Cap hits stop rather than claim complete truncated coverage. Partial failures and geometry issues stay visible. National-scale memory/cap redesign remains a future prerequisite. |
| Attribution | Primary source, boundary enrichment and first-party annotations retain separate licensing scopes. No primary-source license is represented as a universal license for all enriched fields. |

The Shapely import override is limited to missing upstream typing information; no assertions, tests, application safeguards or strict local typing checks were removed. Future network features and revised sampling were not re-executed against live sources.

## 5. Immutable lineage and checksums

All expected owner-supplied hashes matched exactly, with no line-ending correction, checksum bypass or evidence rewrite:

| Artifact | Verified SHA-256 |
|---|---|
| Parent curated semantic digest |2410c2acc940b22b1e36f7ddf79508b2863f4a0697988404360ab34d801a3ef2|
| Final-v2 manifest bytes |fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159|
| Final-v2 normalized semantic digest |2f4483fa95383150ccc44430e8cf835c30a6124a69bd1d75e1d3bcb1978b21e6|
| Final-v2 curated semantic digest |316fd6e9e8fadf3b7caa5c474a80193d6085daa3d14f6a90fb3dfbd85dfb49ac|

Independent hash traversal covered **143 unique referenced paths**, including **71 retained Parquet range events**, the complete accepted parent chain `pilot-20261126-final-v1 → pilot-20261126-c → pilot-20261126-b`, and final-v2's **31 input references, 11 policy references and 8 output references**. Parent manifest references, containment and recorded file sizes were also checked. Existing parent and final-v2 offline replay commands each returned `replay_identical`.

The repository's compact final batch manifest and quality summary equal the retained external artifacts. Export-manifest references, geometry extraction summaries, duplicate queue and historical acquisition summary were independently reconciled to retained source files. All eight compact JSON files were inspected. Physical byte hashes are distinguished from semantic JSON digests.

## 6. Independently recomputed metrics

Counts below were calculated from retained normalized source records, curated entity members and the review queue, independently of the Markdown report and stored quality counter functions.

| Metric / denominator | Recomputed |
|---|---:|
| Source records |1141|
| Resolved entities |1139|
| OSM source records |661|
| Overture source records |480|
| R0 / R1 / R2 / R3 source records |120 / 1015 / 6 / 0|
| R0 / R1 / R2 / R3 resolved entities |120 / 1013 / 6 / 0|
| Province assigned / unresolved source records |1133 / 8|
| Strong-ID merges |2|
| Ambiguous pairs |9|
| Accommodation references, source denominator |522|
| Attraction references, source denominator |419|
| Transport-hub references, source denominator |74|
| Destination identity references, source denominator |6|
| Other/quarantined references, source denominator |120|

The two compatible merges explain **1141 − 2 = 1139**; R1 source count 1015 becomes R1 entity count 1013. Every source record occurs exactly once among resolved entity members, with equal retained member content. Nine unique review pairs reference actual retained IDs and include the original two ambiguous pairs. All 120 quarantined IDs match the parent's quarantined set.

Final staging equals exactly **773 accepted parent envelopes + 366 stratified geometry envelopes + 2 explicitly purposive museum envelopes**. The separately retained 460-node evaluation is not appended; its source file is absent from final-v2's input list. Preliminary batches are not counted as additional records. The separate node evaluation's recorded checksums also matched.

The six R2 source records/entities cover one attraction and one accommodation in each of Hanoi, Da Lat and Da Nang–Hoi An. Their scope excludes independent coordinate/entrance verification, accessibility, prices, availability and planning feasibility. **Anantara remains R1 with R2-candidate review status, HTTP403 evidence and a coordinate-conflict flag; it is not independently verified. R3 remains zero.** All fees, hotel prices and transport availability remain null.

## 7. Geography and evidence acceptance

Retained HDX metadata and the original ZIP were inspected offline. The source reports GSO origin and OCHA/HDX humanitarian COD provenance, version **v02**, boundary creation **2025-07-01**, valid/review date **2025-09-25**, resource modification **2026-01-26**, and metadata modification **2026-11-23**. Those dates remain distinct.

The ZIP contains exactly **34 uniquely coded admin1 units**, CRS **OGC CRS84**, longitude/latitude. Vietnamese names match the existing current 34-unit registry after the documented city-prefix normalization. Codes are HDX COD P-codes; no equivalence to another government/ISO code system is asserted.

The original An Giang/VN91 ring self-intersection was reproduced from raw geometry. An independent boundary-line segment counter confirmed that GEOS `make_valid` preserves every nonzero segment. Relative area change is **8.614053690944828e-15**, below the 1e-10 ceiling. All 34 derived geometries validate; no pairwise positive-area overlap above 1e-12 square degrees was found. Original source bytes remain unchanged.

All assigned points were checked against their covering province code. Counts remain Hanoi/VN01=402, Lam Dong/VN68=231 and Da Nang/VN48=500. Seven near-boundary/coastal points and one outside point remain unresolved and agree with the retained audit IDs. Island sanity probes and their limitations remain documented. This humanitarian reference and disclosed topological repair **do not establish independent cadastral or official survey accuracy**, complete offshore coverage or a sovereignty determination.

The six accepted first-party pages were read only from retained external bodies; their fact checks and HTTP metadata match. No new page requests, Wikidata diagnostics or independent-source acquisitions were made. Historical Wikidata403 results remain historical observations, not calls repeated for closure.

## 8. Licensing and publication limitations

| Source scope | Preserved obligation / limit |
|---|---|
| OSM/Geofabrik records and derived facts | Retain OpenStreetMap contributor attribution and Geofabrik lineage. ODbL derived/collective database and produced-work obligations require a separate reviewed redistribution decision. |
| Overture/provider fields | Preserve provider/record/field lineage and applicable CDLA-Permissive2.0, Apache2.0 or CC0 scope. Provider confidence is not independent evidence; source notices are not collapsed into a universal license. |
| COD-AB province enrichment | HDX declares CC BY3.0 IGO; GSO/OCHA attribution, reference version and derived An Giang repair notice remain. No endorsement or official-accuracy guarantee is claimed. |
| Operator/institution annotations | Minimal cited factual review only; no blanket open license for website text, photographs, prices or supplier services is assumed. Full HTML remains external. |

This closure checks the recorded policies against retained source metadata and documentation. It does **not** issue legal clearance or authorize public publication of a combined database. No external legal/source-policy lookup was performed because this checkpoint prohibits network requests.

## 9. Regression commands and actual results

All commands used `services/api/.venv/Scripts/python.exe`; no tools were installed or upgraded. Full logs, command arguments, exit codes and independent audit scripts/results are retained outside Git at:

`F:\Coding\Adora System Mega Project\adora-data-workspace\data01b01-closure-20261126`

A process-local Python audit hook blocked external DNS/connect attempts during the acceptance scripts and regression subprocesses; its ledger contains guard activation events and **zero external attempt events**. It is a supplementary Python-level control, not a claim about unrelated workstation traffic or a machine-wide firewall. Static inspection confirmed the executed paths were local replay/tests/lint/type checks; no acquisition CLI, database connection or provider SDK operation was invoked. HTTP tests use MockTransport; native OSM/Parquet tests use explicit synthetic local fixtures.

```powershell
services/api/.venv/Scripts/python.exe tools/travel-data/run.py replay --workspace ../adora-data-workspace --batch pilot-20261126-final-v1
services/api/.venv/Scripts/python.exe tools/travel-data/harden.py replay --workspace ../adora-data-workspace --batch coverage-20261126-final-v2
services/api/.venv/Scripts/python.exe -m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests -q
services/api/.venv/Scripts/python.exe -m ruff check tools/travel-data
services/api/.venv/Scripts/python.exe -m ruff format --check tools/travel-data
services/api/.venv/Scripts/python.exe -m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data/collect_boundaries.py tools/travel-data/export_hardening.py tools/travel-data/harden.py tools/travel-data/extract_geometry.py tools/travel-data/extract_nodes.py tools/travel-data/run.py tools/travel-data/travel_data tools/travel-data/tests
git -c safe.directory='F:/Coding/Adora System Mega Project/adora-system' diff --check
git -c safe.directory='F:/Coding/Adora System Mega Project/adora-system' diff --cached --check
```

| Gate | Actual result |
|---|---|
| Independent scope/hash/metric audit |PASS; 27 existing scoped files, all expected hashes and metrics|
| Independent supplementary geometry/evidence/aggregate audit |PASS|
| Accepted parent replay |PASS, exit0, 0.749s process elapsed|
| Final-v2 replay |PASS, exit0, 4.796s process elapsed|
| Focused pytest |**56 passed, 0 failed, 0 skipped**; pytest reported 0.87s|
| Ruff |PASS, all checks passed|
| Ruff format |PASS, 19 files already formatted|
| Strict mypy |PASS, no issues in 17 source files|
| Git whitespace checks |PASS before staging; staged check is mandatory before commit|

No existing test assertion was weakened or removed. No source remediation was needed. The acceptance-only staging diagnostic initially applied an overbroad byte-equality rule to seven repository aggregate JSON copies: Git stores those text copies as LF while their external original artifacts and working files are CRLF. A trial preserving CRLF in Git blobs failed the normal staged whitespace check and was not committed. Standard Git staging was restored, without changing any working file or external evidence.

The corrected diagnostic checks those seven explicitly identified Git copies for **only CRLF-to-LF conversion and identical JSON values**. All other staged files must be byte-identical to the reviewed working files, and **all 11 referenced policy blobs must retain their exact manifest hashes**. External parent/input/output/manifest bytes still require every original expected checksum and both replays; no immutable checksum or line-ending mismatch is suppressed. This distinguishes a Git text representation from the external artifact its metadata describes, rather than rewriting the artifact or weakening the 56-test suite. Byte-sensitive replay portability remains a documented limitation for future checkouts with different policy-file line endings. Complete logs were checked; success is not inferred from truncated output or skipped tests.

## 10. Outstanding non-blocking limitations

- Six identity reviews cover a small subset and specific fields, not every source claim or operating business.
- R3 eligibility, destination UUID/FKs, reviewed duration/intensity/hour/route assumptions and pricing profiles remain unresolved. There is no production importer.
- Original prefix bias, four-window coverage, sparse/unmapped taxonomy and purposive review strata limit representativeness.
- All 120 quarantines, nine ambiguous pairs and eight geographic assignments still need future curation; incomplete geometries remain explicit issues.
- Wikidata access is blocked by historical403 observations. Anantara coordinates, Lam Dong hours and differing museum street wording remain source-specific uncertainties.
- Public mixed-source redistribution, national resource ceilings and cross-checkout byte-hash portability require separate decisions.

These do not prevent acceptance of the bounded pilot under the owner-specified metrics and review-only scope.

## 11. Exact authorized commit inventory

Explicit allowlist: the following 27 reviewed implementation/evidence files plus this closure report. The owner archive and external audit scripts/logs/caches are excluded.

```text
tools/travel-data/README.md
tools/travel-data/pyproject.toml
tools/travel-data/requirements.txt
tools/travel-data/run.py
tools/travel-data/travel_data/acquire.py
tools/travel-data/collect_boundaries.py
tools/travel-data/export_hardening.py
tools/travel-data/extract_geometry.py
tools/travel-data/extract_nodes.py
tools/travel-data/harden.py
tools/travel-data/tests/test_hardening.py
tools/travel-data/tests/test_hardening_io.py
tools/travel-data/travel_data/administration.py
tools/travel-data/travel_data/coverage.py
tools/travel-data/travel_data/hardening.py
tools/travel-data/travel_data/sampling.py
data/vietnam/data01b01/acquisition-summary.json
data/vietnam/data01b01/batch-manifest.json
data/vietnam/data01b01/boundary-audit.json
data/vietnam/data01b01/duplicate-review.json
data/vietnam/data01b01/export-manifest.json
data/vietnam/data01b01/geometry-extraction.json
data/vietnam/data01b01/identity-reviews.json
data/vietnam/data01b01/quality-summary.json
docs/data/DATA01B_01_PIPELINE_AND_PLANNING_GAPS.md
docs/data/data01b01-source-registry.json
docs/reports/ADORA_DATA01B_01_COVERAGE_AND_VERIFICATION_REPORT.md
docs/reports/ADORA_DATA01B_01_CLOSURE_REPORT.md
```

The complete reviewed inventory contains only small text tooling, synthetic tests, compact metadata/review annotations and documentation. No real key/credential, raw third-party HTML, full PBF/GeoJSON geometry library, personal traveler data, build output or archive is authorized for staging. The review included pattern scanning and manual content inspection; it is not an assertion that a generic secret scanner proves absence of all possible confidential data.

Authorized commit subject: `feat(data): harden Vietnam pilot coverage and entity verification`. No amend, push or merge is authorized or performed. The final handoff records the actual full SHA after the one local commit.

## 12. DATA-01B-02 prerequisites

Nationwide work remains unstarted. Before separately authorizing it, review mixed-source licensing/publication scope, operational destination identity rules, the COD repair/accuracy and border policy, unresolved taxonomy/duplicates, independent-evidence review capacity, and memory/candidate/network ceilings for tiled scaling. Preserve pinned inputs and immutable output batches; do not assume a fresh national scan is representative or complete. Future import or R3 demonstration needs a distinct reviewed design and authorization. This closure does not authorize source acquisition, Supabase writes, seeding, production publication or live AI.

## 13. Protected archive verification

`docs/reports/assets/unrestricted-creative.zip` matched the expected SHA-256 before acceptance:

`ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`

It remains outside the explicit staging allowlist. The post-commit check must confirm the same bytes and exactly this expected remaining status:

```text
?? docs/reports/assets/unrestricted-creative.zip
```

That status is **not an entirely clean working tree**; it is the intended preserved owner-owned untracked file, with no outstanding application/implementation changes.

## 14. Non-destructive integrity and release control

Initial file-byte snapshots were retained externally for all 27 implementation files, the protected archive and a private local environment hash (no secret value disclosed). They are compared again before staging and after commit. The original report, policy bytes and expected manifest/digests remain immutable. Staged source/documentation/annotation blobs must match their reviewed working-file bytes; the seven generated Git JSON copies additionally have the narrowly documented text-representation check in section 9. Any other staged path/content difference or referenced policy hash mismatch stops closure.

No non-sample repository hooks or configured signing workflow requiring external access were found. Command-local safe.directory was used; global Git settings were not modified. No database volume, source batch, owner archive or application file was deleted, relocated, reset or overwritten. No experimental worktree/server was created. Acceptance-only diagnostic scripts, logs and tool caches remain external and are not proposed for Git.

Verified execution boundaries for DATA-01B-01C: **Supabase writes=0; database connections=0; Gemini calls=0; external network requests=0; migrations=0; deployments=0; new data acquisition=0; production publication=0.**
