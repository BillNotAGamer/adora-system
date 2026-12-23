"""Shared bounded PBF joins into a local SQLite spool, never a national publication job."""

import json
import math
import re
import shutil
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

from travel_data.core import distance, name_key
from travel_data.coverage import geometry_from_way, poi_category, relation_geometry
from travel_data.scale import atomic, encoded, ownership, sha


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA cache_size=-2048")
    db.execute("PRAGMA temp_store=FILE")
    db.execute("PRAGMA max_page_count=6144")  # 24MiB, leaving journal/output reserve
    return db


def initialize(db: sqlite3.Connection) -> None:
    db.executescript("""
    CREATE TABLE ways(id INTEGER PRIMARY KEY, payload TEXT, refs TEXT, candidate INTEGER);
    CREATE TABLE relations(id INTEGER PRIMARY KEY, payload TEXT, members TEXT);
    CREATE TABLE needed_ways(id INTEGER PRIMARY KEY);
    CREATE TABLE nodes(id INTEGER PRIMARY KEY, lon REAL, lat REAL);
    CREATE TABLE failures(id TEXT PRIMARY KEY, reason TEXT);
    CREATE TABLE features(id TEXT PRIMARY KEY, owner TEXT, payload TEXT,
                          name TEXT, kind TEXT, qid TEXT, lon REAL, lat REAL, x INTEGER, y INTEGER);
    CREATE INDEX feature_name ON features(name,kind,x,y);
    CREATE INDEX feature_qid ON features(qid);
    CREATE TABLE review(a TEXT,b TEXT,reason TEXT,PRIMARY KEY(a,b,reason));
    """)


def way_geometry(db: sqlite3.Connection, identifier: int) -> Any:
    item = db.execute("SELECT refs FROM ways WHERE id=?", (identifier,)).fetchone()
    if item is None:
        raise ValueError("missing_member_way")
    refs = json.loads(item[0])
    locations = {}
    for ref in refs:
        location = db.execute("SELECT lon,lat FROM nodes WHERE id=?", (ref,)).fetchone()
        if location is not None and location[0] is not None:
            locations[ref] = tuple(location)
    return geometry_from_way(refs, locations)


def reconstruct(db: sqlite3.Connection, kind: str, identifier: int) -> Any:
    if kind == "way":
        return way_geometry(db, identifier)
    item = db.execute("SELECT members FROM relations WHERE id=?", (identifier,)).fetchone()
    if item is None:
        raise ValueError("missing_relation")
    members = json.loads(item[0])
    if any(m[0] != "w" for m in members):
        raise ValueError("unsupported_nested_or_nonway_member")
    ways, locations = {}, {}
    total = 0
    for _, ref, _role in members:
        found = db.execute("SELECT refs FROM ways WHERE id=?", (ref,)).fetchone()
        if found is None:
            raise ValueError("missing_member_way")
        refs = json.loads(found[0])
        total += len(refs)
        if total > 16384:
            raise ValueError("relation_reference_fanout_cap")
        ways[ref] = {"refs": refs}
        for node in refs:
            location = db.execute("SELECT lon,lat FROM nodes WHERE id=?", (node,)).fetchone()
            if location is not None and location[0] is not None:
                locations[node] = tuple(location)
    return relation_geometry([(m[1], m[2]) for m in members], ways, locations)


def indexed_review(db: sqlite3.Connection, pair_cap: int = 10000) -> int:
    count = 0
    for key, name, kind, qid, lon, lat, x, y in db.execute(
        "SELECT id,name,kind,qid,lon,lat,x,y FROM features ORDER BY id"
    ):
        candidates = db.execute(
            "SELECT id,kind,qid,lon,lat FROM features INDEXED BY feature_name "
            "WHERE name=? AND kind=? AND x BETWEEN ? AND ? AND y BETWEEN ? AND ? AND id>? "
            "UNION SELECT id,kind,qid,lon,lat FROM features INDEXED BY feature_qid "
            "WHERE qid<>'' AND qid=? AND id>? ORDER BY id",
            (name, kind, x - 1, x + 1, y - 1, y + 1, key, qid, key),
        )
        for other, other_kind, other_qid, ox, oy in candidates:
            separation = distance(
                {"longitude": lon, "latitude": lat}, {"longitude": ox, "latitude": oy}
            )
            strong = bool(qid and qid == other_qid)
            if not strong and separation > 150:
                continue
            reason = (
                (
                    "compatible_strong_id_requires_review"
                    if kind == other_kind and separation <= 100
                    else "strong_id_conflict"
                )
                if strong
                else "name_proximity_requires_review"
            )
            count += 1
            if count > pair_cap:
                raise OverflowError("review_pair_cap")
            db.execute("INSERT INTO review VALUES(?,?,?)", (key, other, reason))
    db.commit()
    return count


