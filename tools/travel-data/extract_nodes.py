"""Future deterministic local node sampling; legacy prefix extraction is not used."""

import argparse
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from run import save
from travel_data.core import AREAS, external_workspace, inside
from travel_data.coverage import PBF_HASH, poi_category, stratified_sample


def extract_nodes(path: Path, retrieved_at: str) -> list[dict[str, Any]]:
    import osmium

    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != PBF_HASH:
            raise ValueError("Pinned PBF checksum mismatch")
    rows: list[dict[str, Any]] = []
    reader = osmium.io.Reader(str(path), osmium.osm.NODE)
    snapshot = reader.header().get("osmosis_replication_timestamp")

    class Nodes(osmium.SimpleHandler):
        def node(self, node: Any) -> None:
            tags = dict(node.tags)
            kind = "destination" if tags.get("place") in ("city", "town") else poi_category(tags)
            if kind == "other" or not (tags.get("name") or tags.get("name:vi")):
                return
            if not node.location.valid():
                return
            for area, config in AREAS.items():
                if not inside(
                    node.location.lon, node.location.lat, cast(list[float], config["bbox"])
                ):
                    continue
                if len(rows) >= 50000:
                    raise ValueError("In-window node cap exceeded; no prefix truncation")
                rows.append(
                    {
                        "source": "osm",
                        "area": area,
                        **config,
                        "release": snapshot,
                        "retrieved_at": retrieved_at,
                        "record_type": kind,
                        "record": {
                            "type": "node",
                            "id": node.id,
                            "version": node.version,
                            "timestamp": str(node.timestamp),
                            "tags": tags,
                            "lon": node.location.lon,
                            "lat": node.location.lat,
                        },
                    }
                )

    try:
        osmium.apply(
            reader,
            osmium.filter.KeyFilter(
                "tourism",
                "leisure",
                "historic",
                "railway",
                "aeroway",
                "amenity",
                "place",
                "building",
            ),
            Nodes(),
        )
    finally:
        reader.close()
    return stratified_sample(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    workspace = external_workspace(args.workspace)
    output = (workspace / args.output).resolve()
    if output == workspace or not output.is_relative_to(workspace):
        raise ValueError("Fresh external child directory required")
    output.mkdir(exist_ok=False)
    rows = extract_nodes(
        workspace / "pilot-20261126-c/raw/vietnam.osm.pbf", datetime.now(UTC).isoformat()
    )
    save(output / "node-envelopes.json", rows)
    save(
        output / "sampling.json",
        {
            "selection": "4x4 cells/type, cap8, stable SHA256 rank",
            "selected": len(rows),
            "additional_network_bytes": 0,
        },
    )


if __name__ == "__main__":
    main()
