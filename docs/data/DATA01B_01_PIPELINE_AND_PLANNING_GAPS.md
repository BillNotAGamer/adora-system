# DATA-01B-01 pipeline and planning gaps

This phase hardens an external review dataset. It does not implement an importer or change ADORA's application contracts. Historical DATA-01A inputs, reports, registry and normalized/curated bytes remain intact.

## Reproducible boundaries

Use `services/api/.venv/Scripts/python.exe`; optional acquisition wheels are pinned separately in `tools/travel-data/requirements.txt`. Shapely2.2.0 and NumPy2.2.6 were added only to that existing local environment, without changing backend requirements/locks or existing package versions. Unannotated Shapely imports have a module-specific mypy override; strict typing still applies to the tools themselves.

The final immutable batch is `coverage-20261126-final-v2` under `F:\Coding\Adora System Mega Project\adora-data-workspace`. Raw boundary/primary-page evidence and the two-request Wikidata ledger remain in `data01b01-discovery`. Geometry inputs come from the independently repeated `data01b01-extraction-replay` extraction with actual process timestamps. The preliminary `coverage-20261126-v1` and its provisional aggregate export are retained externally, not overwritten or treated as additional records. Nothing reads `.env`, imports application persistence/providers or has a production import command.

```powershell
# Existing accepted parent replay, no writes/network
.\services\api\.venv\Scripts\python.exe tools/travel-data/run.py replay --workspace "..\adora-data-workspace" --batch pilot-20261126-final-v1

# New immutable batch replay, no writes/network
.\services\api\.venv\Scripts\python.exe tools/travel-data/harden.py replay --workspace "..\adora-data-workspace" --batch coverage-20261126-final-v2

# Re-extract pinned PBF into a NEW external directory, no downloads
.\services\api\.venv\Scripts\python.exe tools/travel-data/extract_geometry.py --workspace "..\adora-data-workspace" --output NEW-GEOMETRY-DIRECTORY

# Rebuild assessment only with the retained checksummed discovery inputs and reviewed evidence
.\services\api\.venv\Scripts\python.exe tools/travel-data/harden.py build --workspace "..\adora-data-workspace" --batch NEW-BATCH --reviews data/vietnam/data01b01/identity-reviews.json

# Verify and export aggregates; refuses to replace differing existing aggregates
.\services\api\.venv\Scripts\python.exe tools/travel-data/export_hardening.py --workspace "..\adora-data-workspace" --batch coverage-20261126-final-v2
```

`collect_boundaries.py --workspace "..\adora-data-workspace" --output NEW-BOUNDARY-DIRECTORY` provides an explicit future network re-acquisition path for the reviewed HDX metadata/resource only. It has bounded requests, a pre-transfer plan, fixed public endpoints and a pinned resource digest. It was verified with mocked HTTP; the actual acquisition this session preceded that CLI and its preserved scripts/logs remain external. Do not rerun Wikidata diagnostics: the two-request budget is exhausted.

`harden.py` verifies retained parent outputs and transitive manifests, the original PBF, HDX ZIP, all retained discovery input hashes and policy hashes; `replay` also verifies new output checksums and recomputes the complete result. Builds require a fresh directory. No prior batch is overwritten. Updating policy requires a separately identified new batch, not editing old results. A changed remote boundary resource fails closed and requires new review.

## Actual normalization and resolution

- Existing `core.py` remains byte-identical. The DATA-01B layer adds geometry semantics, province assignments and field-scoped evidence without retroactively changing DATA-01A.
- OSM ways require all referenced coordinates. Closed ways become polygons; valid open ways remain lines. Relation outer/inner member ways must form closed rings. Nested/non-way site members, missing members, dangling edges and invalid topology produce retained issues, never synthetic coordinates.
- Source IDs retain `osm:node/`, `osm:way/`, `osm:relation/` namespaces, version/timestamp in staging, PBF snapshot/hash, complete derived geometry and licenses. Polygon/line representative points are labelled **not verified entrances**. Vietnamese names, aliases and raw legacy addresses remain separate from current province identity.
- The geometry sample uses4×4 equal-angle cells per window/type, cap8 and stable SHA256 ranking. Two clearly labelled purposive museum records were added to support first-party review, outside that sampling claim. Original node/Overture prefix bias remains in the inherited parent. Future Overture extraction now uses the exact whitelist and equivalent stratified SQL, tested on local synthetic Parquet. `extract_nodes.py` replaces legacy node-prefix selection for future batches; its separately retained460-node real evaluation is not counted in the final1141-source-record assessment. This is not a statistical probability sample.
- Exact source duplicates, compatible strong-ID matches within100m, and same-name/proximity review pairs follow the existing conservative resolver. Two compatible node/way station identities merge; nine name/proximity pairs remain unresolved. Neither shared QIDs nor Overture provider confidence are independent factual corroboration.
- R2 requires a retained hash-verified successful first-party page and an explicit dated reviewer decision with identity/category/locality scope. Candidate, correlated, denied, tampered or coordinate-conflicting evidence cannot promote. A merged entity must consult the verified member's field scope; unrelated member claims do not become verified.
- All120 old category quarantines remain R0:69 clear acquisition false positives,15 legitimate but unmapped facilities/experiences,36 overly broad travel-service labels. Historical records are retained rather than silently removed. These decisions are enumerated in the quality summary.

