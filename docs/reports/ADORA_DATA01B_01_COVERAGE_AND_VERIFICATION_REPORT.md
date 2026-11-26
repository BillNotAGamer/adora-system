# ADORA DATA-01B-01 — Coverage and entity verification

Date: 2026-11-26, Asia/Bangkok. Scope: bounded external-data hardening; no production ingestion.

## 1. Verdict and Git baseline

**COVERAGE AND VERIFICATION READY FOR REVIEW**, limited to this pilot. This does not approve the dataset for production, certify every entity, or establish planning readiness. Wikidata remains inaccessible,120 historical quarantines and nine ambiguous pairs still need curation, and R3 remains zero.

Branch: `feature/adora-data01-travel-knowledge`. Starting and final HEAD: **4e54e353c61605b995c2a19136b997f55037d9b0**. Accepted DATA-01A implementation: `2fbf92ad5c4714f71b6f3d7892390e7985ab1e0d`. Gate B `5824f6b578aac439657a548831d611fd583a7cd9` and PE-02L-R2 `decf899310088de665edb512b3d1b1fb1156447c` history is preserved. Existing origin remains `https://github.com/BillNotAGamer/adora-system.git`; no fetch, push, merge, new worktree or history rewrite was performed.

Root AGENTS was read; no nearer instruction file applies to tools/data documentation, and no parent/external-workspace AGENTS was found. Initial status contained only the protected owner archive. No implementation commit was created in this checkpoint: source, aggregate evidence and documentation are left reviewable on the existing branch. No accepted frontend/backend behavior, canonical migration, application dependency lock, root `.env`, or historical DATA-01A artifact was changed.

**Supabase writes = 0. Gemini calls = 0.** No database or model-provider connection was made.

## 2. Baseline integrity and immutable new batch

The accepted parent `pilot-20261126-final-v1` replayed identically before and after hardening. Its773 records,653 R1,120 R0, zero R2/R3 and two ambiguous pairs were independently read from retained outputs. All773 lacked current-province assignments. Parent curated semantic SHA-256 remains:

`2410c2acc940b22b1e36f7ddf79508b2863f4a0697988404360ab34d801a3ef2`

The new final batch is **coverage-20261126-final-v2**. It references the accepted parent manifest, pinned PBF, raw boundary/evidence inputs and policy hashes, including the offline build/extraction entry points. Builds require a new directory. Replay checks inputs, parent lineage, policies and output hashes before recomputing normalization, resolution, geography and review decisions without writing results.

A preliminary `coverage-20261126-v1` and its provisional aggregate export remain outside Git. Final-v2 uses the independently repeated extraction's actual acquisition-process timestamps; this supersedes the preliminary ad-hoc pool's placeholder timestamp. No preliminary batch was overwritten or counted as additional entities. Only the final-v2 aggregates are proposed for Git. The geographic diagnostic originally ran against the preliminary batch; its coordinates, unresolved-point identities and merged station identities are unchanged in final-v2, independently checked during final review.

## 3. Original versus updated metrics

Counts describe source records unless explicitly labelled resolved entities. They are not counts of operating suppliers or bookable products.

| Metric | Accepted DATA-01A | Final DATA-01B-01 |
|---|---:|---:|
| Source records |773|1141|
| Resolved entities |773|1139|
| OSM records |293|661|
| Overture records |480|480|
| R0/quarantined |120|120|
| R1 |653|1015|
| R2, scoped identity review |0|6|
| R3 |0|0|
| Province assigned |0|1133|
| Province unresolved |773|8|
| Compatible strong-ID merges |0|2|
| Ambiguous name/proximity pairs |2|9|
| Exact-source duplicate removals |0|0|
| Accommodation references |367|522|
| Attraction references |229|419|
| Transport-hub references |51|74|
| Destination identity references |6|6|

All1141 records have valid WGS84 coordinates and names. Primary-source licenses are eligible for this internal assessment, with mixed-source/public redistribution restrictions retained; that does not mean every enrichment field is covered by the primary-source license. Province coverage is1133/1141 (**99.30%**). Independent reviewed identity coverage is6/1141 (**0.526%**), not full entity-fact coverage. Entity quality distribution is120 R0,1013 R1,6 R2,0 R3.

