# DATA-01A source-to-ORM contract mapping

Revision inspected: base → 0001_adora → 0002_atelier. This is a staging mapping, **not an importer**. No production object IDs were queried or created. Existing models, APIs and migrations are unchanged.

## Actual schema and proposed staging mapping

| Source/staging fact | Existing symbol / canonical definition | Mapping and unresolved requirement |
|---|---|---|
| City identity/name/aliases/point | `services/api/app/domain/models/catalog.py::Destination`; `infrastructure/db/sql/0001_adora_baseline.sql::destinations` | name, unique slug, country_code, nullable center geography(POINT,4326), active/hidden status, UUID PK. Six OSM city/town candidates are **not** six verified tourism destinations. Review identities and allocate real destination UUIDs later. |
| Travel cluster and sample rectangle | No dedicated cluster or province table/column | External analysis grouping only. Da Nang and Hoi An remain two areas within one travel cluster; do not force one operational destination UUID. |
| Name + coordinates + source taxonomy | `catalog.py::Place`; baseline `places` | Proposed attraction/hotel/transport_hub categories. Required destination_id FK, per-destination slug uniqueness and geography location. Use longitude then latitude, SRID4326. Name ≤200 and slug ≤120 at `modules/catalog/schemas.py::PlaceCreate`; status hidden until approved. |
| Accommodation | `Place.category='hotel'` | No separate accommodation table. A hotel POI is not a stay offer, partner relationship, verified price, capacity or availability. |
| Transport-related place | `Place.category='transport_hub'` | No separate transport reference table. A station/airport point is not a route, schedule, transfer time or booking record. Gas/police/fire stations are excluded from this proposed mapping. |
| Source addresses / aliases / raw hours | `Place.attributes` JSONB object; description nullable | Retain source claims externally; future namespaced attributes may carry aliases and raw addresses/hours. Raw OSM opening_hours strings are **not** the backend's parsed weekday windows. Never put fabricated prose or planning durations into description/attributes. |
| Provider/source/license | `services/api/app/domain/models/atelier.py::DataSource`; `infrastructure/db/sql/0002_atelier_and_provenance.sql::data_sources` | source_type=open_data, name/base_url/license_code/attribution_text; real UUID source rows required before PlaceProvenance. Mixed field-level licenses cannot be collapsed into one false universal license. |
| GERS / osm:node/id / QID and retrieval lineage | `atelier.py::PlaceProvenance`; 0002 place_provenance | place_id and source_id FKs, source_external_id/source_url, retrieved_at, refresh_after_days>0, allowed authenticity tier, optional last_verified_at/confidence_grade A/B/C, commercial_status=reference_only. Unique(place_id,source_id,source_external_id). Retrieval is not last_verified_at. |
| DATA R0/R1/R2/R3 | **No matching database enum** | External proposed quality scale. R0/R1 do not justify verified_fact/curated_editorial. Proposed unverified_unknown/source_backed_stale_risk staging tier only after review; no database assignment made. |
| Photographs | `catalog.py::PlaceMedia`; 0002 license_code/attribution_text/source_url/alt_text_vi fields | No media fetched. A linked website/image URL does not confer redistribution rights. Future imports need real place FK, media key, independent license and meaningful alternative text. |
| Commercial listings | `catalog.py::ServiceOffer`; baseline service_offers | Requires real partner_id/place_id, title, kind, nonnegative integer base_price_vnd, attributes/status; transport additionally requires a distinct arrival_place_id. This pilot cannot populate these fields safely. |
| Illustrative budgets | `atelier.py::PricingProfile`; 0002 pricing_profiles | Versioned, destination FK, tier, effective range/capacities and explicit illustrative/simulated authenticity. Do not infer a pricing profile from hotel POIs or substitute zero for unknown money. |

Foreign-key ordering for a future reviewed import is Destination + DataSource → Place → PlaceProvenance (+ separately licensed PlaceMedia). Operational Partner → ServiceOffer → Inventory is a different workflow, not a consequence of acquiring POIs. No new schema is proposed here.

## Actual Atelier eligibility

`services/api/app/modules/atelier/service.py::AtelierService.execute` (planning branch; candidate query and construction near lines282–325) requires an active destination and Place, joined DataSource/PlaceProvenance, authenticity in verified_fact/curated_editorial, non-null last_verified_at and an unexpired refresh interval. test_only sources are excluded outside test. At most40 candidates are selected, with fresh eligibility rechecked before persistence.

`services/api/app/modules/atelier/validator.py::Candidate` requires UUID id/destination_id, active, intensity1–3, accessibility accessible/excluded/unknown, optional positive max_group, minimum_minutes1–1440 and optional parsed opening windows. The service currently defaults intensity3/minimum15 when missing; **those defaults are planning assumptions, not source facts**. This pipeline intentionally does not invent them or promote a POI to R3 from defaults. Unknown hours can produce itinerary warnings; the backend does not universally require known hours.

Full planning also depends on confirmed user facts, destination ownership/context, an appropriate versioned PricingProfile, bounded candidate IDs, geodesic/transfer evidence and itinerary validation (`validator.py::Proposal`, `Leg`, `validate_itinerary`; `pricing.py`). This pilot supplies none of the verified operational context or money facts. All773 records have unresolved destination UUID and fresh verification; **R3=0**.

## Proposed quality and verification policy

- R0: discovered but missing/invalid/ineligible identity, coordinate, taxonomy, license or other required review evidence. Keep raw provenance and quarantine reason.
- R1: named, internally license-eligible, valid WGS84 point inside the declared sample window and explicitly mapped taxonomy. This is geographic/structural validity, not independent proof of an operating business.
- R2: reserved for reviewed entity identity with adequate independent evidence and conflict resolution. Shared QIDs/name proximity/provider confidence do not establish this. No R2 promotion is implemented or claimed in DATA-01A.
- R3: reserved for R2 plus reviewed, current backend candidate eligibility and justified planning attributes/context. No R3 promotion/import path exists here.

The resolver merges only compatible same strong IDs with close points and matching record type; ambiguous/conflicting IDs remain review items. Same normalized name within150m is a review candidate only. Source namespaces and all member lineage remain. Overture Places currently documents no OSM contribution, but neither that theme-level statement nor an OSM↔Wikidata link certifies independent record-level facts.

The 34-unit registry follows the cited government source in source-registry.json. No authoritative boundary geometry was acquired, no completed spatial join is claimed, and all current_province values remain null. Raw Overture address regions are retained as source claims, including potentially obsolete labels.

## DATA-01B decisions, not authorized implementation

Review the two name/proximity matches and120 taxonomy quarantines; obtain permitted Wikidata access and independently check high-value POIs; add way/relation spatial extraction; acquire approved current boundaries with provenance; select actual destination identities; convert only evidenced hours/attributes; review mixed-source ODbL/CDLA publication obligations. Only after owner approval should an isolated importer be designed with dry-run validation, source refresh policy and a separately approved non-production target. No commercial offers or live provider prices should be inferred.