def shared_scan(
    pbf: Path,
    db: sqlite3.Connection,
    guard: Callable[[], None],
    *,
    event: Callable[[str], None] = lambda _: None,
    diagnostic_cap: str | None = None,
) -> dict[str, int]:
    import osmium

    class SparseIds(osmium.SimpleHandler):
        """Cardinality-bounded membership, independent of the largest OSM numeric ID."""

        def __init__(self, identifiers: list[int]) -> None:
            super().__init__()
            self.identifiers = frozenset(identifiers)

        def node(self, item: Any) -> bool:
            return item.id not in self.identifiers

        def way(self, item: Any) -> bool:
            return item.id not in self.identifiers

    counts = {
        "candidate_ways": 0,
        "candidate_relations": 0,
        "member_ways": 0,
        "located_nodes": 0,
        "decode_passes": 3,
    }

    def way_record(way: Any, candidate: bool) -> None:
        refs = [n.ref for n in way.nodes]
        if diagnostic_cap == "way-refs" and refs:
            raise OverflowError("diagnostic_way_reference_cap")
        if len(refs) > 4096:
            db.execute(
                "INSERT OR REPLACE INTO failures VALUES(?,?)",
                (f"osm:way/{way.id}", "way_reference_cap"),
            )
            return
        payload = {
            "id": way.id,
            "type": "way",
            "version": way.version,
            "timestamp": str(way.timestamp),
            "tags": dict(way.tags),
        }
        db.execute(
            "INSERT OR IGNORE INTO ways VALUES(?,?,?,?)",
            (way.id, encoded(payload).decode(), json.dumps(refs), int(candidate)),
        )
        db.executemany("INSERT OR IGNORE INTO nodes(id) VALUES(?)", ((n,) for n in refs))

    pool = osmium.io.ThreadPool(1)
    event("source-staging")
    reader = osmium.FileProcessor(
        pbf, entities=osmium.osm.WAY | osmium.osm.RELATION, thread_pool=pool
    ).with_filter(
        osmium.filter.KeyFilter("tourism", "historic", "leisure", "railway", "aeroway", "amenity")
    )
    for feature in reader:
        tags = dict(feature.tags)
        if not (tags.get("name") or tags.get("name:vi")) or poi_category(tags) == "other":
            continue
        if isinstance(feature, osmium.osm.Way):
            counts["candidate_ways"] += 1
            if counts["candidate_ways"] > (0 if diagnostic_cap == "ways" else 6000):
                raise OverflowError("named_way_cap")
            way_record(feature, True)
        elif isinstance(feature, osmium.osm.Relation):
            counts["candidate_relations"] += 1
            if counts["candidate_relations"] > (0 if diagnostic_cap == "relations" else 256):
                raise OverflowError("relation_count_cap")
            members = [(m.type, m.ref, m.role) for m in feature.members]
            if diagnostic_cap == "members" and members:
                raise OverflowError("diagnostic_relation_member_cap")
            if len(members) > 256 or tags.get("type") not in ("multipolygon", "site"):
                db.execute(
                    "INSERT OR REPLACE INTO failures VALUES(?,?)",
                    (f"osm:relation/{feature.id}", "unsupported_relation_or_member_cap"),
                )
                continue
            payload = {
                "id": feature.id,
                "type": "relation",
                "version": feature.version,
                "timestamp": str(feature.timestamp),
                "tags": tags,
            }
            db.execute(
                "INSERT OR IGNORE INTO relations VALUES(?,?,?)",
                (feature.id, encoded(payload).decode(), json.dumps(members)),
            )
            db.executemany(
                "INSERT OR IGNORE INTO needed_ways VALUES(?)",
                ((m[1],) for m in members if m[0] == "w"),
            )
        guard()
    db.commit()
    event("discovery-complete")
    needed = [r[0] for r in db.execute("SELECT id FROM needed_ways ORDER BY id")]
    reader = osmium.FileProcessor(pbf, entities=osmium.osm.WAY, thread_pool=pool).with_filter(
        SparseIds(needed)
    )
    for feature in reader:
        if not isinstance(feature, osmium.osm.Way):
            raise TypeError("Unexpected member feature")
        if db.execute("SELECT 1 FROM ways WHERE id=?", (feature.id,)).fetchone() is None:
            way_record(feature, False)
            counts["member_ways"] += 1
        guard()
    db.commit()
    event("members-complete")
    node_count = db.execute("SELECT count(*) FROM nodes").fetchone()[0]
    if node_count > (0 if diagnostic_cap == "nodes" else 200000):
        raise OverflowError("referenced_node_cap")
    refs = [r[0] for r in db.execute("SELECT id FROM nodes ORDER BY id")]
    counts["referenced_nodes"] = len(refs)
    event("sparse-node-filter-before")
    reader = osmium.FileProcessor(pbf, entities=osmium.osm.NODE, thread_pool=pool).with_filter(
        SparseIds(refs)
    )
    event("sparse-node-filter-after")
    for feature in reader:
        if isinstance(feature, osmium.osm.Node) and feature.location.valid():
            db.execute(
                "UPDATE nodes SET lon=?,lat=? WHERE id=?",
                (feature.location.lon, feature.location.lat, feature.id),
            )
            counts["located_nodes"] += 1
        if counts["located_nodes"] % 100 == 0:
            db.commit()
            guard()
    db.commit()
    event("nodes-complete")
    counts["member_ways"] = db.execute("SELECT count(*) FROM ways WHERE candidate=0").fetchone()[0]
    return counts