| Cluster | Original records | Added ways/relations | Final records | New attractions | New accommodation | New transport |
|---|---:|---:|---:|---:|---:|---:|
| Hanoi |211|191|402|120|55|16|
| Da Lat |187|44|231|23|21|0|
| Da Nang–Hoi An |375|133|508|47|79|7|
| Total |773|368|1141|190|155|23|

Exact per-source/cluster/type quality counts and missing-field distributions are in [quality-summary.json](../../data/vietnam/data01b01/quality-summary.json). Every price/fee/availability and destination UUID remains unknown.48 source opening-hour strings are retained raw; none is an approved planner schedule.

## 4. OSM ways/relations and overlap

Reused PBF: `pilot-20261126-c/raw/vietnam.osm.pbf`,334185859 bytes, snapshot **2026-11-24T21:21:23Z**, SHA-256:

`57eb223a549739f402c0911ac6db3450470d651e76003c6b2049f34446ba1ccc`

No additional PBF download occurred. Three local passes identify named relevant ways/relations, resolve relation member ways, then collect only required node coordinates. The actual retained national candidate/member-way dictionary contained4697 ways and88 relations;57508 referenced node locations were all available. This is a local working-set count, not a national tourism coverage claim. Caps:30000 named geometry candidates,1000 relations,600000 referenced nodes; cap violation fails rather than silently returning a prefix.

824 complete in-window geometry candidates were found. The geographic/category sampler selected366 (**354 ways,12 relations**); two separately labelled purposive museum ways were added for first-party identity review. Final additions: **356 ways and12 relations**. Final geometry distribution:773 source points,360 polygons,5 multipolygons and3 lines. Actual full derived geometries remain external with source IDs/version/timestamp/tags and raw PBF lineage.

Representative points use complete geometry point-on-surface, never a guessed bbox center or verified entrance. Missing/incomplete/unsupported relation geometry is rejected without inventing a position. Four retained issues are separate from the1141 assessed source records:

- `osm:way/1127653586`, `osm:way/1232642177`: geometry intersects a pilot window but its representative point is outside; not clipped into an invented location.
- `osm:relation/6247440`: incomplete/unsupported relation members.
- `osm:relation/7112202`: unclosed relation rings.

Independent extraction reproduced the366 selected geometries exactly apart from the real local read timestamp. Existing-source ID overlap with node-only input is zero by namespace. Two compatible same-QID, same-category, within100m node/way station identities resolve to shared entities: Da Nang `osm:node/10553910677` + `osm:way/303615117` (`Q3096350`), Hanoi `osm:node/10591743723` + `osm:way/220305168` (`Q1207323`). Shared QIDs are correlated identity links, not independently verified facts.

The original two ambiguous pairs remain. Seven additional same-name/proximity pairs are queued, including node/relation overlap, an OSM/Overture candidate, and multiple same-named building components. No ambiguous pair was automatically merged. [duplicate-review.json](../../data/vietnam/data01b01/duplicate-review.json) preserves all nine pairs.

## 5. Sampling and all120 taxonomy quarantines

New geometry sampling uses4×4 equal-angle cells per area/category, cap8 and stable SHA256(type/id) rank. It does not stop at the first records in PBF order. Four inherited sample rectangles remain unchanged: Hanoi[105.75,20.95,105.90,21.10], Da Lat[108.38,11.88,108.50,12.02], Da Nang[108.12,15.98,108.29,16.13], Hoi An[108.25,15.82,108.40,15.95]. Da Nang/Hoi An are distinct geographic areas within one travel cluster.

Future Overture acquisition replaces substring matching and LIMIT120 with an exact current-taxonomy whitelist and deterministic cell/category rank8 (<=384/window). The revised SQL actually executed against synthetic local Parquet, including gas-station/beer-garden rejection; **no new live Overture query was performed**. Existing480 records remain unchanged and retain their historical prefix bias.

Future nodes use `extract_nodes.py` instead of the legacy DATA-01A prefix extractor. The new native local evaluation retained460 stratified real nodes, under a50000 in-window-candidate ceiling, without network transfer. That separate evaluation is external and **not added to the1141-record assessment**, to avoid mixing a second sampling cohort or inflating coverage. Its output SHA-256 is `739cf05ea9c75898fa3831094b8e8900dae01f86a8981e8216888784596a77cd`; sampling-manifest SHA-256 is `f48f181fcb08fa0680b86fea7433f823ef1ac5527b5cb4a7ef538027e0ab570e`.

