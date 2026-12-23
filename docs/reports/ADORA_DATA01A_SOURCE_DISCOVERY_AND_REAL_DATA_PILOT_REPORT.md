# ADORA DATA-01A — Source discovery and real-data pilot

Date: 2026-11-26, Asia/Bangkok.

## 1. Verdict and Git baseline

**PARTIAL SOURCE COVERAGE / REVIEW REQUIRED.** The bounded pilot acquired and assessed real Overture and OSM/Geofabrik data for all three travel clusters. Wikidata enrichment is blocked by observed HTTP403 responses. No independently verified entities or planning-ready records are claimed.

Starting branch: feature/adora-pe02-gemini-atelier-api. Starting accepted HEAD: **5824f6b578aac439657a548831d611fd583a7cd9**, the Gate B report checkpoint. Gate B and PE-02L-R2 decf899310088de665edb512b3d1b1fb1156447c ancestry were checked before changes. Created **feature/adora-data01-travel-knowledge** from that current HEAD, not main.

Implementation checkpoint: **2fbf92ad5c4714f71b6f3d7892390e7985ab1e0d**, `feat(data): add bounded Vietnam travel data acquisition pilot`. This report is a separate documentation commit; its resulting full SHA/final HEAD is returned after commit in the handoff and can be resolved by `git log -1 --format=%H -- docs/reports/ADORA_DATA01A_SOURCE_DISCOVERY_AND_REAL_DATA_PILOT_REPORT.md`.

Initial tracked tree was clean; only the protected archive was untracked. Root AGENTS was read; no additional instruction file applies to the new tools/data documentation paths. Existing architecture, backend/frontend, Gemini, auth, booking, migrations, dependencies/locks and root .env were not edited. No merge/push/deploy/history rewrite occurred.

**Supabase writes = 0. Gemini calls = 0.** No Supabase connection or production importer was used in DATA-01A.

## 2. Source-to-ORM compatibility

The actual revision0002_atelier models, both canonical SQL migrations, Catalog response/create contracts, Atelier service eligibility and deterministic Candidate validator were inspected. Full symbol-level mapping is in [DATA01A_CONTRACT_MAPPING.md](../data/DATA01A_CONTRACT_MAPPING.md).

| Acquired fact | Actual existing contract | Compatibility gap / required review |
|---|---|---|
| Destination identity | domain/models/catalog.py::Destination, baseline destinations | UUID, unique slug, name/country_code, optional geography center, active/hidden. Six city/town source candidates need identity selection; no real destination FK was resolved. |
| POI / accommodation / transport place | catalog.py::Place, modules/catalog/schemas.py::PlaceCreate | Category attraction/hotel/transport_hub, required destination FK and geography POINT4326, per-destination slug uniqueness, bounded API names/slugs, attributes JSON object. No separate accommodation or transport table exists. |
| Source/license | domain/models/atelier.py::DataSource | source_type=open_data and real source UUID must precede provenance insertion. Field-level license mixtures cannot be collapsed into a false single license. |
| Source identity/verification | atelier.py::PlaceProvenance | Real Place/DataSource FKs, external ID/URL, retrieval/verification/refresh fields, allowed authenticity tier and reference_only commercial status. R0–R3 are not database enum values. |
| Photos | catalog.py::PlaceMedia plus0002 media provenance fields | No photos acquired; image licensing/media key/attribution must be separately reviewed. |
| Commercial availability/prices | catalog.py::ServiceOffer, inventory models | A POI does not provide partner ownership, offer price, dated capacity or a transport arrival FK. None is invented. |
| Planner eligibility | modules/atelier/service.py::AtelierService.execute; validator.py::Candidate | Requires active destination/place, fresh verified_fact/curated_editorial provenance and current eligibility. The service has conservative intensity/minimum-duration defaults; these are assumptions, not acquired facts. Pricing/profile/transfer context also remains unresolved. |

