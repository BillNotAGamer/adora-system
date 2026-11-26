"""Bounded public HTTP acquisition and metered, range-only Parquet gateway."""

import hashlib
import json
import struct
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

UA = "ADORA-DATA01A/0.1 (bounded academic pilot; github.com/BillNotAGamer/adora-system)"
S3 = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/"


class Fetcher:
    def __init__(self, root: Path, budget: int = 128 * 1024 * 1024) -> None:
        self.root, self.budget, self.bytes = root, budget, 0
        self.retrieved_at = datetime.now(UTC).isoformat()
        self.events: list[dict[str, Any]] = []
        self.lock = threading.Lock()
        self.client = httpx.Client(
            timeout=45,
            follow_redirects=True,
            headers={"User-Agent": UA, "Accept-Encoding": "identity"},
        )

    def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        data: Any = None,
        headers: dict[str, str] | None = None,
        cap: int = 4 * 1024 * 1024,
    ) -> tuple[bytes, dict[str, str], int]:
        parsed = urlparse(url)
        allowed = {
            "stac.overturemaps.org",
            "overturemaps-us-west-2.s3.us-west-2.amazonaws.com",
            "download.geofabrik.de",
            "overpass-api.de",
            "www.wikidata.org",
        }
        if parsed.scheme != "https" or parsed.hostname not in allowed or parsed.username:
            raise ValueError("Only allowlisted public data endpoints are supported")
        started = time.perf_counter()
        event: dict[str, Any] = {
            "url": url,
            "method": method,
            "range": (headers or {}).get("Range"),
        }
        payload = bytearray()
        try:
            with self.client.stream(method, url, data=data, headers=headers) as response:
                event["status"] = response.status_code
                response.raise_for_status()
                if method != "HEAD":
                    length = int(response.headers.get("content-length", "0"))
                    if length > cap:
                        raise ValueError("Announced response exceeds per-request cap")
                    for chunk in response.iter_raw():
                        with self.lock:
                            self.bytes += len(chunk)
                            if self.bytes > self.budget or len(payload) + len(chunk) > cap:
                                raise ValueError("Acquisition byte budget exceeded")
                        payload.extend(chunk)
                event.update(
                    bytes=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest(),
                    response_headers={
                        key: response.headers[key]
                        for key in (
                            "etag",
                            "last-modified",
                            "content-length",
                            "content-range",
                            "date",
                        )
                        if key in response.headers
                    },
                )
                return bytes(payload), dict(response.headers), response.status_code
        except Exception as error:
            event.update(error_class=type(error).__name__, bytes=len(payload))
            raise
        finally:
            event["elapsed_seconds"] = round(time.perf_counter() - started, 4)
            self.events.append(event)

    def json(self, url: str, **kwargs: Any) -> Any:
        payload, _, _ = self.fetch(url, **kwargs)
        key = hashlib.sha256((url + str(kwargs.get("data", ""))).encode()).hexdigest()
        (self.root / "raw" / (key + ".json")).write_bytes(payload)
        return json.loads(payload)


