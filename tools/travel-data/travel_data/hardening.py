"""Offline DATA-01B policy; no application imports or production publication path."""

import copy
import hashlib
import html
import re
from collections import Counter
from pathlib import Path
from typing import Any

from travel_data.administration import assign_province
from travel_data.core import clean_name, normalize, quality_summary, resolve
from travel_data.coverage import poi_category

# Review every historical unmapped category, without reclassifying the old batch.
TAXONOMY_REVIEW = {
    "travel_and_transportation": "broad_service_not_evidence_of_transport_hub",
    "nursery_and_gardening_store": "acquisition_false_positive_retail",
    "gas_station": "acquisition_false_positive_fuel_not_transport_hub",
    "hardware_home_and_garden_store": "acquisition_false_positive_retail",
    "police_station": "acquisition_false_positive_public_service",
    "beer_garden": "legitimate_food_experience_unmapped_not_botanical_garden",
    "gardener": "acquisition_false_positive_trade_service",
    "rv_park": "legitimate_accommodation_subtype_requires_catalog_policy_review",
    "hotel_supply_service": "acquisition_false_positive_supplier_not_accommodation",
    "airport_lounge": "legitimate_transport_related_facility_not_transport_hub",
    "parking": "legitimate_transport_related_facility_not_transport_hub",
    "fire_station": "acquisition_false_positive_public_service",
}


def text_content(payload: bytes) -> str:
    value = payload.decode("utf-8", errors="replace")
    value = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", value, flags=re.S | re.I)
    return clean_name(html.unescape(re.sub(r"<[^>]+>", " ", value)))


def reviewed_evidence(review: dict[str, Any], root: Path) -> bool:
    """Human/agent field review plus retained successful primary response; never confidence-only."""
    path = (root / review["file"]).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Evidence path escapes workspace")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != review["sha256"]:
        raise ValueError("Evidence checksum mismatch")
    if (
        review.get("decision") != "verified_identity"
        or review.get("independence") != "first_party_independent_of_osm"
        or review.get("http_status") != 200
        or not review.get("reviewer")
        or not review.get("reviewed_at")
        or not {"identity", "category", "locality"}.issubset(review.get("verified_fields", []))
        or review.get("coordinate_conflict", False)
    ):
        return False
    text = text_content(payload).casefold()
    if not all(clean_name(needle).casefold() in text for needle in review["required_text"]):
        raise ValueError("Reviewed page evidence no longer contains required facts")
    return True


def assess_hardened(
    envelopes: list[dict[str, Any]],
    polygons: list[tuple[dict[str, Any], Any]],
    reviews: list[dict[str, Any]],
    evidence_root: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    if len({r["external_id"] for r in reviews}) != len(reviews):
        raise ValueError("One explicit review decision per source entity required")
    decisions = {r["external_id"]: r for r in reviews}
    records = []
    for envelope in envelopes:
        row = normalize(envelope)
        row["geometry_type"] = envelope.get("original_geometry_type", "Point")
        row["evidence_scope"] = []
        row["verification_status"] = "not_independently_reviewed"
        if envelope.get("representative_point_method"):
            row["geometry_method"] = envelope["representative_point_method"]
            mapped = poi_category(envelope["record"]["tags"])
            if mapped != "other" and row["record_type"] == "other":
                row["record_type"] = mapped
                row["taxonomy"] = "osm_explicit_tag_policy_v1"
                row["quarantine_reasons"] = [
                    r for r in row["quarantine_reasons"] if r != "taxonomy_requires_manual_mapping"
                ]
                row["quality_level"] = "R0" if row["quarantine_reasons"] else "R1"
        if row["coordinate_valid"]:
            row.update(assign_province(row["longitude"], row["latitude"], polygons))
        decision = decisions.get(row["external_id"])
        if decision:
            row["verification_status"] = "R2_candidate_review_not_accepted"
            row["evidence_scope"] = [copy.deepcopy(decision)]
            if reviewed_evidence(decision, evidence_root) and row["quality_level"] == "R1":
                if (
                    row["record_type"] != decision["record_type"]
                    or row["cluster"] != decision["cluster"]
                ):
                    raise ValueError("Reviewed entity scope mismatch")
                row["quality_level"] = "R2"
                row["independent_evidence_verified"] = True
                row["verification_status"] = "reviewed_identity_only_not_all_source_fields"
                row["planning_gaps"].remove("fresh_verification_missing")
                row["planning_gaps"].append("field_scoped_evidence_not_backend_provenance_approval")
        records.append(row)
    entities, review_queue, duplicates = resolve(records)
    # Do not propagate a member's field-scoped R2 to other merged source claims.
    for entity in entities:
        if any(member["quarantine_reasons"] for member in entity["members"]):
            entity["quality_level"] = "R0"
        elif any(member["quality_level"] == "R2" for member in entity["members"]):
            entity["quality_level"] = "R2"
            entity["independent_evidence_verified"] = True
            entity["verification_status"] = "consult_verified_member_field_scope"
    summary = quality_summary(records, entities, review_queue, duplicates)
    summary["independent_evidence_coverage"] = sum(
        r["independent_evidence_verified"] for r in records
    )
    summary["province_assignments"] = dict(Counter(r["province_assignment"] for r in records))
    summary["province_codes"] = dict(
        Counter(r.get("current_province_code", "unresolved") for r in records)
    )
    summary["new_geometry_by_cluster_type"] = dict(
        Counter(
            f"{r['record']['type']}|{r['cluster']}|{r['record_type']}"
            for r in envelopes
            if "geometry" in r
        )
    )
    summary["geometry_types"] = dict(Counter(r["geometry_type"] for r in records))
    summary["verification_by_cluster_type"] = dict(
        Counter(f"{r['cluster']}|{r['record_type']}" for r in records if r["quality_level"] == "R2")
    )
    summary["historical_quarantine_review"] = {
        tax: {"records": count, "decision": TAXONOMY_REVIEW.get(tax, "unreviewed")}
        for tax, count in sorted(
            Counter(r["taxonomy"] for r in records if r["quarantine_reasons"]).items()
        )
    }
    return records, entities, review_queue, summary