def materialize(
    db: sqlite3.Connection,
    windows: dict[str, list[float]],
    provinces: list[Any],
    guard: Callable[[], None],
    *,
    diagnostic_cap: str | None = None,
) -> dict[str, int]:
    from shapely.geometry import box, mapping

    from travel_data.administration import assign_province

    counts = {"reconstructed": 0, "sample_retained": 0, "geometry_failures": 0}
    for kind, sql in [
        ("way", "SELECT id,payload FROM ways WHERE candidate=1 ORDER BY id"),
        ("relation", "SELECT id,payload FROM relations ORDER BY id"),
    ]:
        for identifier, payload in db.execute(sql):
            key = f"osm:{kind}/{identifier}"
            try:
                geometry = reconstruct(db, kind, identifier)
                counts["reconstructed"] += 1
                if not any(geometry.intersects(box(*bounds)) for bounds in windows.values()):
                    continue
                owner, intersected = ownership(geometry)
                if diagnostic_cap == "fanout" and intersected:
                    raise OverflowError("diagnostic_geometry_fanout_cap")
                point = geometry.representative_point()
                raw = json.loads(payload)
                tags = raw["tags"]
                row = {
                    "source_identity": key,
                    "source": raw,
                    "geometry": mapping(geometry),
                    "representative_point": [point.x, point.y],
                    "entrance_verified": False,
                    "geometry_type": geometry.geom_type,
                    "owner": owner,
                    "references": intersected,
                    "province": assign_province(point.x, point.y, provinces),
                    "provenance": {
                        "source": "OSM/Geofabrik",
                        "license": "ODbL-1.0",
                        "snapshot": "2026-11-24T21:21:23Z",
                        "enrichment": "COD-AB v02 CC BY3.0 IGO",
                    },
                    "quality": "UNASSESSED",
                    "price_vnd": None,
                    "publication_approved": False,
                }
                body = encoded(row)
                if diagnostic_cap == "record" and body:
                    raise OverflowError("diagnostic_record_byte_cap")
                if len(body) > 65536:
                    raise ValueError("geometry_record_size_cap")
                db.execute(
                    "INSERT INTO features VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        key,
                        owner,
                        body.decode(),
                        name_key(tags.get("name:vi") or tags.get("name", "")),
                        poi_category(tags),
                        tags.get("wikidata", "")
                        if re.fullmatch(r"Q[1-9][0-9]*", tags.get("wikidata", ""))
                        else "",
                        point.x,
                        point.y,
                        math.floor(point.x / 0.002),
                        math.floor(point.y / 0.002),
                    ),
                )
                counts["sample_retained"] += 1
            except ValueError as error:
                counts["geometry_failures"] += 1
                db.execute("INSERT OR REPLACE INTO failures VALUES(?,?)", (key, str(error)))
            if counts["reconstructed"] % 100 == 0:
                db.commit()
                guard()
    db.commit()
    return counts


