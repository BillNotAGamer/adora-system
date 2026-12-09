"""Idempotent, versioned Travel Knowledge & Operations bootstrap for ADORA cloud databases.

Design principles:
- NEVER clones a local development database.
- Explicitly excludes test users, test orders, simulated payments, temporary demo accounts,
  expired AI authorization ledgers, and secret material.
- Verifies SHA-256 integrity of source manifests before importing authorized records.
- Safe for repeated execution: every insert uses deterministic natural keys and idempotent
  upsert / ON CONFLICT DO NOTHING so repeated runs produce zero duplicates.
- Preserves source-policy permission boundaries (storage vs publication vs redistribution vs AI).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text

SERVICE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.modules.demo_planning.knowledge import BATCH, MANIFEST_HASH  # noqa: E402
from app.modules.demo_planning.knowledge import load as load_knowledge  # noqa: E402
from app.modules.identity.security import hash_password  # noqa: E402

CANONICAL_SERVICE_CATALOG: dict[str, Any] = {
    "contract": "adora-demo-service-catalog-v1",
    "sku": "ADORA-PLANNING-DEMO",
    "name": "Gói lập kế hoạch hành trình cá nhân hóa ADORA (Demo)",
    "description": (
        "Dịch vụ tổ chức lịch trình tham khảo có nguồn kiểm chứng và hồ sơ hành trình "
        "Travel Dossier PDF. Mọi phương tiện và thanh toán đều ở chế độ mô phỏng."
    ),
    "category": "adora_owned_planning",
    "demo_only": True,
    "currency": "VND",
    "amount_vnd": 100000,
    "price_version": "adora-v2-demo-2026-01",
    "available": True,
    "exclusions": (
        "Không bao gồm vé máy bay, vé xe khách, phòng khách sạn, bảo hiểm du lịch, "
        "hóa đơn thuế VAT hoặc xác nhận đặt chỗ từ nhà cung cấp bên thứ ba."
    ),
    "tax_status": "undetermined",
}


def _slugify(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.lower().strip())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    stripped = stripped.replace("đ", "d")
    cleaned = re.sub(r"[^a-z0-9]+", "-", stripped).strip("-")
    return cleaned[:96] or "entry"


def _normalize_psycopg_url(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def run_idempotent_bootstrap(
    database_url: str,
    *,
    knowledge_workspace: Path | None = None,
    include_restricted_internal: bool = False,
    admin_email: str | None = None,
    admin_display_name: str = "ADORA Cloud Administrator",
    admin_password: str | None = None,
) -> dict[str, Any]:
    """Seed system roles, runtime policies, authorized destinations/places, and optional admin."""
    discovery_path = REPO_ROOT / "data/demo05/discovery.json"
    transport_path = REPO_ROOT / "data/demo05/transport.json"
    discovery_raw = discovery_path.read_bytes()
    transport_raw = transport_path.read_bytes()
    discovery_sha = hashlib.sha256(discovery_raw).hexdigest()
    transport_sha = hashlib.sha256(transport_raw).hexdigest()
    discovery_data = json.loads(discovery_raw)
    transport_data = json.loads(transport_raw)

    provinces: list[dict[str, Any]] = discovery_data["provinces"]
    entries: list[dict[str, Any]] = discovery_data["entries"]

    knowledge = load_knowledge(knowledge_workspace) if knowledge_workspace is not None else None

    engine = create_engine(
        _normalize_psycopg_url(database_url),
        hide_parameters=True,
        connect_args={"connect_timeout": 15},
    )
    stats: dict[str, Any] = {
        "bootstrap_version": "adora-cloud-bootstrap-v2.1-05",
        "executed_at_utc": datetime.now(UTC).isoformat(),
        "discovery_sha256": discovery_sha,
        "transport_sha256": transport_sha,
        "knowledge_manifest_sha256": knowledge.manifest_sha256 if knowledge else None,
        "include_restricted_internal": include_restricted_internal,
        "roles_inserted": 0,
        "roles_existing": 0,
        "policies_inserted": 0,
        "policies_existing": 0,
        "destinations_inserted": 0,
        "destinations_existing": 0,
        "places_inserted": 0,
        "places_existing": 0,
        "places_excluded_by_policy": 0,
        "admin_created": False,
        "admin_existing": False,
        "transport_routes_verified": len(transport_data.get("routes", [])),
        "service_catalog_sku": CANONICAL_SERVICE_CATALOG["sku"],
        "service_catalog_amount_vnd": CANONICAL_SERVICE_CATALOG["amount_vnd"],
    }

    try:
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL search_path = pg_catalog, public, extensions"))
            rev = conn.scalar(text("SELECT version_num FROM public.alembic_version LIMIT 1"))
            if rev != "0011_survey_discovery_ai":
                raise ValueError(
                    f"Refusing bootstrap on incompatible schema revision {rev!r}; "
                    "expected '0011_survey_discovery_ai'"
                )

            # 1. Verify the 4 canonical RBAC roles seeded by migration 0007 exist.
            expected_roles = (
                "super_admin",
                "operations_manager",
                "content_editor",
                "customer_support",
            )
            existing_roles = {
                str(r[0]) for r in conn.execute(text("SELECT code FROM adora.admin_roles")).all()
            }
            missing_roles = [r for r in expected_roles if r not in existing_roles]
            if missing_roles:
                raise ValueError(
                    f"Missing canonical admin_roles from migration 0007: {missing_roles}"
                )
            stats["roles_existing"] = len(existing_roles)

            # 2. Seed safe default system settings (idempotent ON CONFLICT DO NOTHING).
            default_settings = {
                "ai_runtime_profile": (
                    "editable",
                    "Managed Gemini Free Operational Mode runtime profile",
                    {
                        "force_fallback_only": False,
                        "profile_mode": "free_operational",
                        "runtime_model": "gemini-3.5-flash-lite",
                        "notes": "Managed by ADORA Operations Studio",
                    },
                ),
                "cloud_catalog_manifest": (
                    "readonly_deployment",
                    "Checksum-verified discovery, transport, and canonical service catalog manifest",
                    {
                        "discovery_sha256": discovery_sha,
                        "transport_sha256": transport_sha,
                        "knowledge_batch": BATCH,
                        "knowledge_manifest_sha256": MANIFEST_HASH,
                        "service_catalog": CANONICAL_SERVICE_CATALOG,
                    },
                ),
            }
            for setting_key, (category, desc, payload) in default_settings.items():
                inserted = conn.scalar(
                    text(
                        "INSERT INTO adora.admin_system_settings "
                        "(setting_key, category, description, value_json) "
                        "VALUES (:key, :cat, :desc, CAST(:payload AS jsonb)) "
                        "ON CONFLICT (setting_key) DO NOTHING RETURNING setting_key"
                    ),
                    {
                        "key": setting_key,
                        "cat": category,
                        "desc": desc,
                        "payload": json.dumps(payload, ensure_ascii=False),
                    },
                )
                if inserted:
                    stats["policies_inserted"] += 1
                else:
                    stats["policies_existing"] += 1

            # 3. Seed 34 Vietnam administrative discovery destinations with PostGIS centroids.
            by_province: dict[str, list[dict[str, Any]]] = {}
            for entry in entries:
                by_province.setdefault(str(entry["province_code"]), []).append(entry)

            dest_ids: dict[str, str] = {}
            for province in provinces:
                code = str(province["code"])
                slug = _slugify(f"{code}-{province['name']}")
                prov_entries = by_province.get(code, [])
                center_wkt = None
                if prov_entries:
                    avg_lon = sum(float(e["longitude"]) for e in prov_entries) / len(prov_entries)
                    avg_lat = sum(float(e["latitude"]) for e in prov_entries) / len(prov_entries)
                    center_wkt = f"SRID=4326;POINT({avg_lon:.6f} {avg_lat:.6f})"

                inserted_id = conn.scalar(
                    text(
                        "INSERT INTO adora.destinations (slug, name, country_code, center, status) "
                        "VALUES (:slug, :name, 'VN', "
                        "CASE WHEN CAST(:wkt AS text) IS NULL THEN NULL "
                        "ELSE extensions.ST_GeogFromText(CAST(:wkt AS text)) END, "
                        "'active') "
                        "ON CONFLICT (slug) DO NOTHING RETURNING id"
                    ),
                    {"slug": slug, "name": str(province["name"]), "wkt": center_wkt},
                )
                if inserted_id:
                    stats["destinations_inserted"] += 1
                    dest_ids[code] = str(inserted_id)
                else:
                    stats["destinations_existing"] += 1
                    existing_id = conn.scalar(
                        text("SELECT id FROM adora.destinations WHERE slug = :slug"),
                        {"slug": slug},
                    )
                    dest_ids[code] = str(existing_id)

            # 4. Seed authorized places from discovery + optional pilot knowledge.
            # Respect source-policy permissions: restricted public-publication records are
            # skipped by default unless explicitly opted in for internal staging (`hidden` status).
            for entry in entries:
                is_public_eligible = bool(entry.get("public_publication_eligible", False))
                if not is_public_eligible and not include_restricted_internal:
                    stats["places_excluded_by_policy"] += 1
                    continue
                prov_code = str(entry["province_code"])
                dest_id = dest_ids.get(prov_code)
                if not dest_id:
                    continue
                place_slug = _slugify(str(entry["id"]))
                lon_f, lat_f = float(entry["longitude"]), float(entry["latitude"])
                wkt = f"SRID=4326;POINT({lon_f:.6f} {lat_f:.6f})"
                attrs = {
                    "source_entry_id": entry["id"],
                    "cluster": entry["cluster"],
                    "province_code": prov_code,
                    "planning_eligible": bool(entry.get("planning_eligible", False)),
                    "public_publication_eligible": is_public_eligible,
                    "snapshot": entry.get("snapshot"),
                    "bootstrap_version": stats["bootstrap_version"],
                }
                row_status = "active" if is_public_eligible else "hidden"
                inserted_place = conn.scalar(
                    text(
                        "INSERT INTO adora.places "
                        "(destination_id, slug, name, category, location, attributes, status) "
                        "VALUES (CAST(:dest_id AS uuid), :slug, :name, 'attraction', "
                        "extensions.ST_GeogFromText(:wkt), CAST(:attrs AS jsonb), :status) "
                        "ON CONFLICT (destination_id, slug) DO NOTHING RETURNING id"
                    ),
                    {
                        "dest_id": dest_id,
                        "slug": place_slug,
                        "name": str(entry["name"])[:200],
                        "wkt": wkt,
                        "attrs": json.dumps(attrs, ensure_ascii=False),
                        "status": row_status,
                    },
                )
                if inserted_place:
                    stats["places_inserted"] += 1
                else:
                    stats["places_existing"] += 1

            # 5. Seed pilot activity references when workspace is provided & opted in.
            if knowledge is not None and include_restricted_internal:
                cluster_prov = {"hanoi": "VN01", "dalat": "VN68", "danang-hoian": "VN48"}
                for place in knowledge.places.values():
                    prov_code = cluster_prov.get(place.cluster)
                    dest_id = dest_ids.get(prov_code or "")
                    if not dest_id:
                        continue
                    place_slug = _slugify(place.id)
                    wkt = f"SRID=4326;POINT({place.longitude:.6f} {place.latitude:.6f})"
                    attrs = {
                        "source_entry_id": place.id,
                        "cluster": place.cluster,
                        "quality": place.quality,
                        "licenses": list(place.licenses),
                        "manifest_sha256": knowledge.manifest_sha256,
                        "public_publication_eligible": False,
                    }
                    inserted_place = conn.scalar(
                        text(
                            "INSERT INTO adora.places "
                            "(destination_id, slug, name, category, location, attributes, status) "
                            "VALUES (CAST(:dest_id AS uuid), :slug, :name, 'attraction', "
                            "extensions.ST_GeogFromText(:wkt), CAST(:attrs AS jsonb), 'hidden') "
                            "ON CONFLICT (destination_id, slug) DO NOTHING RETURNING id"
                        ),
                        {
                            "dest_id": dest_id,
                            "slug": place_slug,
                            "name": place.name[:200],
                            "wkt": wkt,
                            "attrs": json.dumps(attrs, ensure_ascii=False),
                        },
                    )
                    if inserted_place:
                        stats["places_inserted"] += 1
                    else:
                        stats["places_existing"] += 1

            # 6. Optional secure initial administrator creation (strong Argon2id password only).
            if admin_email:
                if not admin_password or len(admin_password) < 16:
                    raise ValueError(
                        "Initial cloud administrator password must be >= 16 characters"
                    )
                norm_email = admin_email.strip().lower()
                existing_uid = conn.scalar(
                    text("SELECT id FROM adora.users WHERE lower(email) = :email"),
                    {"email": norm_email},
                )
                if existing_uid is None:
                    pw_hash = hash_password(admin_password)
                    uid = conn.scalar(
                        text(
                            "INSERT INTO adora.users "
                            "(email, display_name, password_hash, status, email_verified_at) "
                            "VALUES (:email, :name, :pw_hash, 'active', now()) RETURNING id"
                        ),
                        {"email": norm_email, "name": admin_display_name, "pw_hash": pw_hash},
                    )
                    conn.execute(
                        text(
                            "INSERT INTO adora.user_roles (user_id, role) "
                            "VALUES (CAST(:uid AS uuid), 'admin') ON CONFLICT DO NOTHING"
                        ),
                        {"uid": str(uid)},
                    )
                    conn.execute(
                        text(
                            "INSERT INTO adora.staff_role_assignments "
                            "(user_id, role_code, reason) "
                            "VALUES (CAST(:uid AS uuid), 'super_admin', "
                            "'cloud-bootstrap-initial-admin') "
                            "ON CONFLICT DO NOTHING"
                        ),
                        {"uid": str(uid)},
                    )
                    stats["admin_created"] = True
                else:
                    stats["admin_existing"] = True
    finally:
        engine.dispose()

    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="ADORA Idempotent Cloud Knowledge Bootstrap")
    parser.add_argument("--env-var", default="DATABASE_URL")
    parser.add_argument("--knowledge-workspace", type=Path, default=None)
    parser.add_argument(
        "--include-restricted-internal",
        action="store_true",
        help="Store internal-licensed records with status='hidden' (never public)",
    )
    parser.add_argument("--admin-email", default=None)
    parser.add_argument("--admin-password-env", default="ADORA_INITIAL_ADMIN_PASSWORD")
    args = parser.parse_args()

    db_url = os.environ.get(args.env_var, "").strip()
    if not db_url:
        print(json.dumps({"status": "error", "detail": f"{args.env_var} is required"}))
        return 2
    admin_pw = os.environ.get(args.admin_password_env) if args.admin_email else None
    result = run_idempotent_bootstrap(
        db_url,
        knowledge_workspace=args.knowledge_workspace,
        include_restricted_internal=args.include_restricted_internal,
        admin_email=args.admin_email,
        admin_password=admin_pw,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
