# ADORA DATA-01A tools

Source → Raw → Normalize → Resolve → Verify → Curate → Quality Report.

This tool reads public sources and writes only to an explicit external workspace. It has no application/database/Gemini imports or import command. Results are hidden/reference-only review candidates, not production travel facts.

Use the existing Python3.12+ project-local environment, with the backend's pinned development dependencies already installed. Two optional data-reader wheels are independently pinned in requirements.txt; no application dependency version was changed:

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

Overture is pinned to2026-11-18.0/schema2.0.0. STAC selects two overlapping AWS files, not both AWS/Azure mirrors. HTTP range payloads are metered under96MiB, individual bodies capped, with source URLs/ranges/hashes retained. Geometry uses actual WKB points, not float32 bbox coordinates. Prefix LIMIT sampling is not representative of the full clusters. The explicit category mapper quarantines broad acquisition-filter false positives instead of calling retailers attractions/hotels.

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

Tests are synthetic and isolated from the real pilot. Unicode, coordinates, license lineage, exact/conflicting identities, conservative matches, R0/R1 promotion limits, empty/failing sources, byte budgets, workspace isolation, raw tampering and native filtering are covered. R2/R3 promotion intentionally awaits independent verification and backend eligibility review. Raw OSM opening-hours strings are not parsed into planner windows. All prices/fees/availability remain unknown.

See docs/data/source-registry.json, docs/data/DATA01A_CONTRACT_MAPPING.md and the DATA-01A report. Production imports, cloud writes, public data redistribution and future scale-up require separate review.