## Administrative assignment

HDX COD-AB Vietnam v02 reports GSO origin, OCHA ROAP contribution and OCHA/HDX QA, with34 admin1 features, creation2025-07-01 and valid-on2025-09-25. The downloaded resource is dated2026-01-26; this is distinct from the boundary effective date. CRS84 means longitude/latitude, compatible with WGS84 point storage; it does not require axis swapping.

The raw An Giang geometry is invalid. The derived copy uses GEOS `make_valid` only when the exact nonzero boundary-segment multiset is preserved and relative area difference is at most1e-10. Measured difference:8.614053690944828e-15. All34 derived polygons validate, with no pairwise overlap above1e-12 square degrees; no source bytes are changed. This is a disclosed topological repair, not certification of official accuracy. All19 multipart features remain; Phú Quốc/Côn Đảo interior probes assign plausibly, while an offshore probe stays unassigned. Complete island/sovereignty coverage is not asserted.

Assignment requires exactly one covering province and more than60m approximate boundary clearance. Distance is a local longitude/latitude scale approximation, suitable for a conservative pilot screening threshold rather than cadastral accuracy. Seven coastal/border cases and one outside point stay unresolved. Current HDX P-codes are retained; no unsupported equivalence to a different government/ISO code system is asserted.

Primary-source `licenses` fields refer to the OSM/Overture source claims. Boundary enrichment additionally carries the COD-AB attribution/license through the batch's pinned boundary reference and separate source registry; first-party identity annotations have their own review scope/reuse limitation. A future record exporter must attach these enrichment notices explicitly rather than treating the primary-source license as a license for every field. No full-record public exporter exists here. Byte-level policy hashes intentionally require the retained tool/input bytes; changed checkout line endings are a checksum mismatch requiring inspection, not an authorization to bypass replay checks.

## Field-level R2 → R3 gap assessment

The exact model mapping remains [DATA01A_CONTRACT_MAPPING.md](DATA01A_CONTRACT_MAPPING.md). No new accommodation/transport tables are assumed.

| Field or invariant | Actual backend source | Current evidence and remaining gate |
|---|---|---|
| Destination identity/FKs | `services/api/app/domain/models/catalog.py::Destination`, `Place.destination_id`; canonical0001 | Six source city/town references are not allocated ADORA UUIDs. Clusters, current provinces and operational destinations are distinct concepts. All1141 destination UUIDs remain unresolved. |
| Place identity/geography | `catalog.py::Place`; `modules/catalog/schemas.py::PlaceCreate` | R2 validates six identities only. Required place/destination UUIDs, per-destination slug uniqueness, limits and reviewed category must be checked in a future isolated importer. WGS84 lon/lat/SRID4326 retained; representative point is not an entrance. |
| Source provenance | `domain/models/atelier.py::DataSource`, `PlaceProvenance`; canonical0002 | Source UUIDs, licenses, attribution, external ID, retrieved_at, refresh interval and field-specific evidence must be approved. Retrieval is not verification. External R2 is not a database authenticity tier and does not automatically authorize `verified_fact`. |
| Active/fresh eligibility | `modules/atelier/service.py::AtelierService.execute` candidate SELECT | Requires active destination and place; joined source/provenance; `verified_fact` or `curated_editorial`; non-null, unexpired last_verified_at; test_only excluded outside test; bounded40 candidates. No database query/import/publication was performed here. |
| Duration/intensity | `modules/atelier/validator.py::Candidate`; `service.py` candidate construction | Candidate intensity1–3 and minimum_minutes1–1440. Current service defaults3/15 when absent; these are assumptions, not acquired evidence. Both fields are unknown for all1141. Source-backed or explicitly approved planning assumptions need provenance and suitability review. |
| Opening constraints | `validator.py::Candidate.opening_hours`, `validate_itinerary` |48 raw source hour strings exist, none is converted into approved weekday windows. Unknown hours are allowed with planner warnings; Lam Dong website/raw-OSM disagreement is explicitly unresolved. Do not invent schedules. |
| Accessibility/group | `validator.py::Candidate.accessibility/max_group` | Unknown remains unknown; source wheelchair tags are unreviewed claims. Do not infer accessibility from age/gender/coordinates or a hotel label. |
| Money | `modules/atelier/pricing.py::PricingProfile`, `price`; ORM `PricingProfile` | Destination-bound versioned illustrative profile, permitted authenticity, tier, effective range, capacities and integer-VND values required. No hotel POI supplies these. All fees/hotel prices remain null; no invented category or total prices. |
| Geographic feasibility | `modules/atelier/validator.py::Leg`, `validate_itinerary` | Geodesic separation is not road travel time. Actual route/transfer assumptions, day bounds, nonoverlap and timing remain unvalidated. A polygon point need not be an arrival entrance. |
| Commercial offers | `catalog.py::ServiceOffer`, inventory/partner mappings | A hotel or station identity is not a supplier relationship, dated stock, room availability, departure schedule or booking capability. No such claims or rows are created. |

**R3=0.** A future separately authorized isolated backend fixture could validate import/eligibility plumbing, but would not turn synthetic duration/pricing assumptions into verified real-world facts. No production fixture, seed or database connection is included in DATA-01B-01.