Public Catalog filtering is status-based (`CatalogRepository` in modules/catalog/repository.py); it is not independent source verification. All staging records remain hidden/reference-only proposals. There is no migration, UUID allocation, Catalog publication or importer in this tool.

## 3. Source registry and license decisions

Machine-readable registry: [source-registry.json](../data/source-registry.json).

| Source | Actual access / version | Decision for this pilot |
|---|---|---|
| Overture Places | Release **2026-11-18.0**, schema **2.0.0**, STAC-selected AWS GeoParquet range reads | **GO** for internal acquisition. Per-field licenses/lineage retained; redistribution still conditional on applicable notices. |
| OSM via Geofabrik | PBF replication snapshot **2026-11-24T21:21:23Z** | **CONDITIONAL**: internal assessment performed; public combined-database licensing/attribution scope requires review. |
| OSM via Overpass | Two successful area responses, then HTTP502 | **NO-GO for further live calls here**; partial raw responses preserved, excluded from final assessment. |
| Wikidata | Action API403; official linked-data endpoint403 | **CONDITIONAL / runtime disabled**. Structured CC0 access is documented, but no successful entity response was acquired. |

Current Overture documentation uses **taxonomy**, not removed legacy categories, and says the current Places theme contains no OSM data. This does not certify each entity's accuracy/independent evidence or apply to Overture divisions/transportation. [Places guide](https://docs.overturemaps.org/guides/places/), [schema reference](https://docs.overturemaps.org/schema/reference/places/place/), [DuckDB access](https://docs.overturemaps.org/getting-data/duckdb/).

Observed base providers among480 Places: Meta474, Microsoft4, AllThePlaces2. All480 also have Overture property-level confidence provenance; these are not480 additional independent entities. Preserve each sources entry's provider/resource/record_id/property/license/version/update_time and the source feature id/version. [Overture licensing](https://docs.overturemaps.org/attribution/).