@contextmanager
def parquet_gateway(fetcher: Fetcher, urls: list[str]) -> Iterator[list[str]]:
    """No arbitrary proxying: paths map to pinned STAC assets; 128MiB global cap."""
    for url in urls:
        if not url.startswith(S3 + "release/2026-11-18.0/theme=places/type=place/"):
            raise ValueError("Unexpected Parquet asset")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def do_HEAD(self) -> None:
            self.transfer("HEAD")

        def do_GET(self) -> None:
            self.transfer("GET")

        def transfer(self, method: str) -> None:
            try:
                index = int(self.path.removesuffix(".parquet").lstrip("/"))
                url = urls[index]
                value = self.headers.get("Range")
                if method == "GET" and not value:
                    raise ValueError("Range required; full file downloads are forbidden")
                payload, headers, status = fetcher.fetch(
                    url,
                    method=method,
                    headers={"Range": value} if value else {},
                    cap=16 * 1024 * 1024,
                )
                if method == "GET" and status != 206:
                    raise ValueError("Server must honor byte ranges")
                key = hashlib.sha256((url + str(value)).encode()).hexdigest()
                if method == "GET":
                    (fetcher.root / "cache" / (key + ".range")).write_bytes(payload)
                self.send_response(status)
                self.send_header("Content-Length", headers.get("content-length", str(len(payload))))
                if "content-range" in headers:
                    self.send_header("Content-Range", headers["content-range"])
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                if method == "GET":
                    self.wfile.write(payload)
            except Exception:
                self.send_error(502, "Bounded source acquisition failed")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield [f"http://127.0.0.1:{server.server_port}/{i}.parquet" for i in range(len(urls))]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def overture(
    fetcher: Fetcher, areas: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    import duckdb

    root_url = "https://stac.overturemaps.org/2026-11-18.0/"
    catalog = fetcher.json(root_url + "catalog.json")
    collection = fetcher.json(root_url + "places/place/collection.json")
    selected = []
    for link in collection["links"]:
        if link["rel"] != "item":
            continue
        item = fetcher.json(link["href"])
        bbox = item["bbox"]
        if any(
            not (
                bbox[2] < a["bbox"][0]
                or bbox[0] > a["bbox"][2]
                or bbox[3] < a["bbox"][1]
                or bbox[1] > a["bbox"][3]
            )
            for a in areas.values()
        ):
            selected.append(item)
    # Metadata is recorded before retrieving any file ranges.
    (fetcher.root / "manifests" / "overture-transfer-plan.json").write_text(
        json.dumps(
            {
                "release": catalog["release:version"],
                "schema": catalog["schema:version"],
                "selected_items": selected,
                "hard_payload_cap_bytes": fetcher.budget,
                "method": "STAC bbox file selection + Parquet row-group/column range reads",
                "estimated_payload_bytes": "unknown; recorded hard cap is the upper bound",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    urls = []
    for item in selected:
        # AWS and Azure are alternative mirrors of one partition, not two files.
        url = item["assets"]["aws"]["href"]
        if url.startswith("s3://overturemaps-us-west-2/"):
            url = S3 + url.split("/", 3)[3]
        urls.append(url)
    rows = []
    with parquet_gateway(fetcher, urls) as local:
        connection = duckdb.connect(config={"threads": 1, "memory_limit": "512MB"})
        try:
            connection.execute("LOAD httpfs")
            connection.execute("SET http_retries=0")
            connection.execute("SET enable_geoparquet_conversion=false")
            for area, config in areas.items():
                x1, y1, x2, y2 = config["bbox"]
                query = """SELECT id, version, filename, to_json(names) AS names,
                    to_json(taxonomy) AS taxonomy, basic_category, confidence, operating_status,
                    to_json(sources) AS sources, to_json(addresses) AS addresses,
                    bbox.xmin AS longitude, bbox.ymin AS latitude, hex(geometry) AS geometry_hex
                    FROM read_parquet(?, union_by_name=true, filename=true)
                    WHERE bbox.xmin BETWEEN ? AND ? AND bbox.ymin BETWEEN ? AND ?
                    AND regexp_matches(taxonomy.primary,
                      'hotel|hostel|guest_house|resort|lodging|motel|attraction|museum|landmark|monument|historic|temple|pagoda|park|garden|beach|tourist|viewpoint|airport|station|bus_terminal|ferry|transport')
                    LIMIT 120"""
                result = connection.execute(query, [local, x1, x2, y1, y2])
                names = [column[0] for column in result.description]
                for values in result.fetchall():
                    row = dict(zip(names, values, strict=True))
                    filename = row.pop("filename")
                    geometry = bytes.fromhex(row["geometry_hex"])
                    endian = "<" if geometry[0] == 1 else ">"
                    if len(geometry) != 21 or struct.unpack(endian + "I", geometry[1:5])[0] != 1:
                        raise ValueError("Expected WKB 2D point")
                    row["longitude"], row["latitude"] = struct.unpack(endian + "dd", geometry[5:21])
                    for key in ("names", "taxonomy", "sources", "addresses"):
                        row[key] = json.loads(row[key]) if row[key] else None
                    rows.append(
                        {
                            "source": "overture",
                            "area": area,
                            **config,
                            "release": catalog["release:version"],
                            "record": row,
                            "asset_url": urls[local.index(filename)],
                            "asset_urls": urls,
                            "retrieved_at": fetcher.retrieved_at,
                        }
                    )
        finally:
            connection.close()
    return rows, {
        "release": catalog["release:version"],
        "schema": catalog["schema:version"],
        "selected_files": len(selected),
        "duckdb": duckdb.__version__,
    }


def osm(fetcher: Fetcher, areas: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    snapshots: dict[str, Any] = {}
    for area, config in areas.items():
        x1, y1, x2, y2 = config["bbox"]
        bbox = f"({y1},{x1},{y2},{x2})"
        groups = [
            'nwr["place"~"^(city|town)$"]',
            'nwr["tourism"~"^(attraction|museum|viewpoint|theme_park|zoo)$"]',
            'nwr["tourism"~"^(hotel|hostel|guest_house|motel|resort)$"]',
            'nwr["amenity"="bus_station"]',
            'nwr["railway"="station"]',
            'nwr["aeroway"="aerodrome"]',
        ]
        # Separate bounded outputs prevent accommodations from crowding out transport/identity.
        body = "[out:json][timeout:25][maxsize:8388608];" + "".join(
            f"{group}{bbox};out center tags 30;" for group in groups
        )
        try:
            answer = fetcher.json(
                "https://overpass-api.de/api/interpreter",
                method="POST",
                data={"data": body},
            )
        except httpx.HTTPError as error:
            # Retain earlier complete area responses; do not retry an unavailable endpoint.
            return rows, {
                "snapshots": snapshots,
                "partial": True,
                "failed_area": area,
                "error_class": type(error).__name__,
            }
        if answer.get("remark"):
            raise ValueError("Overpass partial/error response; reject silent incompleteness")
        snapshot = answer.get("osm3s", {}).get("timestamp_osm_base")
        snapshots[area] = snapshot
        for row in answer["elements"]:
            rows.append(
                {
                    "source": "osm",
                    "area": area,
                    **config,
                    "release": snapshot,
                    "record": row,
                    "retrieved_at": fetcher.retrieved_at,
                }
            )
        time.sleep(1)
    return rows, {
        "snapshots": snapshots,
        "method": "bounded Overpass; no Geofabrik PBF downloaded",
    }


def wikidata(
    fetcher: Fetcher, areas: dict[str, Any], osm_rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from urllib.parse import urlencode

    from travel_data.core import normalize

    selections: dict[str, list[tuple[str, str]]] = {}
    searches = {
        "hanoi": "Hà Nội",
        "dalat": "Đà Lạt",
        "danang": "Đà Nẵng",
        "hoian": "Hội An",
    }
    for area, name in searches.items():
        params = {
            "action": "wbsearchentities",
            "search": name,
            "language": "vi",
            "format": "json",
            "limit": 3,
            "maxlag": 5,
        }
        response = fetcher.json("https://www.wikidata.org/w/api.php?" + urlencode(params))
        if response.get("error"):
            raise ValueError("Wikidata API error")
        for item in response.get("search", []):
            selections.setdefault(item["id"], []).append((area, "destination"))
        time.sleep(1)
    referenced: list[str] = []
    for row in osm_rows:
        value = normalize(row)
        for strong in value["strong_ids"]:
            qid = strong.split(":")[1]
            if qid not in referenced and len(referenced) < 12:
                referenced.append(qid)
                selections.setdefault(qid, []).append((row["area"], value["record_type"]))
    if not selections:
        return [], {"entities": 0}
    params = {
        "action": "wbgetentities",
        "ids": "|".join(sorted(selections)),
        "props": "labels|aliases|claims|info",
        "languages": "vi|en",
        "format": "json",
        "maxlag": 5,
    }
    answer = fetcher.json(
        "https://www.wikidata.org/w/api.php?" + urlencode(params), cap=8 * 1024 * 1024
    )
    if answer.get("error"):
        raise ValueError("Wikidata API error")
    rows = []
    for qid, entity in answer.get("entities", {}).items():
        if "missing" in entity:
            continue
        for area, kind in sorted(set(selections[qid])):
            envelope = {
                "source": "wikidata",
                "area": area,
                **areas[area],
                "record_type": kind,
                "release": entity.get("lastrevid"),
                "record": entity,
                "retrieved_at": fetcher.retrieved_at,
            }
            value = normalize(envelope)
            if not value["quarantine_reasons"]:
                rows.append(envelope)
    return rows, {
        "requested_entities": len(selections),
        "accepted": len(rows),
        "revision_policy": "Per-entity lastrevid; identity links are not independent evidence",
    }