All120 quarantined records were reviewed by taxonomy/reason; no historical evidence was deleted:

| Taxonomy | Count | Disposition |
|---|---:|---|
| travel_and_transportation |36|Broad service label; insufficient evidence of a transport hub|
| nursery_and_gardening_store |22|False-positive retail, not a garden attraction|
| gas_station |16|Fuel facility, not a travel transport hub|
| hardware_home_and_garden_store |12|False-positive retail|
| police_station |12|False-positive public service|
| beer_garden |10|Legitimate food/experience concept; not a botanical garden, currently unmapped|
| gardener |5|False-positive trade service|
| rv_park |3|Legitimate accommodation subtype, needs explicit Catalog category decision|
| hotel_supply_service |1|Supplier, not accommodation|
| airport_lounge |1|Legitimate transport-related facility, not a transport hub|
| parking |1|Legitimate transport-related facility, not a transport hub|
| fire_station |1|False-positive public service|

Totals:69 clear acquisition false positives,15 legitimate but unmapped types,36 broad/insufficient labels. Quarantine count remains120; a smaller percentage due to added records is not claimed as quarantine resolution. Historic names/addresses remain source claims, not province assignments. R1 only establishes structural/geographic validity; examples of potentially misleading provider labels remain a curation risk.

Bias remains: only four urban windows; named/tagged entities; unequal cell/category densities; intentionally narrow taxonomy; purposeful museum review; inherited prefix sampling; omitted incomplete/nested relations. This is not a representative national or probability sample.

## 6. Current administrative geography