CDLA data sharing requires the agreement text; Apache-licensed fields, if acquired later, need applicable license/NOTICE/change notices; CC0 does not confer rights in linked images. The pipeline retains explicit record-level license codes and flags unknown licenses rather than guessing. [CDLA-Permissive2.0](https://cdla.dev/permissive-2-0/).

OSM attribution and ODbL database/produced-work obligations remain relevant to public reuse. Keeping OSM provenance separate does not automatically make a derived mixed database freely relicensable. No raw data/POI database is published or committed in this checkpoint. [OSMF attribution](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines), [ODbL](https://opendatacommons.org/licenses/odbl/1-0/).

Wikidata structured entity data is CC0; article text, linked imagery and other namespaces have different rules. Shared QIDs would identify entities but would not establish independent factual corroboration. Both observed403 access failures are reported as access failures, without inventing a policy, authentication or licensing root cause. [Wikidata access](https://www.wikidata.org/wiki/Wikidata:Data_access).

## 4. Geographic sampling boundaries

These are deliberately chosen **sampling windows**, not administrative polygons or complete travel-region boundaries. Coordinates are longitude/latitude WGS84.

| Area | Cluster | West, South, East, North |
|---|---|---|
| Hanoi urban | hanoi | 105.75,20.95,105.90,21.10 |
| Da Lat urban | dalat | 108.38,11.88,108.50,12.02 |
| Da Nang urban | danang-hoian | 108.12,15.98,108.29,16.13 |
| Hoi An urban | danang-hoian | 108.25,15.82,108.40,15.95 |

Da Nang/Hoi An are two distinct windows, not a single city footprint. The current34-unit name registry follows the [government administrative-unit reference](https://xaydungchinhsach.chinhphu.vn/chi-tiet-34-don-vi-hanh-chinh-cap-tinh-tu-12-6-2025-119250612141845533.htm) and Resolution202/2025/QH15. No authoritative boundary geometry was acquired. **All773 current_province assignments remain unresolved.** No province is guessed from a POI name, sampling window or potentially stale address region.

## 5. Actual acquisition and processing

### Overture

The pinned STAC collection has16 partitions. Metadata bbox checks selected exactly two AWS assets (part00013 and part00015), whose full sizes are729,011,761 and744,958,748 bytes. Neither was fully downloaded. The local range-only gateway allows only the pinned AWS release path and meters all source payloads under96MiB, with bounded individual bodies. DuckDB uses one thread and512MiB memory, httpfs and no spatial extension. Geometry is decoded from original WKB point doubles; float32 bbox values are used for pruning only.

Actual successful acquisition: **480 records, 26,621,377 HTTP payload bytes, 46.917 seconds**;71 range responses and26 metadata/HEAD responses were recorded. Each window has a120-row cap. The broad extraction regex admitted some similarly named retail/service categories; the explicit normalization mapping quarantines them. This is a prefix-limited discovery sample, not a representative census. Raw JSON, STAC metadata, Parquet range bodies and hashes remain external.

### OSM/Geofabrik

HEAD reported **334,185,859 bytes** with ETag/Last-Modified. Before that download, local resource checks measured34,049,417,216 total physical bytes (~32GiB),9,250,873,344 available bytes, and292,620,148,736 free disk bytes. A transfer plan preceded download; the file was capped at350,000,000 bytes and streamed without a node-location index. This satisfied the prompt's conditional national-PBF allowance.

The published MD5 and actual file byte count matched. SHA-256:

`57eb223a549739f402c0911ac6db3450470d651e76003c6b2049f34446ba1ccc`

MD5: `31c3d46bdb1aa4e0f037809b4b069c2c`. The mutable latest URL is not an immutable release identifier; retain these bytes/hash and actual header snapshot. Observed Last-Modified was2026-11-24, and the PBF header snapshot was2026-11-24T21:21:23Z. No claim is made that the proxy's latest response contained November26 data. [Geofabrik metadata](https://download.geofabrik.de/asia/vietnam/index.html).

Retained only named nodes matching the windows/types, at most30 per area/type: **293 records**. Ways/relations and most polygons are omitted, making coverage incomplete. The original acquisition plus Python-per-node scan took **435.890 seconds**; payload bytes were **334,185,916**, including57 checksum bytes. Observed collector working memory was approximately58MB. A proposed stop was not executed because the collector had already completed; no process was terminated or interrupted.

The final code adds a native key prefilter. A separate **offline scan of the same retained PBF** reproduced all293 envelopes exactly in **1.628 seconds**, with zero network calls. This is not substituted for the original acquisition timing and is not a controlled general-purpose benchmark. Evidence: external manifests/native-extract-verification.json.

### Access failures and retained diagnostics

AttemptA retained18 successful Overture metadata responses (50,905 bytes) before detecting the AWS/Azure mirror parsing error; this was corrected before Parquet acquisition. Overpass returned200 twice (186 raw elements,65,223 payload bytes), then502; the partial extract was excluded from the final dataset. The current adapter preserves earlier complete area results on future HTTP failure, and its CLI entry remains disabled here. No public Nominatim call occurred.

Wikidata Action API returned403 on the first bounded city search. One documented linked-data access method also returned403; a metadata probe repeated that observation after a local evidence-path error was fixed. No entity response or aliases were invented, and the live adapter is disabled. AttemptA elapsed78.906 seconds. Its transient data/metrics remain separate from successful acquisitions, not silently counted as completed enrichment.

The successful source lineage totals **360,807,293 payload bytes** (Overture + Geofabrik/checksum). This is source payload accounting, excluding protocol overhead, package installs, browser research and separate discovery/error probes. Final offline normalization/review took0.676 seconds and acquired zero new network bytes. It reuses checksummed parents rather than downloading again.

## 6. Exact final record counts

Final batch: **pilot-20261126-final-v1**. Source rows and provisional entities are both773; this does not prove773 distinct real-world entities because two possible duplicates remain unresolved.

| Source | Cluster | Destination candidates | Attractions | Accommodation POIs | Transport hubs | Quarantined other taxonomy | Total |
|---|---|---:|---:|---:|---:|---:|---:|
| Overture | Hanoi | 0 | 67 | 29 | 2 | 22 | 120 |
| Overture | Da Lat | 0 | 4 | 108 | 1 | 7 | 120 |
| Overture | Da Nang–Hoi An | 0 | 39 | 110 | 0 | 91 | 240 |
| OSM/Geofabrik | Hanoi | 1 | 30 | 30 | 30 | 0 | 91 |
| OSM/Geofabrik | Da Lat | 2 | 29 | 30 | 6 | 0 | 67 |
| OSM/Geofabrik | Da Nang–Hoi An | 3 | 60 | 60 | 12 | 0 | 135 |
| **Total** | | **6** | **229** | **367** | **51** | **120** | **773** |

Cluster totals: Hanoi211, Da Lat187, Da Nang–Hoi An375. Within the last cluster the OSM sample is70 Da Nang and65 Hoi An; Overture contributes120 to each window. Six city/town nodes are source identity candidates, not six approved ADORA destination records.

## 7. Quality, deduplication and unknowns

| Metric | Actual result |
|---|---|
| Internally license-eligible | 773/773; public redistribution approval remains false |
| Valid WGS84 coordinate / nonempty identity rates | 100% / 100%; structural validity is not accuracy/existence verification |
| R0 / R1 / R2 / R3 | **120 / 653 / 0 / 0** |
| Quarantine | 120 taxonomy_requires_manual_mapping; no automatic publication |
| Exact source duplicates / strong-ID merges | 0 / 0 |
| Name/geospatial review candidates | 2, one OSM-only pair and one Overture-only pair; neither merged |
| Independent-evidence verification | 0 records |
| Records with retained aliases | 80 |
| Missing current province / description / evidenced duration / intensity / destination UUID | 773 each |
| Missing raw opening hours | 749;24 have raw strings, not validated planner windows |
| Missing fees / hotel prices / transport availability | 773 each; all remain null |

R1 is source-backed geographic/structural validity, not the database verified_fact tier. R2 requires reviewed identity evidence; R3 additionally requires real backend context and fresh eligible provenance. This checkpoint intentionally contains no R2/R3 promotion path. Provider confidence, matching names, shared QIDs and retrieval timestamps are not substituted for those checks.

Explicit taxonomy mapping prevents gas/police/fire stations from becoming transport hubs, hotel suppliers from becoming hotels, and gardening shops/beer gardens/parking from becoming attractions. The120 discovered false-positive/out-of-scope categories remain visible in quarantine counts. No invalid-price defaults, hotel offers, schedules, routes, partner relationships, availability or activity durations were fabricated.

## 8. Workspace, files and reproducibility

External workspace was absent before this task; it was created without overwriting owner data:

`F:\Coding\Adora System Mega Project\adora-data-workspace`

It contains batch-local raw/staging/normalized/curated/manifests/reports/cache directories. At inventory time it held **141 files / 374,583,830 bytes** including retained diagnostics and repeated small review outputs, one PBF and Parquet range cache. No full national source duplicate or raw library is committed. The final batch points to C, and C points to B through manifest hashes; replay verifies these references, raw/output hashes and range-cache hashes.

Committed files: tools/travel-data/{README.md,requirements.txt,pyproject.toml,run.py,export_summary.py,travel_data/{__init__.py,core.py,acquire.py,geofabrik.py},tests/test_pipeline.py}; docs/data/{source-registry.json,DATA01A_CONTRACT_MAPPING.md}; data/vietnam/{quality-summary.json,batch-manifest.json}; this report. Machine artifacts contain aggregate metrics, not individual POIs or credentials.

Source adapters/readers use Python3.12.3, DuckDB1.5.6, osmium4.3.2 and existing httpx0.28.1. Only the two optional data-reader wheels were added to the existing local virtual environment with --no-deps; their independent tool requirements are pinned. Existing application manifests/lockfiles and dependency versions were unchanged; pip check passed. No global installation or PATH modification occurred.

Reproduce verification without live sources:

```powershell
.\services\api\.venv\Scripts\python.exe tools/travel-data/run.py replay --workspace "F:\Coding\Adora System Mega Project\adora-data-workspace" --batch pilot-20261126-final-v1
.\services\api\.venv\Scripts\python.exe tools/travel-data/export_summary.py --batch "F:\Coding\Adora System Mega Project\adora-data-workspace\pilot-20261126-final-v1" --diagnostic-batch "F:\Coding\Adora System Mega Project\adora-data-workspace\pilot-20261126-a"
```

The exporter refuses different existing aggregate files. Replay is read-only and produced **replay_identical**. Curated digest: `2410c2acc940b22b1e36f7ddf79508b2863f4a0697988404360ab34d801a3ef2`; normalized digest: `8a77217a0f5330e52b7fab3f7d52a7a7f0171b402b34e74d7cfb774433de391`.

Fresh acquisition requires explicit enabled sources and a new unique batch ID; documented in tools/travel-data/README.md. Historical network responses cannot be recreated from Git alone without the external raw workspace. The early broad/limited selection is biased and not asserted to rerun with identical network row ordering; retained raw envelopes and offline assessments are reproducible. A failed initial empty-source review checkpoint was preserved, corrected and followed by a new batch rather than overwritten.

## 9. Tests and safety checks

Commands executed with the project-local Python:

- `-m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests -q --tb=short`: **29 passed**, final run0.48 seconds; no skipped/failed tests.
- `-m ruff check tools/travel-data`: PASS.
- `-m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data`: PASS,7 source files.
- `-m pip check`: PASS, no broken requirements.
- Real retained PBF/native-filter equality: PASS,293 identical envelopes; no network.
- Full retained-source replay and aggregate export: PASS; current normalizer hash checked.
- Git staged inventory, diff --check and protected ZIP hash: checked before checkpoints.

Synthetic tests cover Vietnamese Unicode/aliases; invalid/NaN/missing coordinates; exact taxonomy and license/provenance; duplicate and conflicting IDs; ambiguous names; deterministic reruns; honest R0/R1/R2/R3 counts; empty/error responses/partial preservation; byte caps/public-host allowlist; external-workspace isolation; no database/provider imports; tampered inputs; and native node filtering. Synthetic fixtures were never used to fill missing live data.

The initial schema/license/empty-review issues were repaired from actual observed metadata and tests. No production API/database tests, cloud migrations, seeds or live model calls were run. The full backend suite was not rerun because accepted application behavior/dependencies were not modified; focused data-tool checks and dependency consistency were sufficient for this scope. No browser or hosted CI result is claimed.

## 10. DATA-01B recommendations and final state

Next, review the120 quarantines and two ambiguous pairs; obtain permitted Wikidata access and actual independent checks; expand from node-only to bounded ways/relations; acquire licensed authoritative34-unit boundary geometry; agree which city/region identities become operational destinations; establish per-field freshness and hours parsing; and review ODbL/CDLA publication obligations before any database import design. Real accommodation/transport coverage is reference-only; no commercial partners, inventory or pricing should be inferred.

Keep source adapters/raw bytes isolated from runtime. A future importer needs separate authorization, reviewed FK/slug mappings, publication gates and a non-production rehearsal; it is not implemented here. No DATA-01B work has started.

Final branch remains feature/adora-data01-travel-knowledge. After the report checkpoint, tracked changes are checked committed and the exact expected remaining status is:

```text
?? docs/reports/assets/unrestricted-creative.zip
```

The protected archive remains unmodified/untracked, SHA-256 `ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`. Final full report HEAD is returned in chat after commit; no unrelated source or historical reports changed.

**Supabase writes = 0. Gemini calls = 0.**

**ADORA DATA-01A — PARTIAL SOURCE COVERAGE / REVIEW REQUIRED**
