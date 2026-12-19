"""Read-only, checksum-pinned pilot adapter. No import, ORM, network or quality promotion."""

import hashlib
import json
import math
import re
import threading
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text

from app.modules.demo_planning.schemas import (
    Batch,
    Eligibility,
    Evidence,
    FieldLineage,
    Interest,
    ReferencePlace,
    Verification,
)

BATCH: Batch = "coverage-20261126-final-v2"
VERIFIED_BATCH: Batch = "adora-verified-attractions-v1"
MANIFEST_HASH = "fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159"
AREAS = {"hanoi": {"hanoi"}, "dalat": {"dalat"}, "danang-hoian": {"danang", "hoian"}}


def distance(a: ReferencePlace, b: ReferencePlace) -> float:
    lat1, lat2 = math.radians(a.latitude), math.radians(b.latitude)
    dlat, dlon = lat2 - lat1, math.radians(b.longitude - a.longitude)
    value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(min(1, math.sqrt(value)))


def citation(identifier: str) -> str:
    match = re.fullmatch(r"osm:(node|way|relation)/([0-9]+)", identifier)
    if match:
        return f"https://www.openstreetmap.org/{match[1]}/{match[2]}"
    if re.fullmatch(r"overture:[a-f0-9-]{36}", identifier):
        return "https://docs.overturemaps.org/guides/places/"
    if re.fullmatch(r"wikidata:Q[0-9]+", identifier):
        return f"https://www.wikidata.org/wiki/{identifier.split(':', 1)[1]}"
    if re.fullmatch(r"commons:[0-9]+", identifier):
        return f"https://commons.wikimedia.org/?curid={identifier.split(':', 1)[1]}"
    raise ValueError("unsupported_source_identity")


def topics(taxonomy: str) -> list[Interest]:
    if taxonomy in {"museum", "history_museum", "historic_site", "monument"}:
        return ["culture", "discovery"]
    if taxonomy in {"park", "viewpoint", "beach"}:
        return ["nature", "discovery"]
    return ["discovery"]  # No unsupported semantic inference from source prose/names.


@dataclass
class Knowledge:
    places: dict[str, ReferencePlace]
    decisions: list[Eligibility]
    manifest_sha256: str = MANIFEST_HASH
    catalog_profile: str = "academic_preview"

    @property
    def batch(self) -> Batch:
        return VERIFIED_BATCH if self.catalog_profile == "verified_attractions" else BATCH

    def rejection_counts(self) -> dict[str, int]:
        return dict(Counter(reason for d in self.decisions for reason in d.reasons))


VERIFIED_FILE = (
    Path(__file__).resolve().parents[5] / "data/verified-attractions/attractions-v1.json"
)


def canonical_sha256(value: Any) -> str:
    """Digest parsed content, so line endings and formatting never change the identity."""
    body = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


@lru_cache(maxsize=1)
def verified_document() -> dict[str, Any]:
    """Read the committed attraction catalogue and refuse it if its content was altered."""
    document: dict[str, Any] = json.loads(VERIFIED_FILE.read_text(encoding="utf-8"))
    expected = document["content_sha256"]
    content = {k: v for k, v in document.items() if k != "content_sha256"}
    if document["batch"] != VERIFIED_BATCH or canonical_sha256(content) != expected:
        raise ValueError("verified_catalog_integrity")
    return document


@lru_cache(maxsize=1)
def load_verified() -> Knowledge:
    """Reviewed attractions used identically in production, local runs and CI."""
    document = verified_document()
    places: dict[str, ReferencePlace] = {}
    decisions: list[Eligibility] = []
    for row in document["attractions"]:
        place = ReferencePlace.model_validate(row["place"])
        if (
            place.id in places
            or place.area not in AREAS[place.cluster]
            or not set(place.licenses) <= _PUBLIC_UNRESTRICTED_LICENSES
            or place.source_url != citation(place.id)
        ):
            raise ValueError("verified_catalog_record")
        places[place.id] = place
        decisions.append(
            Eligibility(
                id=place.id,
                cluster=place.cluster,
                reference_eligible=True,
                suggestion_eligible=True,
                reasons=[],
            )
        )
    for row in document["excluded"]:
        decisions.append(
            Eligibility(
                id=row["id"],
                cluster=row["cluster"],
                reference_eligible=False,
                suggestion_eligible=False,
                reasons=[row["reason_code"]],
            )
        )
    return Knowledge(places, decisions, document["content_sha256"], "verified_attractions")


