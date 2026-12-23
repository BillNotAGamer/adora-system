"""Stream an explicitly bounded national PBF; retain only named pilot-area nodes.

Way/relation geometry is deliberately not reconstructed; no unbounded node cache.
"""

import hashlib
import json
import shutil
import time
from collections import Counter
from pathlib import Path
from typing import Any

from travel_data.acquire import Fetcher
from travel_data.core import category, inside

URL = "https://download.geofabrik.de/asia/vietnam-latest.osm.pbf"
CAP = 350_000_000


def geofabrik(
    fetcher: Fetcher, areas: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    _, headers, status = fetcher.fetch(URL, method="HEAD")
    size = int(headers.get("content-length", "0"))
    if status != 200 or not 0 < size < CAP or not headers.get("etag"):
        raise ValueError("Geofabrik size/identity metadata not acceptable")
    if shutil.disk_usage(fetcher.root).free < size * 3:
        raise ValueError("Insufficient free disk for this bounded extract")
    plan = {
        "url": URL,
        "estimated_bytes": size,
        "hard_cap_bytes": CAP,
        "etag": headers["etag"],
        "last_modified": headers.get("last-modified"),
        "extraction": "stream nodes only, no node-location index; max 30 per area/type",
        "resource_evidence": "external manifests/resource-and-access-plan.json",
        "dataset_url_is_mutable": True,
    }
    (fetcher.root / "manifests/geofabrik-transfer-plan.json").write_text(
        json.dumps(plan, indent=2), encoding="utf-8"
    )
    checksum, _, _ = fetcher.fetch(URL + ".md5", cap=1024)
    expected_md5 = checksum.decode().split()[0]
    path = fetcher.root / "raw/vietnam.osm.pbf"
    sha, md5 = hashlib.sha256(), hashlib.md5(usedforsecurity=False)
    received, start = 0, time.perf_counter()
    event: dict[str, Any] = {"url": URL, "method": "GET", "if_match": headers["etag"]}
    try:
        with fetcher.client.stream("GET", URL, headers={"If-Match": headers["etag"]}) as response:
            response.raise_for_status()
            if int(response.headers.get("content-length", "0")) != size:
                raise ValueError("Geofabrik changed since HEAD")
            with path.open("xb") as target:
                for chunk in response.iter_raw(chunk_size=65536):
                    received += len(chunk)
                    fetcher.bytes += len(chunk)
                    if received > size or received > CAP or time.perf_counter() - start > 180:
                        raise ValueError("Geofabrik transfer bound exceeded")
                    target.write(chunk)
                    sha.update(chunk)
                    md5.update(chunk)
        if received != size or md5.hexdigest() != expected_md5:
            raise ValueError("Geofabrik byte count/checksum mismatch")
        event.update(status=200, bytes=received, sha256=sha.hexdigest(), md5_verified=True)
    finally:
        event.setdefault("bytes", received)
        event["elapsed_seconds"] = round(time.perf_counter() - start, 3)
        fetcher.events.append(event)
    rows, counts, snapshot = extract_pbf(
        path, areas, fetcher.retrieved_at, headers["last-modified"]
    )
    return rows, {
        "snapshot": snapshot,
        "method": "Geofabrik PBF node-only streaming",
        "sha256": sha.hexdigest(),
        "md5": md5.hexdigest(),
        "expected_bytes": size,
        "coverage_limitation": "Ways/relations omitted; source node order is not representative",
        "counts_by_area_type": counts,
    }


def extract_pbf(
    path: Path,
    areas: dict[str, Any],
    retrieved_at: str,
    fallback_snapshot: str,
) -> tuple[list[dict[str, Any]], dict[str, int], str]:
    """Offline reprocessing; native filters preserve node order and sampling caps."""
    import osmium

    reader = osmium.io.Reader(str(path), osmium.osm.NODE)
    snapshot = reader.header().get("osmosis_replication_timestamp") or fallback_snapshot
    rows: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()

    class Nodes(osmium.SimpleHandler):
        def node(self, node: Any) -> None:
            if not node.location.valid():
                return
            lon, lat = node.location.lon, node.location.lat
            relevant = [(area, c) for area, c in areas.items() if inside(lon, lat, c["bbox"])]
            if not relevant:
                return
            tags = dict(node.tags)
            if not (tags.get("name") or tags.get("name:vi") or tags.get("name:en")):
                return
            tax = (
                tags.get("tourism")
                or tags.get("railway")
                or tags.get("aeroway")
                or tags.get("amenity")
                or tags.get("place")
                or "unknown"
            )
            kind = "destination" if tags.get("place") in ("city", "town") else category(tax)
            if kind == "other":
                return
            for area, config in relevant:
                key = area + "|" + kind
                if counts[key] >= 30:
                    continue
                counts[key] += 1
                rows.append(
                    {
                        "source": "osm",
                        "area": area,
                        **config,
                        "release": snapshot,
                        "retrieved_at": retrieved_at,
                        "record": {
                            "type": "node",
                            "id": node.id,
                            "version": node.version,
                            "timestamp": str(node.timestamp),
                            "lon": lon,
                            "lat": lat,
                            "tags": {
                                k: v
                                for k, v in tags.items()
                                if k
                                in (
                                    "name",
                                    "name:vi",
                                    "name:en",
                                    "alt_name",
                                    "old_name",
                                    "wikidata",
                                    "tourism",
                                    "railway",
                                    "aeroway",
                                    "amenity",
                                    "place",
                                    "opening_hours",
                                )
                            },
                        },
                    }
                )

    try:
        # Native key filtering skips irrelevant nodes before invoking Python.
        osmium.apply(
            reader,
            osmium.filter.KeyFilter("tourism", "railway", "aeroway", "amenity", "place"),
            Nodes(),
        )
    finally:
        reader.close()
    return rows, dict(counts), snapshot