def publish_partitions(
    root: Path,
    db: sqlite3.Connection,
    contract: dict[str, Any],
    *,
    interrupt: bool = False,
    event: Callable[[str], None] = lambda _: None,
    guard: Callable[[], None] = lambda: None,
) -> dict[str, Any]:
    owners = [r[0] for r in db.execute("SELECT DISTINCT owner FROM features ORDER BY owner")]
    from travel_data.scale import tile_id

    requested = {
        tile_id(x, y)
        for bounds in contract.get("windows", {}).values()
        for x in range(math.floor(bounds[0]), math.ceil(bounds[2]))
        for y in range(math.floor(bounds[1]), math.ceil(bounds[3]))
    }
    owners = sorted(set(owners) | requested)
    ledger_path = root / "partitions.json"
    ledger: dict[str, Any] = (
        json.loads(ledger_path.read_bytes())
        if ledger_path.exists()
        else {key: {"status": "PENDING", "contract": contract} for key in owners}
    )
    if set(ledger) != set(owners):
        raise ValueError("partition_set_mismatch")
    for key in owners:
        state = ledger[key]
        if state["contract"] != contract:
            raise ValueError("partition_identity_mismatch")
        path = root / (key.replace(":", "_") + ".jsonl")
        if state["status"] == "COMPLETE":
            if sha(path) != state["output_sha256"]:
                raise ValueError("partition_output_corrupt")
            continue
        if path.exists():
            raise ValueError("orphan_partition_output")
        state.update(status="RUNNING", failure=None)
        atomic(ledger_path, ledger)
        pending = path.with_suffix(".pending")
        count = 0
        with pending.open("wb") as stream:
            for (payload,) in db.execute(
                "SELECT payload FROM features WHERE owner=? ORDER BY id", (key,)
            ):
                stream.write(payload.encode())
                count += 1
                guard()
            stream.flush()
            import os

            os.fsync(stream.fileno())
        state.update(
            status="CHECKPOINTED",
            candidates=count,
            last_successful_checkpoint="pending",
            output_sha256=sha(pending),
        )
        atomic(ledger_path, ledger)
        event("partition-pending")
        if interrupt:
            state.update(status="FAILED", failure="injected_partition_interrupt")
            atomic(ledger_path, ledger)
            raise RuntimeError("injected_partition_interrupt")
        try:
            pending.replace(path)
            event("partition-renamed")
        except OSError as error:
            state.update(status="FAILED", failure=type(error).__name__)
            atomic(ledger_path, ledger)
            raise
        state.update(status="COMPLETE", artifact=path.name, last_successful_checkpoint="published")
        atomic(ledger_path, ledger)
        guard()
    return ledger


def record_partition_failure(root: Path, contract: dict[str, Any], error: Exception) -> None:
    from travel_data.scale import tile_id

    path = root / "partitions.json"
    if path.exists():
        ledger = json.loads(path.read_bytes())
    else:
        keys = {
            tile_id(x, y)
            for b in contract["windows"].values()
            for x in range(math.floor(b[0]), math.ceil(b[2]))
            for y in range(math.floor(b[1]), math.ceil(b[3]))
        }
        ledger = {key: {"status": "PENDING", "contract": contract} for key in sorted(keys)}
    for state in ledger.values():
        if state["status"] != "COMPLETE":
            state.update(
                status="INCOMPLETE_CAP" if isinstance(error, OverflowError) else "FAILED",
                failure=type(error).__name__ + ":" + str(error),
                candidate_counts_complete=False,
            )
    atomic(path, ledger)


def disk_guard(
    root: Path,
    memory: Callable[[], int],
    cancel: Callable[[], bool],
    *,
    file_limit: int = 28 * 1024**2,
) -> Callable[[], None]:
    if not 0 <= file_limit <= 28 * 1024**2:
        raise ValueError("only_lower_file_limit_permitted")
    high_water = 0

    def guard() -> None:
        nonlocal high_water
        size = sum(p.stat().st_size for p in root.iterdir() if p.is_file())
        high_water = max(high_water, size)
        atomic(root / "high-water.json", {"bytes": high_water, "limit": file_limit})
        if cancel():
            raise InterruptedError("cancelled")
        if memory() > 2 * 1024**3:
            raise OverflowError("memory_cap")
        if size > file_limit or shutil.disk_usage(root).free < 128 * 1024**2:
            raise OverflowError("disk_or_reserve_cap")

    return guard