Actual [HDX CKAN metadata](https://data.humdata.org/api/3/action/package_show?id=cod-ab-vnm) returned200. Dataset `cod-ab-vnm`, version **v02**, reports GSO origin, OCHA ROAP contribution and OCHA/HDX QA. Boundaries created **2025-07-01**, valid/reviewed **2025-09-25**. Metadata modified2026-11-23; ZIP resource last modified2026-01-26. These are distinct timestamps. Source license is **CC BY3.0 IGO**, as declared in the metadata; attribution/change notice is retained in [the source registry](../data/data01b01-source-registry.json).

Downloaded ZIP:28415237 bytes. Used only `vnm_admin1.geojson` (48313077 uncompressed bytes), with34 unique admin1 P-codes, country VN and CRS84 longitude/latitude. All34 supplied Vietnamese names matched the existing current-unit registry after normalizing the city prefix, with no missing/unexpected unit. Original geometry:15 polygons,19 multipolygons. Raw An Giang/VN91 has one ring self-intersection. The controlled derived repair preserves the **exact nonzero boundary-segment multiset** and changes relative area by **8.614053690944828e-15**; a material change or nonpolygonal result fails closed. Original ZIP/member bytes remain unchanged. All34 derived geometries validate. No positive-area pairwise overlaps above1e-12 square degrees were observed.

This is an attributable humanitarian COD reference, **not a new certification of cadastral/official boundary accuracy**. Names and P-codes remain as supplied, not equated silently to another code standard. Multipart geometry is retained. Sanity probes assigned a Phu Quoc interior point to An Giang/VN91 and a Con Dao interior point to TP.Ho Chi Minh/VN79; an offshore point at114°E,11°N remained unassigned. These checks do not certify complete island or sovereignty coverage.

Assignment requires exactly one covering polygon and >60m approximate clearance from its boundary.1133 records assigned: Hanoi/VN01=402, Lam Dong/VN68=231, Da Nang/VN48=500. Seven coastal/border points are deliberately unresolved (approximately13.57–54m from boundary); Tien Sa port is outside this land-boundary representation and unresolved. All eight IDs/coordinates/reasons are in [boundary-audit.json](../../data/vietnam/data01b01/boundary-audit.json). No province was guessed from a name, cluster or obsolete Quang Nam address. Local distance scaling is conservative screening, not survey-grade measurement.

## 7. Wikidata diagnosis and independent R2 decisions

Exactly **two** newly permitted diagnostic requests were reserved in an external ledger and sent, with the existing descriptive project/contact User-Agent, no retries, no redirects, proxy or identity rotation:

1. Bounded Action API `wbgetentities` Q1858 labels vi/en, maxlag5:403,141 bytes,0.143s.
2. Official `Special:EntityData/Q1858.json`:403,141 bytes,0.037s.

Both denial bodies SHA-256: `5acd94d243dd7f528c9d94bf959426aec35285cfc605553743cc3251acbc5212`. The [Wikimedia UA policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy) and [Wikidata data-access documentation](https://www.wikidata.org/wiki/Wikidata:Data_access) were consulted.403 alone does not establish whether origin/CDN/network policy caused refusal. No more Wikidata entity/diagnostic requests were made and no Wikidata records were accepted. Ordinary reference browsing is separate from those two data-client attempts.

Primary institution/operator pages were reviewed directly and retained with URL/date/status/hash externally. R2 means reviewed **identity/category/locality**, plus a cited source address; coordinates, entrance, operating capacity, hours, fees, accessibility and availability are not automatically verified. Reviewer is explicitly **Codex source-text review**, not owner approval, physical inspection or a commercial audit.

| Cluster/type | Source entity | Independent reference | Decision |
|---|---|---|---|
| Hanoi attraction |osm:way/340128580, Hoa Lo museum/prison|[Administering institution](https://hoalo.vn/)|R2; identity/locality/street-number agree|
| Hanoi accommodation |osm:node/442033049, Somerset Grand Hanoi|[Owner property directory](https://www.capitaland.com/en/find-a-property/global-property-listing/lodging/somerset-grand-hanoi.html)|R2; named lodging identity and locality, not independently surveyed point|
| Da Lat attraction |osm:node/1152350875, Lam Dong Museum|[Museum contact](https://baotanglamdong.com.vn/contact)|R2 headquarters identity; current website/raw-OSM hours conflict remains unresolved|
| Da Lat accommodation |osm:node/1152317443, La Sapinette|[Operator contact](https://lasapinette.com/lien-he/)|R2 identity/locality; no rating/capacity/availability imported|
| Da Nang–Hoi An attraction |osm:way/302872188, Cham Sculpture Museum|[Institution](https://chammuseum.vn/)|R2 institutional identity; adjacent-street wording differs, both source claims retained|
| Da Nang–Hoi An accommodation |osm:node/2985700733, Sanouva Danang|[Operator contact](https://www.sanouvadanang.com/en/contact/sanouva-danang-hotel.html)|R2; distinct from same-brand Saigon property|

Anantara/`osm:node/2271214793` stays **R2-candidate, not verified**. Its homepage and ordinary linked contact request returned403 to the pipeline, although browser-indexed official content was visible. A material OSM/website-GPS discrepancy also needs resolution. No page-access bypass or coordinate correction was attempted.

The six accepted pages returned200 and passed retained-body checksums and reviewed fact-text checks. [identity-reviews.json](../../data/vietnam/data01b01/identity-reviews.json) contains every dated field scope, reviewer, independence declaration, decision and uncertainty, including the rejected candidate. Unreviewed, denied, correlated, tampered or coordinate-conflicting evidence cannot promote. No provider confidence is treated as independent verification. Full HTML/photos/marketing text are not committed; minimal factual annotations and citations do not imply a blanket redistribution license.

## 8. R3 and exact ORM compatibility gaps

Reinspected `services/api/app/domain/models/catalog.py`, `domain/models/atelier.py`, both canonical SQL revisions and `modules/atelier/service.py`, `validator.py`, `pricing.py`. The detailed field-level matrix is in [DATA01B_01_PIPELINE_AND_PLANNING_GAPS.md](../data/DATA01B_01_PIPELINE_AND_PLANNING_GAPS.md); baseline mapping remains intact.

Required path remains Destination + DataSource → Place → PlaceProvenance, with real UUID/FK/slug/category/geography constraints. No separate accommodation or transport-reference table is invented. An external city source ID, cluster or province is not an ADORA destination UUID.

Atelier eligibility requires active destination/place and fresh joined verified_fact/curated_editorial provenance, valid source policy, bounded candidate IDs and a matching versioned pricing context. External R2 is not an automatic authenticity-tier assignment. All1141 destination UUIDs, evidenced intensity/minimum-duration fields and monetary/availability facts remain unknown. Service defaults intensity3/minimum15 are assumptions, not acquired facts.48 raw hours are not parsed weekday windows. Geodesic separation is not road travel time; route/day feasibility and accessibility remain unreviewed.

**R3=0** is intentional. A separately authorized isolated backend fixture could test plumbing, but no fixture or production import is authorized here, and synthetic prices/durations would still not establish real-world planning facts. No commercial offer, hotel room availability or departure schedule is inferred.

## 9. Workspace, hashes, processing and network measurements

External root: `F:\Coding\Adora System Mega Project\adora-data-workspace`.

| Artifact | SHA-256 |
|---|---|
| Final batch manifest |fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159|
| Final normalized semantic digest |2f4483fa95383150ccc44430e8cf835c30a6124a69bd1d75e1d3bcb1978b21e6|
| Final curated semantic digest |316fd6e9e8fadf3b7caa5c474a80193d6085daa3d14f6a90fb3dfbd85dfb49ac|
| HDX ZIP |0a74e8ee18eb84b21f980fa4bd2a3135d2bc42fbd6e31450472368ff48abe41b|
| HDX metadata |fb766e0054e39a9f5ec55b9cfec61d768e91088bd0ad3a81454e02df58eb6b54|
| Geography diagnostic |03c6aee35e3788924979a991a993761e00c620f4b4e439b669bfd9205068c056|

Physical output-file hashes and sizes, parent/source references and policy hashes are in [batch-manifest.json](../../data/vietnam/data01b01/batch-manifest.json). The export manifest distinguishes byte hashes from semantic JSON digests. Original source image/assets are irrelevant and unchanged.

- Initial geometry extraction23.108s; additional local pool pass22.988s; independent CLI extraction22.759s. These are sequential reruns, not acquisition counts. Independent native extraction peak working set **1827065856 bytes** (~1.70GiB), measured with Windows GetProcessMemoryInfo.
- Final-v2 offline build **5.504s**, peak working set **376684544 bytes** (~359.2MiB); network calls during build0. No extraction-process memory measurement is invented for the earlier ad-hoc runs.
- Metered new source HTTP response bodies: **30112195 bytes**, including HDX metadata/archive, successful and denied evidence pages, and both Wikidata denial bodies. PBF additional network bytes0; Overture additional requests0. Failed UGA COD service connection is recorded separately.
- That payload total excludes headers, research-browser traffic and optional-tool installation, whose transfer bytes were not metered. It is not represented as total NIC traffic. Shapely2.2.0/NumPy2.2.6 tool installation report is external; no existing dependency version was changed.
- Final batch **10157402 bytes**; external workspace measured **428908254 bytes** after the separate node evaluation. The aggregate acquisition summary retains its earlier export-time total428539332 bytes, not falsely relabelled as the final total. Repeated aggregate export preserves that labelled first-export inventory observation and revalidates dataset/source content; a subsequent export replay succeeded after the node evaluation.

Raw evidence locations: `data01b01-discovery/`, `data01b01-extraction-replay/`, `data01b01-geographic-review.json`, `data01b01-node-sampling-evaluation/`; final stage/normalized/curated/manifests/reports under `coverage-20261126-final-v2/`. Historical batches, temporary/provisional evidence and the external two-call Wikidata ledger are retained. Only compact review annotations, aggregate summaries, manifests and code are proposed for Git.

## 10. Commands, tests and defects repaired

Executed with project-local Python3.12, DuckDB1.5.6, osmium4.3.2, Shapely2.2.0/GEOS3.14.1, NumPy2.2.6, httpx0.28.1, Ruff0.17.3, mypy1.20.2 and pytest8.4.2.

```powershell
services/api/.venv/Scripts/python.exe tools/travel-data/run.py replay --workspace '..\adora-data-workspace' --batch pilot-20261126-final-v1
services/api/.venv/Scripts/python.exe tools/travel-data/extract_geometry.py --workspace '..\adora-data-workspace' --output data01b01-extraction-replay
services/api/.venv/Scripts/python.exe tools/travel-data/harden.py build --workspace '..\adora-data-workspace' --batch coverage-20261126-final-v2 --reviews data/vietnam/data01b01/identity-reviews.json
services/api/.venv/Scripts/python.exe tools/travel-data/harden.py replay --workspace '..\adora-data-workspace' --batch coverage-20261126-final-v2
services/api/.venv/Scripts/python.exe tools/travel-data/export_hardening.py --workspace '..\adora-data-workspace' --batch coverage-20261126-final-v2
services/api/.venv/Scripts/python.exe tools/travel-data/extract_nodes.py --workspace '..\adora-data-workspace' --output data01b01-node-sampling-evaluation
services/api/.venv/Scripts/python.exe -m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests -q
services/api/.venv/Scripts/python.exe -m ruff check tools/travel-data
services/api/.venv/Scripts/python.exe -m ruff format --check tools/travel-data
services/api/.venv/Scripts/python.exe -m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data/collect_boundaries.py tools/travel-data/export_hardening.py tools/travel-data/harden.py tools/travel-data/extract_geometry.py tools/travel-data/extract_nodes.py tools/travel-data/run.py tools/travel-data/travel_data tools/travel-data/tests
git -c safe.directory='F:/Coding/Adora System Mega Project/adora-system' diff --check
```

| Gate | Observed outcome |
|---|---|
| Accepted parent replay |PASS, unchanged curated digest|
| New immutable final-v2 replay |PASS, exact recomputation and hashes|
| Independent native geometry replay |PASS, same366 sampled records excluding actual local read timestamp|
| Focused pytest |**56 passed, 0 failed, 0 skipped**, final run 0.82s; includes 29 original and 27 new cases|
| Ruff |PASS|
| Ruff format check |PASS,19 files already formatted|
| Strict mypy |PASS,17 source files; narrowly scoped untyped-Shapely import override|
| Diff whitespace check |PASS|
| Production/database import |NOT RUN / not authorized; no importer exists|

New tests cover mixed node/way/relation IDs, real native synthetic geometry extraction, missing-node safety, relation holes/dangles, coordinate/point semantics, deterministic stratification, exact taxonomy filtering, actual synthetic-Parquet SQL execution, province shared borders/islands/overlap/CRS/count rejection, evidence scope/correlation/HTTP failures/tampering, R2/R3 limits, replay path/checksum protection, empty inputs and bounded source failures. Synthetic tests are distinct from the measured real pilot.

Development failures were investigated and repaired: installed osmium IdFilter uses a positional ID list; DuckDB synthetic SQL fixtures required explicit reserved-name aliases; JSON pool/selected comparison required canonical values and stable ordering. No existing assertions were removed. A costly all-vertex Hausdorff boundary check was replaced with an exact linear-time boundary-segment multiset check; actual source geometry/area evidence remains preserved. No complete backend suite was needed because no shared application dependency or behavior changed. The new boundary collector is mocked/tested, not misreported as another live download.

## 11. DATA-01B-02 nationwide scale-up plan

This is a proposal, not execution authorization.

1. **Approve data policy first:** review the derived COD repair and reference accuracy, ODbL/CDLA/IGO attribution/redistribution boundaries, institution/operator fact reuse, category decisions and R2 review scope. Select operational destination identity rules separately from34 provincial units. Keep production import disabled.
2. **Freeze inputs:** retain the existing PBF snapshot and current HDX hashes. A newer release requires metadata/resource-size/license review and a separately identified immutable batch. Do not overwrite this pilot or automatically follow mutable latest URLs.
3. **Bound a national local scan:** process the existing PBF by province/window tiles with native filtering. Use the new stratified node selector and complete-geometry adapter; retain all source IDs and candidate counts before sampling. Adapt national caps through measured tile pilots and spill-to-disk design before exceeding the current50000-node/30000-named-geometry/600000-reference ceilings. A cap hit is a stopped/incomplete tile, not a complete national result. Budget working RAM from the measured1.70GiB native peak; do not parallelize unconstrained national scans.
4. **Stage Overture expansion:** inspect STAC release and files before transfer; begin with at most two nonpilot province tiles, retaining exact taxonomy/per-provider lineage. Proposed first network tranche <=96MiB metered bodies, per-response/range caps unchanged; stop and review measured bytes/coverage before scaling to all34. No unbounded country scan or cloud upload. Recheck that spatial/category caps prevent lodging density from crowding out attractions/transit.
5. **Resolve candidates conservatively:** ID-first blocking and compatible geometry/type, then name/distance review. Add polygon/node component/entrance checks before treating same-name buildings as one entity. Keep uncertain cases, including the nine current pairs, in a versioned decision queue with source evidence rather than inferring independent corroboration from QIDs/provider confidence.
6. **Expand independent review deliberately:** start with at most two attraction and two accommodation reviews plus one transport-reference review per province (review-work cap170, not a required R2 yield). Use permitted first-party evidence and explicit field-scoped reviewer decisions; batch/lawful-access limits must be approved before broader requests. Wikidata remains disabled unless a separately authorized policy-compliant access resolution succeeds. No access-control workarounds or commercial availability scraping.
7. **Audit geography and planning gaps:** publish per-province/type/source assignment, missingness, quarantine, duplicate and independently reviewed coverage; keep coastline/border cases unresolved. Resolve destination/FK and source/refresh policy through a later reviewed isolated import design. Explicitly review intensity/duration/hour/transfer assumptions and illustrative pricing separately from actual commercial facts. R3 stays zero until a genuine bounded eligibility demonstration exists; do not force a planning-ready quota.
8. **Scale-up acceptance:**100% retained source/parent/output checksum coverage; deterministic tile replay; every rejected/incomplete tile and boundary/duplicate conflict explicitly dispositioned; per-province representation gaps visible; reproducible resource/network metrics; all focused regression gates green; licensing and proposed import decisions reviewed. Supabase/Gemini/deployment remain out of scope unless separately authorized.

## 12. Changed files, final integrity and limitations

Modified: `tools/travel-data/README.md`, `pyproject.toml`, `requirements.txt`, `run.py`, `travel_data/acquire.py`. Changes are limited to tool documentation/dependencies/type configuration, future acquisition sampling and its correct per-area cap.

New tools: `collect_boundaries.py`, `extract_geometry.py`, `extract_nodes.py`, `harden.py`, `export_hardening.py`; new modules `travel_data/coverage.py`, `administration.py`, `hardening.py`, `sampling.py`; focused tests `tests/test_hardening.py`, `tests/test_hardening_io.py`.

New documentation: this report, `docs/data/DATA01B_01_PIPELINE_AND_PLANNING_GAPS.md`, `docs/data/data01b01-source-registry.json`. New compact data evidence: eight JSON files in `data/vietnam/data01b01/` (seven exported aggregates plus identity reviews). No full POI/geometry/HTML/PBF library is proposed for Git.

No staging or commits were performed. The exact final short status is recorded below after final checks. Owner archive SHA-256 remains **ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b**, untracked and untouched. No application source, backend dependency lock, migration, root `.env`, historical report/baseline or original data normalizer changed. Only the original active worktree exists.

Remaining limitations: sparse six-identity field review, denied Wikidata access, unresolved Anantara location evidence, unapproved planning attributes/FKs, historical sampling bias, incomplete relation geometries,120 retained taxonomy quarantines, nine ambiguous pairs, eight unassigned province cases and conditional public dataset licensing. Exact byte-level replay also requires matching retained tool/input bytes; checkout line-ending changes must be inspected, not bypassed. These findings must accompany any later scale-up or importer proposal.

**Supabase writes = 0; Gemini calls = 0; migrations = 0; application deployments = 0; production seeds/imports = 0.**

Final `git status --short -uall` (nothing staged):

```text
 M tools/travel-data/README.md
 M tools/travel-data/pyproject.toml
 M tools/travel-data/requirements.txt
 M tools/travel-data/run.py
 M tools/travel-data/travel_data/acquire.py
?? data/vietnam/data01b01/acquisition-summary.json
?? data/vietnam/data01b01/batch-manifest.json
?? data/vietnam/data01b01/boundary-audit.json
?? data/vietnam/data01b01/duplicate-review.json
?? data/vietnam/data01b01/export-manifest.json
?? data/vietnam/data01b01/geometry-extraction.json
?? data/vietnam/data01b01/identity-reviews.json
?? data/vietnam/data01b01/quality-summary.json
?? docs/data/DATA01B_01_PIPELINE_AND_PLANNING_GAPS.md
?? docs/data/data01b01-source-registry.json
?? docs/reports/ADORA_DATA01B_01_COVERAGE_AND_VERIFICATION_REPORT.md
?? docs/reports/assets/unrestricted-creative.zip
?? tools/travel-data/collect_boundaries.py
?? tools/travel-data/export_hardening.py
?? tools/travel-data/extract_geometry.py
?? tools/travel-data/extract_nodes.py
?? tools/travel-data/harden.py
?? tools/travel-data/tests/test_hardening.py
?? tools/travel-data/tests/test_hardening_io.py
?? tools/travel-data/travel_data/administration.py
?? tools/travel-data/travel_data/coverage.py
?? tools/travel-data/travel_data/hardening.py
?? tools/travel-data/travel_data/sampling.py
```
