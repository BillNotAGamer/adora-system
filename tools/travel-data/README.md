# ADORA DATA-01A tools

Source → Raw → Normalize → Resolve → Verify → Curate → Quality Report.

This tool reads public sources and writes only to an explicit external workspace. It has no application/database/Gemini imports or import command. Results are hidden/reference-only review candidates, not production travel facts.

Use the existing Python3.12+ project-local environment, with the backend's pinned development dependencies already installed. Optional DuckDB, osmium, Shapely and NumPy wheels are independently pinned in requirements.txt; no application dependency version was changed:

```powershell
.\services\api\.venv\Scripts\python.exe -m pip install --no-deps -r tools/travel-data/requirements.txt
.\services\api\.venv\Scripts\python.exe -c 'import duckdb; duckdb.connect().execute("INSTALL httpfs")'
```

httpx is supplied by services/api/requirements.lock. The optional DuckDB extension is local tooling, not a database extension. No global install/PATH change is needed. Installation logs/wheel hashes for the executed pilot are outside Git in the external manifests directory.

Explicit network acquisition (choose a fresh batch ID; an existing batch is never overwritten):

```powershell
.\services\api\.venv\Scripts\python.exe tools/travel-data/run.py acquire --workspace "F:\Coding\Adora System Mega Project\adora-data-workspace" --batch NEW-UNIQUE-BATCH --sources overture geofabrik
```

Before national PBF acquisition the adapter checks HEAD size/ETag, disk capacity and writes a transfer plan. DATA-01A independently verified32GB RAM/~9.25GB available and~292GB free disk before its334MB transfer. The PBF is capped at350MB, checksum-verified and streamed without a node-location index; only named pilot-window nodes are retained. Ways/relations are deliberately omitted. Overpass/Wikidata adapters remain testable source code, but their live CLI choices are disabled following502/403 access failures. No Nominatim or restricted commercial scraping is used.

Overture is pinned to2026-11-18.0/schema2.0.0. STAC selects two overlapping AWS files, not both AWS/Azure mirrors. HTTP range payloads are metered under96MiB, individual bodies capped, with source URLs/ranges/hashes retained. Geometry uses actual WKB points, not float32 bbox coordinates. DATA-01A used prefix LIMIT sampling, which is not representative of the full clusters. Future Overture acquisition now uses exact taxonomy matching and deterministic4×4 geographic/category strata with cap8 each (at most384 per area); that query has been executed on synthetic local Parquet, not a new remote extraction in DATA-01B-01. The explicit category mapper still quarantines unmapped types instead of calling retailers attractions/hotels.

Offline reproducibility of the completed pilot (no HTTP, database or AI calls):

```powershell
.\services\api\.venv\Scripts\python.exe tools/travel-data/run.py replay --workspace "F:\Coding\Adora System Mega Project\adora-data-workspace" --batch pilot-20261126-final-v1
```

Replay validates output/input hashes, transitive parent manifests and retained Parquet range hashes, computes the report without overwriting evidence, then checks exact output digests. The external workspace must remain available; Git contains only aggregate outputs. Do not reconstruct missing raw records from test fixtures.

To reproduce the two committed aggregate JSON files, run `export_summary.py --batch "F:\Coding\Adora System Mega Project\adora-data-workspace\pilot-20261126-final-v1" --diagnostic-batch "F:\Coding\Adora System Mega Project\adora-data-workspace\pilot-20261126-a"` with the same project Python. This separate explicit exporter writes only data/vietnam/quality-summary.json and batch-manifest.json; it verifies replay/current normalizer and refuses to overwrite a different existing aggregate. It does not export individual records or raw datasets.

An offline normalization checkpoint can reuse an existing verified batch without source requests:

```powershell
.\services\api\.venv\Scripts\python.exe tools/travel-data/run.py acquire --workspace "F:\Coding\Adora System Mega Project\adora-data-workspace" --batch NEW-REVIEW-BATCH --sources --reuse-batch pilot-20261126-c
```

Tests and quality checks:

```powershell
.\services\api\.venv\Scripts\python.exe -m pytest -c tools/travel-data/pyproject.toml tools/travel-data/tests -q
.\services\api\.venv\Scripts\python.exe -m ruff check tools/travel-data
.\services\api\.venv\Scripts\python.exe -m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data/run.py tools/travel-data/travel_data tools/travel-data/tests
```

Tests are synthetic and isolated from the real pilot. Unicode, coordinates, license lineage, exact/conflicting identities, conservative matches, empty/failing sources, byte budgets, workspace isolation, raw tampering and native filtering are covered. DATA-01B-01 adds complete geometry, stratified sampling, province/border handling and field-scoped R2 review tests. R3 promotion still awaits backend eligibility review. Raw OSM opening-hours strings are not parsed into planner windows. All prices/fees/availability remain unknown.

See docs/data/source-registry.json, docs/data/DATA01A_CONTRACT_MAPPING.md and the DATA-01A report. Production imports, cloud writes, public data redistribution and future scale-up require separate review.

## DATA-01B-01 coverage and verification

The original node-only extractor remains a legacy DATA-01A adapter. Use `extract_geometry.py` for bounded complete ways/relations from the already pinned PBF. Use `extract_nodes.py` for future node samples instead of the legacy prefix adapter: it scans all matching named nodes in the pilot windows under a50000-candidate ceiling and selects stable geographic/category strata (at most512/window including destination identities). Its separate460-node evaluation is not silently appended to the final assessment. Geometry extraction preserves polygon/line geometry and namespaced IDs; representative points are never called entrances. The separate `harden.py` adds validated34-unit COD-AB province assignments and reviewed identity-only R2 evidence. It has only explicit offline build/replay actions, with no production importer. Closing a borderline geometry, guessing a province from a name, inventing prices and promoting a confidence score to R2 are prohibited.

The accepted parent remains `pilot-20261126-final-v1`; the new final batch is `coverage-20261126-final-v2`. Replays are separate and leave prior batches untouched. Unknown hours, money, destination UUIDs and planning eligibility remain unknown; R3 is zero. Primary-page evidence, original/derived boundaries and large source geometries remain outside Git. Minimal reviewed fact annotations and aggregate metrics are in `data/vietnam/data01b01`; licensing policy is in `docs/data/data01b01-source-registry.json`.

See `docs/data/DATA01B_01_PIPELINE_AND_PLANNING_GAPS.md` for exact commands, geometry repair constraints, sampler bias and field-level Atelier gaps. The two permitted Wikidata diagnostics have been spent (403/403); do not rerun them automatically.

Additional entry-point static checks:

```powershell
.\services\api\.venv\Scripts\python.exe -m mypy --config-file tools/travel-data/pyproject.toml tools/travel-data/collect_boundaries.py tools/travel-data/extract_geometry.py tools/travel-data/extract_nodes.py tools/travel-data/harden.py tools/travel-data/export_hardening.py
```