def load(workspace: Path) -> Knowledge:
    workspace = workspace.resolve(strict=True)
    repo = Path(__file__).resolve().parents[5]
    if workspace.is_relative_to(repo):
        raise ValueError("external_workspace_required")
    batch = workspace / BATCH
    raw = (batch / "manifests/batch.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_HASH:
        raise ValueError("pilot_manifest_mismatch")
    manifest = json.loads(raw)
    documents: dict[str, Any] = {}
    for name in ["curated/entities.json", "curated/review-queue.json", "normalized/records.json"]:
        path = (batch / name).resolve(strict=True)
        if not path.is_relative_to(batch.resolve()) or path.stat().st_size > 8 * 1024**2:
            raise ValueError("invalid_pilot_artifact")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != manifest["outputs"][name]["sha256"]:
            raise ValueError("pilot_output_mismatch")
        documents[name] = json.loads(data)
    entities = documents["curated/entities.json"]
    normalized = documents["normalized/records.json"]
    if len(entities) != 1139 or len(normalized) != 1141:
        raise ValueError("unexpected_pilot_size")
    # Validate the accepted parent link without mutating/replaying a batch during HTTP requests.
    parent = (workspace / manifest["parent"]["id"] / "manifests/batch.json").read_bytes()
    if hashlib.sha256(parent).hexdigest() != manifest["parent"]["manifest_sha256"]:
        raise ValueError("parent_manifest_mismatch")
    ambiguous = {i for pair in documents["curated/review-queue.json"] for i in pair["ids"]}
    identities = {row["external_id"] for row in normalized}
    return adapt(entities, ambiguous, identities)


def adapt(
    entities: list[dict[str, Any]], ambiguous: set[str], normalized_ids: set[str]
) -> Knowledge:
    places: dict[str, ReferencePlace] = {}
    decisions = []
    identity_sets: dict[str, set[str]] = {}
    for row in entities:
        identifier, cluster = row["external_id"], row["cluster"]
        members = row.get("members") or [row]
        member_ids = {m["external_id"] for m in members}
        reasons = []
        if identifier in places or not member_ids <= normalized_ids:
            raise ValueError("curated_identity_integrity")
        if member_ids & ambiguous:
            reasons.append("unresolved_identity_review")
        if row["quality_level"] not in {"R1", "R2"} or row.get("quarantine_reasons"):
            reasons.append("quarantined_or_unassessed")
        if any(m.get("quality_level") == "R0" for m in members):
            reasons.append("quarantined_member")
        if (
            not row.get("coordinate_valid")
            or row.get("srid") != 4326
            or not row.get("current_province_code")
        ):
            reasons.append("unresolved_geography")
        lon, lat = row.get("longitude"), row.get("latitude")
        if (
            not isinstance(lon, (int, float))
            or not isinstance(lat, (int, float))
            or not math.isfinite(lon)
            or not math.isfinite(lat)
            or not (-180 <= lon <= 180 and -90 <= lat <= 90)
        ):
            reasons.append("invalid_coordinate")
        if cluster not in AREAS or row.get("area") not in AREAS.get(cluster, set()):
            reasons.append("unsupported_geographic_unit")
        if not row.get("name", "").strip() or len(row["name"]) > 300:
            reasons.append("invalid_identity_label")
        if not row.get("license_eligible_internal") or not row.get("licenses"):
            reasons.append("internal_license_not_evidenced")
        if any(not m.get("source_release") for m in members):
            reasons.append("snapshot_missing")
        reference_eligible = not reasons
        if row["record_type"] != "attraction":
            reasons.append("not_activity_reference_no_operational_claim")
        decision = Eligibility(
            id=identifier,
            cluster=cluster,
            reference_eligible=reference_eligible,
            suggestion_eligible=not reasons,
            reasons=reasons,
        )
        decisions.append(decision)
        if not decision.suggestion_eligible:
            continue
        evidence = [
            Evidence(
                source_id=m["external_id"],
                snapshot=m["source_release"],
                dataset=m["source"],
                provider_fields=sorted(
                    {
                        "/".join(
                            str(item.get(k) or "unspecified")
                            for k in ("provider", "dataset", "property")
                        )
                        for item in m.get("lineage", [])
                    }
                ),
                lineage=[
                    FieldLineage.model_validate(
                        {
                            key: str(item[key]) if item.get(key) is not None else None
                            for key in FieldLineage.model_fields
                        }
                    )
                    for item in m.get("lineage", [])
                ],
            )
            for m in members
        ]
        verification = [
            Verification(
                url=entry["url"],
                verified_fields=entry["verified_fields"],
                reviewed_at=entry["reviewed_at"],
                retrieved_at=entry["retrieved_at"],
                independence=entry["independence"],
                uncertainty=entry["uncertainty"],
                artifact_sha256=entry["sha256"],
            )
            for entry in row.get("evidence_scope", [])
            if isinstance(entry, dict) and entry.get("decision") == "verified_identity"
        ]
        scopes = sorted({field for item in verification for field in item.verified_fields})
        places[identifier] = ReferencePlace(
            id=identifier,
            name=unicodedata.normalize("NFC", row["name"]),
            cluster=cluster,
            area=row["area"],
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            taxonomy=row["taxonomy"],
            topics=topics(row["taxonomy"]),
            quality=row["quality_level"],
            evidence_fields=scopes,
            verification=verification,
            geometry_method=row["geometry_method"],
            evidence=evidence,
            licenses=sorted(set(row["licenses"])),
            source_url=citation(identifier),
        )
        identity_sets[identifier] = member_ids
    # Conservative suggestion exclusion, not a change to curated entities or automatic merging.
    excluded: set[str] = set()
    keys = sorted(places)
    for index, key in enumerate(keys):
        a = places[key]
        for other in keys[index + 1 :]:
            b = places[other]
            same_name = a.name.casefold() == b.name.casefold()
            if identity_sets[key] & identity_sets[other] or (
                a.cluster == b.cluster and same_name and distance(a, b) < 0.2
            ):
                excluded.update([key, other])
    for decision in decisions:
        if decision.id in excluded:
            decision.suggestion_eligible = False
            decision.reasons.append("possible_duplicate_reference")
            places.pop(decision.id, None)
    return Knowledge(places, decisions)


_DB_KNOWLEDGE_LOCK = threading.Lock()
_DB_KNOWLEDGE_CACHE: dict[tuple[str, str], tuple[float, Knowledge]] = {}
_DB_KNOWLEDGE_TTL_SECONDS = 300.0

_PUBLIC_UNRESTRICTED_LICENSES = frozenset({"CDLA-Permissive-2.0", "CC-BY-4.0", "CC0-1.0"})


def clear_database_knowledge_cache() -> None:
    """Clear the process-local DB knowledge cache (used by tests or after re-bootstrap)."""
    with _DB_KNOWLEDGE_LOCK:
        _DB_KNOWLEDGE_CACHE.clear()


def load_from_database(
    database_url: str,
    *,
    catalog_profile: str = "public_unrestricted",
    use_cache: bool = True,
) -> Knowledge:
    """Load checksum-pinned pilot Knowledge directly from PostgreSQL `adora.places`.

    Eliminates dependency on local Windows filesystem workspaces (`adora-data-workspace`)
    in managed cloud containers while strictly enforcing deployment catalog profiles:
    - `academic_preview`: loads all authorized pilot activity references (OSM ODbL-1.0 +
      Overture CDLA-Permissive-2.0) for authenticated academic preview deployments.
    - `public_unrestricted`: excludes ODbL-1.0 records whose unrestricted public derivative-
      database redistribution requires separate legal clearance.
    """
    cache_key = (database_url, catalog_profile)
    now = time.monotonic()
    if use_cache:
        with _DB_KNOWLEDGE_LOCK:
            cached = _DB_KNOWLEDGE_CACHE.get(cache_key)
            if cached is not None and now < cached[0]:
                return cached[1]

    sync_url = database_url.strip()
    if sync_url.startswith("postgres://"):
        sync_url = "postgresql+psycopg://" + sync_url[len("postgres://") :]
    elif sync_url.startswith("postgresql://"):
        sync_url = "postgresql+psycopg://" + sync_url[len("postgresql://") :]

    engine = create_engine(sync_url, hide_parameters=True, connect_args={"connect_timeout": 10})
    places: dict[str, ReferencePlace] = {}
    decisions: list[Eligibility] = []
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT attributes FROM adora.places "
                    "WHERE attributes ? 'reference_place' "
                    "AND attributes->>'record_kind' = 'pilot_activity' "
                    "ORDER BY slug"
                )
            ).all()
    finally:
        engine.dispose()

    for (attrs,) in rows:
        if not isinstance(attrs, dict):
            continue
        if attrs.get("manifest_sha256") != MANIFEST_HASH:
            continue
        raw_place = attrs.get("reference_place")
        if not isinstance(raw_place, dict):
            continue
        place = ReferencePlace.model_validate(raw_place)
        if catalog_profile == "public_unrestricted":
            if not set(place.licenses).issubset(_PUBLIC_UNRESTRICTED_LICENSES):
                continue
        elif catalog_profile != "academic_preview":
            raise ValueError("unsupported_cloud_catalog_profile")

        places[place.id] = place
        decisions.append(
            Eligibility(
                id=place.id,
                cluster=place.cluster,
                reference_eligible=True,
                suggestion_eligible=True,
                reasons=[],
            )
        )

    if not places:
        raise ValueError("cloud_catalog_empty_or_unbootstrapped")

    knowledge = Knowledge(
        places=places,
        decisions=decisions,
        manifest_sha256=MANIFEST_HASH,
        catalog_profile=catalog_profile,
    )
    if use_cache:
        with _DB_KNOWLEDGE_LOCK:
            _DB_KNOWLEDGE_CACHE[cache_key] = (now + _DB_KNOWLEDGE_TTL_SECONDS, knowledge)
    return knowledge
