"""Flagship Travel Knowledge CMS, Media, Source Governance, Transport & Accommodation APIs."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models.admin_ops import (
    AdminSystemSetting,
    CmsAccommodationArea,
    CmsCatalogPublication,
    CmsEditorialEntry,
    CmsMediaAsset,
    CmsMediaRevision,
    CmsMediaVariant,
    CmsSourceGovernance,
    CmsTransportTemplate,
)
from app.infrastructure.database import get_session
from app.modules.admin.dependencies import (
    AdminPrincipal,
    record_admin_audit,
    require_admin_permission,
)
from app.modules.admin.permissions import validate_safe_editorial_text
from app.modules.admin.runtime_catalog import (
    invalidate_runtime_overlay_cache,
    load_published_runtime_overlay,
)
from app.modules.concierge.editorial_catalog import (
    PILOT_CLUSTER_METADATA,
    build_editorial_catalog,
    get_cached_knowledge,
)
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.media.image_pipeline import VariantKind
from app.modules.media.service import (
    AllowedScope,
    EntityType,
    MediaCategory,
    UploadInput,
    fetch_governed_media_bytes,
    list_associable_entities,
    replace_media_asset_image,
    sanitized_storage_status,
    serialize_media_asset,
    transition_media_status,
    update_media_metadata,
    upload_media_asset,
)
from app.modules.media.storage import MediaStorageError, get_storage_backend

router = APIRouter(
    prefix="/admin",
    tags=["admin-cms"],
    dependencies=[Depends(local_customer_target)],
)

SessionDep = Annotated[AsyncSession, Depends(get_session)]
KnowledgeDep = Annotated[Knowledge, Depends(get_cached_knowledge)]

MEDIA_LIST_PAGE_SIZE = 200

ALLOWED_INTENTS = frozenset(
    {
        "culture",
        "nature",
        "food",
        "relaxation",
        "discovery",
        "heritage",
        "scenic",
        "quiet",
        "coffee",
    }
)
CANONICAL_SOURCES: tuple[dict[str, Any], ...] = (
    {
        "source_key": "osm-odbl-vietnam",
        "source_name": "OpenStreetMap Contributors (Vietnam Pilot Clusters)",
        "source_url": "https://www.openstreetmap.org/copyright",
        "snapshot_version": "data01-batch-v1",
        "license_code": "ODbL-1.0",
        "attribution_text": "© OpenStreetMap contributors (ODbL 1.0)",
        "verification_status": "verified",
        "allow_internal_processing": True,
        "allow_customer_presentation": True,
        "allow_public_redistribution": False,
        "allow_external_ai_transmission": False,
        "field_provenance": {
            "geometry": "osm_point_or_centroid",
            "names": "osm_tags_name_vi_or_default",
            "external_ai_policy": "blocked_by_data_governance",
        },
    },
    {
        "source_key": "geonames-cc-by-4",
        "source_name": "GeoNames Vietnam National Discovery Index",
        "source_url": "https://www.geonames.org/",
        "snapshot_version": "demo05-170-national-v1",
        "license_code": "CC-BY-4.0",
        "attribution_text": "GeoNames Geographical Database (CC-BY 4.0)",
        "verification_status": "verified",
        "allow_internal_processing": True,
        "allow_customer_presentation": True,
        "allow_public_redistribution": False,
        "allow_external_ai_transmission": False,
        "field_provenance": {
            "entries": "Verified national references across 34 administrative units",
            "settlement_anchors": "44 PPLA/PPLA2 anchors kept distinct from attractions",
        },
    },
    {
        "source_key": "overture-maps-reference",
        "source_name": "Overture Maps Foundation Places Reference",
        "source_url": "https://overturemaps.org/",
        "snapshot_version": "data01-overture-v1",
        "license_code": "CDLA-Permissive-2.0",
        "attribution_text": "Overture Maps Foundation (reference verification only)",
        "verification_status": "under_review",
        "allow_internal_processing": True,
        "allow_customer_presentation": False,
        "allow_public_redistribution": False,
        "allow_external_ai_transmission": False,
        "field_provenance": {
            "usage": "internal deduplication and identity cross-check only",
        },
    },
    {
        "source_key": "adora-editorial-overlay",
        "source_name": "ADORA Curated Vietnamese Editorial Overlay",
        "source_url": "https://adora.internal/editorial-policy",
        "snapshot_version": "adora-v2-editorial-v1",
        "license_code": "ADORA-Proprietary-Internal",
        "attribution_text": "Biên tập nội bộ ADORA",
        "verification_status": "verified",
        "allow_internal_processing": True,
        "allow_customer_presentation": True,
        "allow_public_redistribution": False,
        "allow_external_ai_transmission": False,
        "field_provenance": {
            "scope": "Vietnamese display names, stories, taglines, accommodation area guidance",
        },
    },
)


class StrictDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateEditorialDraftRequest(StrictDTO):
    source_entry_id: str = Field(min_length=3, max_length=120)
    entity_scope: Literal["discovery_entry", "pilot_cluster", "poi"] = "discovery_entry"
    display_name: str = Field(min_length=2, max_length=160)
    editorial_summary: str = Field(min_length=8, max_length=1000)
    tagline: str | None = Field(default=None, max_length=240)
    story: str | None = Field(default=None, max_length=1500)
    exploration_style: str | None = Field(default=None, max_length=400)
    intent_tags: list[str] = Field(default_factory=list, max_length=6)
    editorial_weight: int = Field(default=0, ge=-100, le=100)
    planning_eligible_override: bool | None = None
    province_code: str | None = Field(default=None, max_length=16)
    reference_kind: Literal["attraction", "settlement", "cluster"] = "attraction"
    source_provenance: dict[str, Any] = Field(default_factory=dict)

    @field_validator("display_name", "editorial_summary")
    @classmethod
    def check_safe_required(cls, value: str) -> str:
        return validate_safe_editorial_text(value)

    @field_validator("tagline", "story", "exploration_style")
    @classmethod
    def check_safe_optional(cls, value: str | None) -> str | None:
        return validate_safe_editorial_text(value) if value else None

    @field_validator("intent_tags")
    @classmethod
    def check_intents(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            norm = item.strip().lower()
            if norm not in ALLOWED_INTENTS:
                raise ValueError(f"Unsupported intent tag: {item}")
            if norm not in cleaned:
                cleaned.append(norm)
        return cleaned


class UpdateEditorialDraftRequest(StrictDTO):
    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    editorial_summary: str | None = Field(default=None, min_length=8, max_length=1000)
    tagline: str | None = Field(default=None, max_length=240)
    story: str | None = Field(default=None, max_length=1500)
    exploration_style: str | None = Field(default=None, max_length=400)
    intent_tags: list[str] | None = Field(default=None, max_length=6)
    editorial_weight: int | None = Field(default=None, ge=-100, le=100)
    expected_updated_at: datetime | None = None

    @field_validator("display_name", "editorial_summary", "tagline", "story", "exploration_style")
    @classmethod
    def check_safe(cls, value: str | None) -> str | None:
        return validate_safe_editorial_text(value) if value is not None else None


class ReviewDecisionRequest(StrictDTO):
    decision: Literal["approve", "reject"]
    review_notes: str = Field(min_length=4, max_length=500)

    @field_validator("review_notes")
    @classmethod
    def safe_notes(cls, value: str) -> str:
        return validate_safe_editorial_text(value, "review_notes")


class PublishCatalogRequest(StrictDTO):
    change_summary: str = Field(min_length=5, max_length=400)
    entry_ids: list[UUID] | None = None

    @field_validator("change_summary")
    @classmethod
    def safe_summary(cls, value: str) -> str:
        return validate_safe_editorial_text(value, "change_summary")


class RollbackPublicationRequest(StrictDTO):
    reason: str = Field(min_length=5, max_length=300)


class MediaTransitionRequest(StrictDTO):
    action: Literal["submit", "approve", "publish", "withdraw", "reject", "archive"]
    review_notes: str | None = Field(default=None, max_length=400)
    allowed_scope: AllowedScope | None = None
    expected_revision_no: int | None = Field(default=None, ge=1)


class UpdateMediaMetadataRequest(StrictDTO):
    expected_revision_no: int = Field(ge=1)
    alt_text: str | None = Field(default=None, min_length=3, max_length=240)
    caption: str | None = Field(default=None, min_length=3, max_length=300)
    category: MediaCategory | None = None
    source_reference: str | None = Field(default=None, max_length=300)
    source_creator: str | None = Field(default=None, min_length=2, max_length=160)
    rights_holder: str | None = Field(default=None, max_length=160)
    license_code: str | None = Field(default=None, min_length=2, max_length=80)
    attribution_text: str | None = Field(default=None, min_length=3, max_length=240)
    allowed_scope: AllowedScope | None = None
    entity_type: EntityType | None = None
    entity_id: str | None = Field(default=None, min_length=2, max_length=160)
    target_slug: str | None = Field(default=None, min_length=2, max_length=80)
    display_order: int | None = Field(default=None, ge=0, le=9999)
    is_representative: bool | None = None


class UpdateSourceGovernanceRequest(StrictDTO):
    attribution_text: str | None = Field(default=None, min_length=3, max_length=300)
    verification_status: Literal["verified", "under_review", "restricted", "unknown"] | None = None
    allow_internal_processing: bool | None = None
    allow_customer_presentation: bool | None = None
    allow_public_redistribution: bool | None = None
    allow_external_ai_transmission: bool | None = None
    review_notes: str = Field(min_length=4, max_length=400)


class CreateTransportTemplateRequest(StrictDTO):
    template_key: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]{2,79}$")
    origin_code: Literal["SGN", "HAN", "DAD"]
    destination_cluster: Literal["hanoi", "dalat", "danang-hoian"]
    mode: Literal["flight", "coach", "local"]
    carrier_name: str = Field(min_length=2, max_length=120)
    hub_origin: str = Field(min_length=2, max_length=80)
    hub_destination: str = Field(min_length=2, max_length=80)
    city_pickup_note: str | None = Field(default=None, max_length=240)
    estimated_minutes: int = Field(ge=15, le=2880)
    door_to_door_minutes: int = Field(ge=15, le=3200)
    illustrative_fare_vnd: int = Field(ge=0, le=100_000_000)
    transfer_minutes: int = Field(default=30, ge=0, le=360)
    enabled: bool = True

    @field_validator("carrier_name", "hub_origin", "hub_destination")
    @classmethod
    def check_safe_str(cls, value: str) -> str:
        return validate_safe_editorial_text(value)


class CreateAccommodationAreaRequest(StrictDTO):
    area_key: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]{2,79}$")
    destination_cluster: Literal["hanoi", "dalat", "danang-hoian"]
    area_name: str = Field(min_length=3, max_length=160)
    editorial_rationale: str = Field(min_length=10, max_length=800)
    suitable_intents: list[str] = Field(default_factory=list, max_length=6)
    mobility_assumptions: str = Field(min_length=5, max_length=400)
    geographic_reference: str = Field(min_length=5, max_length=300)
    provenance_note: str = Field(min_length=5, max_length=300)

    @field_validator(
        "area_name",
        "editorial_rationale",
        "mobility_assumptions",
        "geographic_reference",
        "provenance_note",
    )
    @classmethod
    def check_safe_accom(cls, value: str) -> str:
        return validate_safe_editorial_text(value)


class SimpleWorkflowTransitionRequest(StrictDTO):
    action: Literal["submit", "approve", "publish", "reject", "archive"]
    review_notes: str | None = Field(default=None, max_length=400)


def _editorial_dict(row: CmsEditorialEntry) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "source_entry_id": row.source_entry_id,
        "entity_scope": row.entity_scope,
        "revision_no": row.revision_no,
        "status": row.status,
        "display_name": row.display_name,
        "editorial_summary": row.editorial_summary,
        "tagline": row.tagline,
        "story": row.story,
        "exploration_style": row.exploration_style,
        "intent_tags": list(row.intent_tags or []),
        "editorial_weight": row.editorial_weight,
        "planning_eligible_override": row.planning_eligible_override,
        "province_code": row.province_code,
        "reference_kind": row.reference_kind,
        "source_provenance": row.source_provenance,
        "author_id": str(row.author_id),
        "reviewer_id": str(row.reviewer_id) if row.reviewer_id else None,
        "review_notes": row.review_notes,
        "publication_id": str(row.publication_id) if row.publication_id else None,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


# ======================== TRAVEL KNOWLEDGE CMS ========================


@router.get("/knowledge/catalog")
async def get_knowledge_catalog(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.read"))],
    session: SessionDep,
    knowledge: KnowledgeDep,
    q: str | None = Query(default=None, max_length=120),
    province_code: str | None = Query(default=None, max_length=16),
    reference_kind: Literal["all", "attraction", "settlement"] = Query(default="all"),
    planning_only: bool = Query(default=False),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    del admin
    overlay = await load_published_runtime_overlay(session)
    catalog = build_editorial_catalog(knowledge, overlay=overlay)
    entries = list(catalog["entries"])

    if province_code:
        entries = [e for e in entries if e["province_code"] == province_code]
    if reference_kind != "all":
        entries = [e for e in entries if e["reference_kind"] == reference_kind]
    if planning_only:
        entries = [e for e in entries if e["planning_eligible"]]
    if q and q.strip():
        needle = q.strip().lower()
        entries = [
            e
            for e in entries
            if needle in str(e["display_name"]).lower()
            or needle in str(e["source_name"]).lower()
            or needle in str(e["id"]).lower()
            or needle in str(e["province_name"]).lower()
        ]

    total = len(entries)
    return {
        "overlay_version": catalog["overlay_version"],
        "publication_version": overlay.publication_version,
        "source_catalog_sha256": catalog["source_catalog_sha256"],
        "total_baseline_entries": catalog["total_entries"],
        "province_count": catalog["province_count"],
        "settlement_anchor_count": catalog["settlement_anchor_count"],
        "attraction_reference_count": catalog["attraction_reference_count"],
        "pilot_eligible_activity_count": len(knowledge.published),
        "featured_clusters": catalog["featured_clusters"],
        "provinces": catalog["provinces"],
        "items": entries[offset : offset + limit],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/knowledge/coverage")
async def get_knowledge_coverage(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.read"))],
    session: SessionDep,
    knowledge: KnowledgeDep,
) -> dict[str, Any]:
    """Reconcile authoritative baseline counts with active CMS manageability coverage."""
    del admin
    overlay = await load_published_runtime_overlay(session)
    catalog = build_editorial_catalog(knowledge, overlay=overlay)
    places_by_cluster: dict[str, int] = {}
    for place in knowledge.published.values():
        places_by_cluster[place.cluster] = places_by_cluster.get(place.cluster, 0) + 1
    async with session.begin():
        total_revisions = int(
            (await session.scalar(select(func.count()).select_from(CmsEditorialEntry))) or 0
        )
        total_publications = int(
            (await session.scalar(select(func.count()).select_from(CmsCatalogPublication))) or 0
        )
    return {
        "province_count": catalog["province_count"],
        "national_discovery_total": catalog["total_entries"],
        "settlement_anchor_count": catalog["settlement_anchor_count"],
        "attraction_reference_count": catalog["attraction_reference_count"],
        "pilot_cluster_count": len(PILOT_CLUSTER_METADATA),
        "pilot_eligible_activity_total": len(knowledge.published),
        "pilot_activities_by_cluster": places_by_cluster,
        "cms_manageable_discovery_entries": catalog["total_entries"],
        "cms_manageable_pilot_clusters": len(PILOT_CLUSTER_METADATA),
        "cms_manageable_pilot_activities": len(knowledge.published),
        "active_publication_version": overlay.publication_version,
        "active_publication_sha256": overlay.publication_sha256,
        "runtime_watermark": overlay.watermark,
        "editorial_revision_count": total_revisions,
        "publication_count": total_publications,
        "source_catalog_sha256": catalog["source_catalog_sha256"],
    }


@router.get("/knowledge/pilot-places")
async def list_pilot_places(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.read"))],
    session: SessionDep,
    knowledge: KnowledgeDep,
    cluster: str = Query(default="all", max_length=40),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=40, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Browse every catalogue attraction with its published CMS overlay status."""
    del admin
    overlay = await load_published_runtime_overlay(session)
    places = list(knowledge.published.values())
    if cluster != "all":
        places = [p for p in places if p.cluster == cluster]
    if q and q.strip():
        needle = q.strip().lower()
        places = [
            p
            for p in places
            if needle in p.name.lower()
            or needle in p.id.lower()
            or needle in p.area.lower()
            or needle in p.taxonomy.lower()
        ]
    places.sort(key=lambda p: (p.cluster, p.area, p.name))
    total = len(places)
    page = places[offset : offset + limit]
    items = []
    for p in page:
        cms_entry = overlay.entries_by_source_id.get(p.id)
        items.append(
            {
                "id": p.id,
                "name": str(cms_entry.get("display_name") or p.name) if cms_entry else p.name,
                "source_name": p.name,
                "cluster": p.cluster,
                "area": p.area,
                "taxonomy": p.taxonomy,
                "topics": list(p.topics),
                "quality": p.quality,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "cms_overlaid": cms_entry is not None,
            }
        )
    return {
        "items": items,
        "total": total,
        "total_pilot_places": len(knowledge.published),
        "limit": limit,
        "offset": offset,
    }


@router.get("/knowledge/entries")
async def list_editorial_entries(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.read"))],
    session: SessionDep,
    entry_status: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    del admin
    async with session.begin():
        stmt = select(CmsEditorialEntry).order_by(CmsEditorialEntry.updated_at.desc())
        if entry_status and entry_status != "all":
            stmt = stmt.where(CmsEditorialEntry.status == entry_status)
        rows = (await session.scalars(stmt.limit(300))).all()

    items = [_editorial_dict(r) for r in rows]
    if q and q.strip():
        needle = q.strip().lower()
        items = [
            i
            for i in items
            if needle in i["display_name"].lower() or needle in i["source_entry_id"].lower()
        ]
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "limit": limit,
        "offset": offset,
    }


@router.post("/knowledge/entries", status_code=status.HTTP_201_CREATED)
async def create_editorial_draft(
    payload: CreateEditorialDraftRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.edit"))],
    session: SessionDep,
    knowledge: KnowledgeDep,
) -> dict[str, Any]:
    # Verify source identity against accepted baseline (prevent fabricated source IDs)
    catalog = build_editorial_catalog(knowledge)
    known_ids = {e["id"] for e in catalog["entries"]}
    cluster_ids = {f"cluster:{ck}" for ck in PILOT_CLUSTER_METADATA}
    if payload.entity_scope == "pilot_cluster":
        if payload.source_entry_id not in cluster_ids:
            raise HTTPException(
                status_code=422,
                detail=(
                    "pilot_cluster source_entry_id must be one of "
                    "cluster:<region>, for example cluster:dalat"
                ),
            )
    elif payload.entity_scope == "discovery_entry":
        if payload.source_entry_id not in known_ids:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Unknown baseline discovery source_entry_id; original source identity required"
                ),
            )
    else:
        # Allow overlaying any catalogue place (inheriting its own source and licence),
        # while brand-new editorial POI records still require explicit source_name & license_code.
        prov = dict(payload.source_provenance)
        baseline_place = knowledge.published.get(payload.source_entry_id)
        if baseline_place is not None:
            open_street_map = "ODbL-1.0" in baseline_place.licenses
            prov.setdefault(
                "source_name",
                "OpenStreetMap Contributors (Vietnam Pilot Clusters)"
                if open_street_map
                else baseline_place.evidence[0].dataset,
            )
            prov.setdefault("license_code", baseline_place.licenses[0])
            prov.setdefault("baseline_cluster", baseline_place.cluster)
            prov.setdefault("baseline_quality", baseline_place.quality)
        elif not prov.get("source_name") or not prov.get("license_code"):
            raise HTTPException(
                status_code=422,
                detail=(
                    "New editorial POI records require "
                    "source_provenance.source_name and license_code"
                ),
            )
        payload.source_provenance = prov

    now = datetime.now(UTC)
    async with session.begin():
        max_rev = await session.scalar(
            select(func.coalesce(func.max(CmsEditorialEntry.revision_no), 0)).where(
                CmsEditorialEntry.source_entry_id == payload.source_entry_id
            )
        )
        row = CmsEditorialEntry(
            source_entry_id=payload.source_entry_id,
            entity_scope=payload.entity_scope,
            revision_no=int(max_rev or 0) + 1,
            status="draft",
            display_name=payload.display_name,
            editorial_summary=payload.editorial_summary,
            tagline=payload.tagline,
            story=payload.story,
            exploration_style=payload.exploration_style,
            intent_tags=payload.intent_tags,
            editorial_weight=payload.editorial_weight,
            planning_eligible_override=payload.planning_eligible_override,
            province_code=payload.province_code,
            reference_kind=payload.reference_kind,
            source_provenance=payload.source_provenance,
            author_id=admin.user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        await session.flush()
        record_admin_audit(
            session,
            admin,
            action="cms.editorial_draft_created",
            entity_type="cms_editorial_entry",
            entity_id=row.id,
            after={
                "source_entry_id": row.source_entry_id,
                "revision_no": row.revision_no,
                "display_name": row.display_name,
            },
        )
        result = _editorial_dict(row)
    return result


@router.patch("/knowledge/entries/{entry_id}")
async def update_editorial_draft(
    entry_id: UUID,
    payload: UpdateEditorialDraftRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.edit"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with session.begin():
        row = await session.scalar(
            select(CmsEditorialEntry).where(CmsEditorialEntry.id == entry_id).with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Editorial entry not found")
        if row.status not in {"draft", "rejected"}:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Only draft or rejected revisions may be edited directly; create a new revision"
                ),
            )
        if payload.expected_updated_at is not None:
            expected_utc = (
                payload.expected_updated_at.astimezone(UTC)
                if payload.expected_updated_at.tzinfo is not None
                else payload.expected_updated_at.replace(tzinfo=UTC)
            )
            current_utc = (
                row.updated_at.astimezone(UTC)
                if row.updated_at.tzinfo is not None
                else row.updated_at.replace(tzinfo=UTC)
            )
            if current_utc != expected_utc:
                raise HTTPException(
                    status_code=409,
                    detail="Editorial revision was modified concurrently; reload before saving",
                )
        before = {"display_name": row.display_name, "status": row.status}
        if payload.display_name is not None:
            row.display_name = payload.display_name
        if payload.editorial_summary is not None:
            row.editorial_summary = payload.editorial_summary
        if payload.tagline is not None:
            row.tagline = payload.tagline
        if payload.story is not None:
            row.story = payload.story
        if payload.exploration_style is not None:
            row.exploration_style = payload.exploration_style
        if payload.intent_tags is not None:
            row.intent_tags = payload.intent_tags
        if payload.editorial_weight is not None:
            row.editorial_weight = payload.editorial_weight
        row.status = "draft"
        prev_updated = (
            row.updated_at.astimezone(UTC)
            if row.updated_at.tzinfo is not None
            else row.updated_at.replace(tzinfo=UTC)
        )
        row.updated_at = max(now, prev_updated + timedelta(microseconds=1))
        record_admin_audit(
            session,
            admin,
            action="cms.editorial_draft_updated",
            entity_type="cms_editorial_entry",
            entity_id=row.id,
            before=before,
            after={"display_name": row.display_name, "status": row.status},
        )
        result = _editorial_dict(row)
    return result


@router.post("/knowledge/entries/{entry_id}/submit")
async def submit_editorial_for_review(
    entry_id: UUID,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.edit"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with session.begin():
        row = await session.scalar(
            select(CmsEditorialEntry).where(CmsEditorialEntry.id == entry_id).with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Editorial entry not found")
        if row.status not in {"draft", "rejected"}:
            raise HTTPException(
                status_code=409, detail=f"Cannot submit entry in status {row.status}"
            )
        row.status = "in_review"
        row.updated_at = now
        record_admin_audit(
            session,
            admin,
            action="cms.editorial_submitted",
            entity_type="cms_editorial_entry",
            entity_id=row.id,
            after={"source_entry_id": row.source_entry_id, "revision_no": row.revision_no},
        )
        result = _editorial_dict(row)
    return result


@router.post("/knowledge/entries/{entry_id}/review")
async def review_editorial_entry(
    entry_id: UUID,
    payload: ReviewDecisionRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.publish"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with session.begin():
        row = await session.scalar(
            select(CmsEditorialEntry).where(CmsEditorialEntry.id == entry_id).with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Editorial entry not found")
        if row.status != "in_review":
            raise HTTPException(status_code=409, detail="Only in_review entries can be reviewed")

        distinct_setting = await session.get(AdminSystemSetting, "cms.require_distinct_reviewer")
        require_distinct = bool(
            distinct_setting
            and isinstance(distinct_setting.value_json, dict)
            and distinct_setting.value_json.get("enabled") is True
        )
        if payload.decision == "approve" and require_distinct and row.author_id == admin.user.id:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Author cannot self-approve their own draft; a distinct reviewer is required"
                ),
            )

        before_status = row.status
        row.status = "approved" if payload.decision == "approve" else "rejected"
        row.reviewer_id = admin.user.id
        row.review_notes = payload.review_notes
        row.updated_at = now
        record_admin_audit(
            session,
            admin,
            action=f"cms.editorial_{payload.decision}d",
            entity_type="cms_editorial_entry",
            entity_id=row.id,
            reason=payload.review_notes,
            before={"status": before_status},
            after={"status": row.status, "revision_no": row.revision_no},
        )
        result = _editorial_dict(row)
    return result


@router.post("/knowledge/publications", status_code=status.HTTP_201_CREATED)
async def publish_catalog_release(
    payload: PublishCatalogRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.publish"))],
    session: SessionDep,
) -> dict[str, Any]:
    """Transactionally publish all approved editorial entries into a new immutable snapshot."""
    now = datetime.now(UTC)
    async with session.begin():
        # Serialize concurrent CMS publications transactionally (safe even when table is empty)
        await session.execute(text("SELECT pg_advisory_xact_lock(72041001)"))
        prev_pub = await session.scalar(
            select(CmsCatalogPublication)
            .where(CmsCatalogPublication.status == "published")
            .with_for_update()
        )
        max_ver = await session.scalar(
            select(func.coalesce(func.max(CmsCatalogPublication.version_no), 0))
        )
        next_ver = int(max_ver or 0) + 1

        stmt = select(CmsEditorialEntry).where(CmsEditorialEntry.status == "approved")
        if payload.entry_ids:
            stmt = stmt.where(CmsEditorialEntry.id.in_(payload.entry_ids))
        approved_rows = (await session.scalars(stmt.with_for_update())).all()
        if not approved_rows:
            raise HTTPException(
                status_code=409,
                detail="No approved editorial entries available to publish",
            )

        entries_snap: dict[str, Any] = {}
        clusters_snap: dict[str, Any] = {}
        if prev_pub is not None and isinstance(prev_pub.snapshot_payload, dict):
            entries_snap = dict(prev_pub.snapshot_payload.get("entries") or {})
            clusters_snap = dict(prev_pub.snapshot_payload.get("clusters") or {})

        # Supersede prior published rows for the same source_entry_id
        updated_source_ids = {r.source_entry_id for r in approved_rows}
        prior_published = (
            await session.scalars(
                select(CmsEditorialEntry)
                .where(
                    CmsEditorialEntry.source_entry_id.in_(updated_source_ids),
                    CmsEditorialEntry.status == "published",
                )
                .with_for_update()
            )
        ).all()
        for old_row in prior_published:
            old_row.status = "superseded"
            old_row.updated_at = now

        for row in approved_rows:
            entry_data = {
                "entry_id": str(row.id),
                "source_entry_id": row.source_entry_id,
                "revision_no": row.revision_no,
                "display_name": row.display_name,
                "editorial_summary": row.editorial_summary,
                "tagline": row.tagline,
                "story": row.story,
                "exploration_style": row.exploration_style,
                "intent_tags": list(row.intent_tags or []),
                "editorial_weight": row.editorial_weight,
                "reference_kind": row.reference_kind,
            }
            if row.entity_scope == "pilot_cluster" and row.source_entry_id.startswith("cluster:"):
                ck = row.source_entry_id.split(":", 1)[1]
                clusters_snap[ck] = entry_data
            else:
                entries_snap[row.source_entry_id] = entry_data

        snapshot_payload = {"entries": entries_snap, "clusters": clusters_snap}
        digest = hashlib.sha256(
            json.dumps(
                snapshot_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()

        if prev_pub is not None:
            prev_pub.status = "superseded"
            await session.flush()

        new_pub = CmsCatalogPublication(
            version_no=next_ver,
            status="published",
            published_by=admin.user.id,
            published_at=now,
            change_summary=payload.change_summary,
            snapshot_sha256=digest,
            entry_count=len(entries_snap) + len(clusters_snap),
            snapshot_payload=snapshot_payload,
        )
        session.add(new_pub)
        await session.flush()

        for row in approved_rows:
            row.status = "published"
            row.publication_id = new_pub.id
            row.updated_at = now

        record_admin_audit(
            session,
            admin,
            action="cms.catalog_published",
            entity_type="cms_catalog_publication",
            entity_id=new_pub.id,
            reason=payload.change_summary,
            after={
                "version_no": new_pub.version_no,
                "snapshot_sha256": new_pub.snapshot_sha256,
                "published_entry_count": len(approved_rows),
            },
        )
        resp = {
            "id": str(new_pub.id),
            "version_no": new_pub.version_no,
            "status": new_pub.status,
            "published_at": new_pub.published_at.isoformat(),
            "change_summary": new_pub.change_summary,
            "snapshot_sha256": new_pub.snapshot_sha256,
            "entry_count": new_pub.entry_count,
        }

    invalidate_runtime_overlay_cache()
    return resp


@router.get("/knowledge/publications")
async def list_catalog_publications(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.read"))],
    session: SessionDep,
) -> dict[str, Any]:
    del admin
    async with session.begin():
        rows = (
            await session.scalars(
                select(CmsCatalogPublication)
                .order_by(CmsCatalogPublication.version_no.desc())
                .limit(50)
            )
        ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "version_no": r.version_no,
                "status": r.status,
                "published_by": str(r.published_by),
                "published_at": r.published_at.isoformat(),
                "rollback_from_version": r.rollback_from_version,
                "change_summary": r.change_summary,
                "snapshot_sha256": r.snapshot_sha256,
                "entry_count": r.entry_count,
            }
            for r in rows
        ]
    }


@router.post("/knowledge/publications/{version_no}/rollback", status_code=status.HTTP_201_CREATED)
async def rollback_catalog_publication(
    version_no: int,
    payload: RollbackPublicationRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("knowledge.publish"))],
    session: SessionDep,
) -> dict[str, Any]:
    """Safe rollback via a NEW publication revision restoring a prior snapshot (or baseline v0)."""
    now = datetime.now(UTC)
    async with session.begin():
        # Serialize concurrent CMS publications transactionally (safe even when table is empty)
        await session.execute(text("SELECT pg_advisory_xact_lock(72041001)"))
        prev_pub = await session.scalar(
            select(CmsCatalogPublication)
            .where(CmsCatalogPublication.status == "published")
            .with_for_update()
        )
        max_ver = await session.scalar(
            select(func.coalesce(func.max(CmsCatalogPublication.version_no), 0))
        )
        next_ver = int(max_ver or 0) + 1

        if version_no == 0:
            target_payload: dict[str, Any] = {"entries": {}, "clusters": {}}
        else:
            target_pub = await session.scalar(
                select(CmsCatalogPublication).where(CmsCatalogPublication.version_no == version_no)
            )
            if target_pub is None:
                raise HTTPException(status_code=404, detail="Target publication version not found")
            target_payload = dict(target_pub.snapshot_payload or {"entries": {}, "clusters": {}})

        digest = hashlib.sha256(
            json.dumps(
                target_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()

        if prev_pub is not None:
            prev_pub.status = "superseded"
            await session.flush()

        new_pub = CmsCatalogPublication(
            version_no=next_ver,
            status="published",
            published_by=admin.user.id,
            published_at=now,
            rollback_from_version=version_no,
            change_summary=f"Rollback về phiên bản v{version_no}: {payload.reason}",
            snapshot_sha256=digest,
            entry_count=len(target_payload.get("entries") or {})
            + len(target_payload.get("clusters") or {}),
            snapshot_payload=target_payload,
        )
        session.add(new_pub)
        await session.flush()
        record_admin_audit(
            session,
            admin,
            action="cms.catalog_rolled_back",
            entity_type="cms_catalog_publication",
            entity_id=new_pub.id,
            reason=payload.reason,
            after={
                "version_no": new_pub.version_no,
                "rollback_from_version": version_no,
                "snapshot_sha256": new_pub.snapshot_sha256,
            },
        )
        resp = {
            "id": str(new_pub.id),
            "version_no": new_pub.version_no,
            "rollback_from_version": version_no,
            "status": new_pub.status,
            "published_at": new_pub.published_at.isoformat(),
            "change_summary": new_pub.change_summary,
            "snapshot_sha256": new_pub.snapshot_sha256,
        }

    invalidate_runtime_overlay_cache()
    return resp


# ======================== GOVERNED MEDIA ========================


@router.get("/media/status")
async def get_media_storage_status(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
) -> dict[str, Any]:
    del admin
    return sanitized_storage_status()


@router.post("/media/check-storage")
async def check_media_storage_connectivity(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    try:
        backend = get_storage_backend()
        res = await backend.check_connectivity()
    except MediaStorageError as exc:
        return {
            "ok": False,
            "provider": get_settings().media_storage_provider,
            "bucket": None,
            "region": None,
            "status_code": exc.code,
            "http_status": None,
            "detail": str(exc),
        }
    async with session.begin():
        record_admin_audit(
            session,
            admin,
            action="cms.media_storage_checked",
            entity_type="media_storage",
            after={
                "provider": res.provider,
                "bucket": res.bucket,
                "ok": res.ok,
                "status_code": res.status_code,
            },
        )
    return {
        "ok": res.ok,
        "provider": res.provider,
        "bucket": res.bucket,
        "region": res.region,
        "status_code": res.status_code,
        "http_status": res.http_status,
        "detail": res.detail,
    }


@router.get("/media/entities")
async def get_media_associable_entities(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
    knowledge: KnowledgeDep,
) -> dict[str, Any]:
    del admin
    async with session.begin():
        return await list_associable_entities(session, knowledge)


@router.get("/media")
async def list_media_assets(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
    target_slug: str | None = Query(default=None, max_length=100),
    entity_type: str | None = Query(default=None, max_length=40),
    entity_id: str | None = Query(default=None, max_length=160),
    storage_provider: str | None = Query(default=None, max_length=16),
    category: str | None = Query(default=None, max_length=32),
    media_status: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=120),
) -> dict[str, Any]:
    del admin
    async with session.begin():
        stmt = select(CmsMediaAsset).order_by(
            CmsMediaAsset.is_representative.desc(),
            CmsMediaAsset.display_order.asc(),
            CmsMediaAsset.created_at.desc(),
        )
        if target_slug:
            stmt = stmt.where(CmsMediaAsset.target_slug == target_slug)
        if entity_type and entity_type != "all":
            stmt = stmt.where(CmsMediaAsset.entity_type == entity_type)
        if entity_id:
            stmt = stmt.where(CmsMediaAsset.entity_id == entity_id)
        if storage_provider and storage_provider != "all":
            stmt = stmt.where(CmsMediaAsset.storage_provider == storage_provider)
        if category and category != "all":
            stmt = stmt.where(CmsMediaAsset.category == category)
        if media_status and media_status != "all":
            stmt = stmt.where(CmsMediaAsset.status == media_status)
        rows = list((await session.scalars(stmt)).all())
        if q and q.strip():
            needle = q.strip().lower()
            rows = [
                r
                for r in rows
                if needle in r.target_slug.lower()
                or needle in (r.entity_id or "").lower()
                or needle in r.caption.lower()
                or needle in r.alt_text.lower()
                or needle in r.source_creator.lower()
                or needle in r.license_code.lower()
            ]
        # Search and count cover the whole library; only the page itself is bounded.
        total = len(rows)
        rows = rows[:MEDIA_LIST_PAGE_SIZE]
        asset_ids = [r.id for r in rows]
        variants_by_asset: dict[UUID, list[CmsMediaVariant]] = {}
        if asset_ids:
            vrows = (
                await session.scalars(
                    select(CmsMediaVariant).where(
                        CmsMediaVariant.asset_id.in_(asset_ids),
                        CmsMediaVariant.is_active.is_(True),
                    )
                )
            ).all()
            for vr in vrows:
                variants_by_asset.setdefault(vr.asset_id, []).append(vr)
    return {
        "items": [serialize_media_asset(r, variants_by_asset.get(r.id, [])) for r in rows],
        "total": total,
        "storage": sanitized_storage_status(),
    }


@router.get("/media/{asset_id}")
async def get_media_asset_detail(
    asset_id: UUID,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    del admin
    async with session.begin():
        row = await session.scalar(select(CmsMediaAsset).where(CmsMediaAsset.id == asset_id))
        if row is None:
            raise HTTPException(status_code=404, detail="Media asset not found")
        variants = list(
            (
                await session.scalars(
                    select(CmsMediaVariant).where(
                        CmsMediaVariant.asset_id == row.id,
                        CmsMediaVariant.is_active.is_(True),
                    )
                )
            ).all()
        )
        revisions = list(
            (
                await session.scalars(
                    select(CmsMediaRevision)
                    .where(CmsMediaRevision.asset_id == row.id)
                    .order_by(CmsMediaRevision.created_at.desc())
                    .limit(30)
                )
            ).all()
        )
    payload = serialize_media_asset(row, variants)
    payload["revisions"] = [
        {
            "id": str(rev.id),
            "version_no": rev.version_no,
            "operation_id": rev.operation_id,
            "event_type": rev.event_type,
            "storage_provider": rev.storage_provider,
            "original_sha256": rev.original_sha256,
            "original_byte_size": rev.original_byte_size,
            "variant_count": len(rev.variant_manifest or []),
            "notes": rev.notes,
            "created_at": rev.created_at.isoformat(),
        }
        for rev in revisions
    ]
    return payload


@router.get("/media/{asset_id}/revisions")
async def list_media_asset_revisions(
    asset_id: UUID,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    del admin
    async with session.begin():
        exists = await session.scalar(select(CmsMediaAsset.id).where(CmsMediaAsset.id == asset_id))
        if exists is None:
            raise HTTPException(status_code=404, detail="Media asset not found")
        revisions = list(
            (
                await session.scalars(
                    select(CmsMediaRevision)
                    .where(CmsMediaRevision.asset_id == asset_id)
                    .order_by(CmsMediaRevision.created_at.desc())
                    .limit(50)
                )
            ).all()
        )
    return {
        "items": [
            {
                "id": str(rev.id),
                "version_no": rev.version_no,
                "operation_id": rev.operation_id,
                "event_type": rev.event_type,
                "storage_provider": rev.storage_provider,
                "original_sha256": rev.original_sha256,
                "original_byte_size": rev.original_byte_size,
                "variant_manifest": rev.variant_manifest,
                "notes": rev.notes,
                "created_at": rev.created_at.isoformat(),
            }
            for rev in revisions
        ]
    }


@router.get("/media/{asset_id}/preview")
async def preview_admin_media_asset(
    asset_id: UUID,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
    variant: Annotated[VariantKind, Query()] = "card",
) -> Response:
    del admin
    raw, mime_type, _sha, headers = await fetch_governed_media_bytes(
        session,
        asset_id=asset_id,
        variant_kind=variant,
        admin_preview=True,
    )
    return Response(content=raw, media_type=mime_type, headers=headers)


@router.post("/media/upload", status_code=status.HTTP_201_CREATED)
async def upload_governed_media(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
    knowledge: KnowledgeDep,
    file: Annotated[UploadFile, File(...)],
    target_slug: Annotated[str, Form(..., min_length=2, max_length=80)],
    alt_text: Annotated[str, Form(..., min_length=3, max_length=240)],
    caption: Annotated[str, Form(..., min_length=3, max_length=300)],
    source_creator: Annotated[str, Form(..., min_length=2, max_length=160)],
    license_code: Annotated[str, Form(..., min_length=2, max_length=80)],
    attribution_text: Annotated[str, Form(..., min_length=3, max_length=240)],
    entity_type: Annotated[EntityType, Form()] = "destination",
    entity_id: Annotated[str | None, Form(max_length=160)] = None,
    category: Annotated[MediaCategory, Form()] = "gallery",
    source_reference: Annotated[str | None, Form(max_length=300)] = None,
    rights_holder: Annotated[str | None, Form(max_length=160)] = None,
    allowed_scope: Annotated[AllowedScope, Form()] = "internal_only",
    display_order: Annotated[int, Form()] = 0,
    is_representative: Annotated[bool, Form()] = False,
) -> dict[str, Any]:
    settings = get_settings()
    max_bytes = settings.media_max_upload_mb * 1024 * 1024
    raw = await file.read(max_bytes + 1)
    return await upload_media_asset(
        session,
        knowledge,
        admin,
        UploadInput(
            raw_bytes=raw,
            filename=file.filename or "upload.bin",
            target_slug=target_slug,
            entity_type=entity_type,
            entity_id=entity_id,
            category=category,
            alt_text=alt_text,
            caption=caption,
            source_creator=source_creator,
            license_code=license_code,
            attribution_text=attribution_text,
            source_reference=source_reference,
            rights_holder=rights_holder,
            allowed_scope=allowed_scope,
            display_order=display_order,
            is_representative=is_representative,
        ),
    )


@router.post("/media/upload-batch", status_code=status.HTTP_201_CREATED)
async def upload_governed_media_batch(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
    knowledge: KnowledgeDep,
    files: Annotated[list[UploadFile], File(...)],
    target_slug: Annotated[str, Form(..., min_length=2, max_length=80)],
    alt_text: Annotated[str, Form(..., min_length=3, max_length=240)],
    caption: Annotated[str, Form(..., min_length=3, max_length=300)],
    source_creator: Annotated[str, Form(..., min_length=2, max_length=160)],
    license_code: Annotated[str, Form(..., min_length=2, max_length=80)],
    attribution_text: Annotated[str, Form(..., min_length=3, max_length=240)],
    entity_type: Annotated[EntityType, Form()] = "destination",
    entity_id: Annotated[str | None, Form(max_length=160)] = None,
    category: Annotated[MediaCategory, Form()] = "gallery",
    source_reference: Annotated[str | None, Form(max_length=300)] = None,
    rights_holder: Annotated[str | None, Form(max_length=160)] = None,
    allowed_scope: Annotated[AllowedScope, Form()] = "internal_only",
    display_order_start: Annotated[int, Form()] = 0,
    first_is_representative: Annotated[bool, Form()] = False,
) -> dict[str, Any]:
    settings = get_settings()
    if not files or len(files) > settings.media_max_batch_files:
        raise HTTPException(
            status_code=422,
            detail=f"Batch upload accepts between 1 and {settings.media_max_batch_files} files",
        )
    max_bytes = settings.media_max_upload_mb * 1024 * 1024
    uploaded: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    for idx, up in enumerate(files):
        fname = up.filename or f"file-{idx + 1}"
        try:
            raw = await up.read(max_bytes + 1)
            suffix = f" ({idx + 1})" if len(files) > 1 else ""
            item = await upload_media_asset(
                session,
                knowledge,
                admin,
                UploadInput(
                    raw_bytes=raw,
                    filename=fname,
                    target_slug=target_slug,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    category=category,
                    alt_text=f"{alt_text.strip()}{suffix}",
                    caption=f"{caption.strip()}{suffix}",
                    source_creator=source_creator,
                    license_code=license_code,
                    attribution_text=attribution_text,
                    source_reference=source_reference,
                    rights_holder=rights_holder,
                    allowed_scope=allowed_scope,
                    display_order=display_order_start + idx,
                    is_representative=first_is_representative and idx == 0,
                ),
            )
            uploaded.append(item)
        except HTTPException as exc:
            failed.append(
                {
                    "filename": fname,
                    "status_code": exc.status_code,
                    "error": str(exc.detail),
                }
            )
    return {
        "total_submitted": len(files),
        "uploaded_count": len(uploaded),
        "failed_count": len(failed),
        "partial_failure": bool(uploaded and failed),
        "uploaded": uploaded,
        "failed": failed,
    }


@router.patch("/media/{asset_id}")
async def patch_governed_media(
    asset_id: UUID,
    payload: UpdateMediaMetadataRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
    knowledge: KnowledgeDep,
) -> dict[str, Any]:
    return await update_media_metadata(
        session,
        knowledge,
        admin,
        asset_id=asset_id,
        expected_revision_no=payload.expected_revision_no,
        alt_text=payload.alt_text,
        caption=payload.caption,
        category=payload.category,
        source_reference=payload.source_reference,
        source_creator=payload.source_creator,
        rights_holder=payload.rights_holder,
        license_code=payload.license_code,
        attribution_text=payload.attribution_text,
        allowed_scope=payload.allowed_scope,
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        target_slug=payload.target_slug,
        display_order=payload.display_order,
        is_representative=payload.is_representative,
    )


@router.post("/media/{asset_id}/replace")
async def replace_governed_media(
    asset_id: UUID,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
    file: Annotated[UploadFile, File(...)],
    expected_revision_no: Annotated[int, Form(..., ge=1)],
    notes: Annotated[str | None, Form(max_length=400)] = None,
) -> dict[str, Any]:
    settings = get_settings()
    max_bytes = settings.media_max_upload_mb * 1024 * 1024
    raw = await file.read(max_bytes + 1)
    return await replace_media_asset_image(
        session,
        admin,
        asset_id=asset_id,
        raw_bytes=raw,
        filename=file.filename or "replacement.bin",
        expected_revision_no=expected_revision_no,
        notes=notes,
    )


@router.post("/media/{asset_id}/transition")
async def transition_media_asset(
    asset_id: UUID,
    payload: MediaTransitionRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("media.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    return await transition_media_status(
        session,
        admin,
        asset_id=asset_id,
        action=payload.action,
        review_notes=payload.review_notes,
        allowed_scope=payload.allowed_scope,
        expected_revision_no=payload.expected_revision_no,
    )


# ======================== SOURCE GOVERNANCE ========================


async def ensure_canonical_sources(session: AsyncSession) -> list[CmsSourceGovernance]:
    rows = (
        await session.scalars(select(CmsSourceGovernance).order_by(CmsSourceGovernance.source_key))
    ).all()
    existing_keys = {r.source_key for r in rows}
    added = False
    for spec in CANONICAL_SOURCES:
        if spec["source_key"] not in existing_keys:
            session.add(CmsSourceGovernance(**spec))
            added = True
    if added:
        await session.flush()
        rows = (
            await session.scalars(
                select(CmsSourceGovernance).order_by(CmsSourceGovernance.source_key)
            )
        ).all()
    return list(rows)


def _source_dict(r: CmsSourceGovernance) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "source_key": r.source_key,
        "source_name": r.source_name,
        "source_url": r.source_url,
        "snapshot_version": r.snapshot_version,
        "license_code": r.license_code,
        "attribution_text": r.attribution_text,
        "verification_status": r.verification_status,
        "allow_internal_processing": r.allow_internal_processing,
        "allow_customer_presentation": r.allow_customer_presentation,
        "allow_public_redistribution": r.allow_public_redistribution,
        "allow_external_ai_transmission": r.allow_external_ai_transmission,
        "field_provenance": r.field_provenance,
        "review_notes": r.review_notes,
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
        "updated_at": r.updated_at.isoformat(),
    }


@router.get("/sources")
async def list_sources(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("sources.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    del admin
    async with session.begin():
        rows = await ensure_canonical_sources(session)
    return {"items": [_source_dict(r) for r in rows], "total": len(rows)}


@router.patch("/sources/{source_id}")
async def update_source_governance(
    source_id: UUID,
    payload: UpdateSourceGovernanceRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("sources.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    # Hard data governance guard: editorial admins cannot unlock blocked external AI transmission
    # or public redistribution of raw baseline datasets.
    if payload.allow_external_ai_transmission is True:
        raise HTTPException(
            status_code=403,
            detail=(
                "External AI transmission of raw source datasets is blocked by ADORA privacy policy"
            ),
        )
    if payload.allow_public_redistribution is True:
        raise HTTPException(
            status_code=403,
            detail="Public bulk redistribution cannot be enabled from Operations Studio",
        )

    now = datetime.now(UTC)
    async with session.begin():
        row = await session.scalar(
            select(CmsSourceGovernance).where(CmsSourceGovernance.id == source_id).with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Source record not found")

        before = {
            "verification_status": row.verification_status,
            "allow_customer_presentation": row.allow_customer_presentation,
        }
        if payload.attribution_text is not None:
            row.attribution_text = validate_safe_editorial_text(payload.attribution_text)
        if payload.verification_status is not None:
            row.verification_status = payload.verification_status
            if payload.verification_status in {"unknown", "restricted"}:
                row.allow_customer_presentation = False
        if payload.allow_internal_processing is not None:
            row.allow_internal_processing = payload.allow_internal_processing
        if payload.allow_customer_presentation is not None:
            if (
                row.verification_status in {"unknown", "restricted"}
                and payload.allow_customer_presentation
            ):
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "Unknown or restricted sources cannot be approved for customer presentation"
                    ),
                )
            row.allow_customer_presentation = payload.allow_customer_presentation
        row.review_notes = validate_safe_editorial_text(payload.review_notes, "review_notes")
        row.reviewed_by = admin.user.id
        row.reviewed_at = now
        row.updated_at = now
        record_admin_audit(
            session,
            admin,
            action="cms.source_governance_updated",
            entity_type="cms_source_governance",
            entity_id=row.id,
            reason=payload.review_notes,
            before=before,
            after={
                "verification_status": row.verification_status,
                "allow_customer_presentation": row.allow_customer_presentation,
                "allow_external_ai_transmission": row.allow_external_ai_transmission,
            },
        )
        result = _source_dict(row)
    return result


# ======================== TRANSPORTATION CMS ========================


def _transport_dict(r: CmsTransportTemplate) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "template_key": r.template_key,
        "revision_no": r.revision_no,
        "origin_code": r.origin_code,
        "destination_cluster": r.destination_cluster,
        "mode": r.mode,
        "carrier_name": r.carrier_name,
        "hub_origin": r.hub_origin,
        "hub_destination": r.hub_destination,
        "city_pickup_note": r.city_pickup_note,
        "estimated_minutes": r.estimated_minutes,
        "door_to_door_minutes": r.door_to_door_minutes,
        "illustrative_fare_vnd": int(r.illustrative_fare_vnd),
        "transfer_minutes": r.transfer_minutes,
        "enabled": r.enabled,
        "status": r.status,
        "review_notes": r.review_notes,
        "created_at": r.created_at.isoformat(),
        "updated_at": r.updated_at.isoformat(),
    }


@router.get("/transport/templates")
async def list_transport_templates(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("transport.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    del admin
    async with session.begin():
        rows = (
            await session.scalars(
                select(CmsTransportTemplate)
                .order_by(CmsTransportTemplate.updated_at.desc())
                .limit(100)
            )
        ).all()
    return {
        "disclaimer": (
            "DEMO — SIMULATED TRANSPORT TEMPLATES ONLY. "
            "Not real tickets or airline/coach inventory."
        ),
        "items": [_transport_dict(r) for r in rows],
        "total": len(rows),
    }


@router.post("/transport/templates", status_code=status.HTTP_201_CREATED)
async def create_transport_template(
    payload: CreateTransportTemplateRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("transport.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    if payload.door_to_door_minutes < payload.estimated_minutes:
        raise HTTPException(
            status_code=422,
            detail="door_to_door_minutes must be >= estimated_minutes",
        )
    now = datetime.now(UTC)
    async with session.begin():
        max_rev = await session.scalar(
            select(func.coalesce(func.max(CmsTransportTemplate.revision_no), 0)).where(
                CmsTransportTemplate.template_key == payload.template_key
            )
        )
        row = CmsTransportTemplate(
            template_key=payload.template_key,
            revision_no=int(max_rev or 0) + 1,
            origin_code=payload.origin_code,
            destination_cluster=payload.destination_cluster,
            mode=payload.mode,
            carrier_name=payload.carrier_name,
            hub_origin=payload.hub_origin,
            hub_destination=payload.hub_destination,
            city_pickup_note=payload.city_pickup_note,
            estimated_minutes=payload.estimated_minutes,
            door_to_door_minutes=payload.door_to_door_minutes,
            illustrative_fare_vnd=payload.illustrative_fare_vnd,
            transfer_minutes=payload.transfer_minutes,
            enabled=payload.enabled,
            status="draft",
            author_id=admin.user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        await session.flush()
        record_admin_audit(
            session,
            admin,
            action="cms.transport_draft_created",
            entity_type="cms_transport_template",
            entity_id=row.id,
            after={
                "template_key": row.template_key,
                "revision_no": row.revision_no,
                "mode": row.mode,
                "illustrative_fare_vnd": int(row.illustrative_fare_vnd),
            },
        )
        result = _transport_dict(row)
    return result


@router.post("/transport/templates/{template_id}/transition")
async def transition_transport_template(
    template_id: UUID,
    payload: SimpleWorkflowTransitionRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("transport.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    if (
        payload.action in {"approve", "publish", "reject"}
        and "knowledge.publish" not in admin.permissions
    ):
        raise HTTPException(
            status_code=403,
            detail="Publishing transport templates requires knowledge.publish permission",
        )
    now = datetime.now(UTC)
    mapping = {
        "submit": "in_review",
        "approve": "approved",
        "publish": "published",
        "reject": "rejected",
        "archive": "archived",
    }
    async with session.begin():
        row = await session.scalar(
            select(CmsTransportTemplate)
            .where(CmsTransportTemplate.id == template_id)
            .with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Transport template not found")
        before = row.status
        row.status = mapping[payload.action]
        if payload.action in {"approve", "publish", "reject"}:
            row.reviewer_id = admin.user.id
        if payload.review_notes:
            row.review_notes = validate_safe_editorial_text(payload.review_notes, "review_notes")
        row.updated_at = now
        record_admin_audit(
            session,
            admin,
            action=f"cms.transport_{payload.action}",
            entity_type="cms_transport_template",
            entity_id=row.id,
            reason=payload.review_notes,
            before={"status": before},
            after={"status": row.status, "template_key": row.template_key},
        )
        result = _transport_dict(row)
    invalidate_runtime_overlay_cache()
    return result


# ======================== ACCOMMODATION AREA CMS ========================


def _accom_dict(r: CmsAccommodationArea) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "area_key": r.area_key,
        "revision_no": r.revision_no,
        "destination_cluster": r.destination_cluster,
        "area_name": r.area_name,
        "editorial_rationale": r.editorial_rationale,
        "suitable_intents": list(r.suitable_intents or []),
        "mobility_assumptions": r.mobility_assumptions,
        "geographic_reference": r.geographic_reference,
        "provenance_note": r.provenance_note,
        "status": r.status,
        "review_notes": r.review_notes,
        "created_at": r.created_at.isoformat(),
        "updated_at": r.updated_at.isoformat(),
    }


@router.get("/accommodation/areas")
async def list_accommodation_areas(
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("accommodation.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    del admin
    async with session.begin():
        rows = (
            await session.scalars(
                select(CmsAccommodationArea)
                .order_by(CmsAccommodationArea.updated_at.desc())
                .limit(100)
            )
        ).all()
    return {
        "disclaimer": (
            "Khu vực lưu trú gợi ý theo vị trí địa lý — "
            "ADORA không tự thêm khách sạn, giá phòng hay tình trạng phòng trống."
        ),
        "items": [_accom_dict(r) for r in rows],
        "total": len(rows),
    }


@router.post("/accommodation/areas", status_code=status.HTTP_201_CREATED)
async def create_accommodation_area(
    payload: CreateAccommodationAreaRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("accommodation.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with session.begin():
        max_rev = await session.scalar(
            select(func.coalesce(func.max(CmsAccommodationArea.revision_no), 0)).where(
                CmsAccommodationArea.area_key == payload.area_key
            )
        )
        row = CmsAccommodationArea(
            area_key=payload.area_key,
            revision_no=int(max_rev or 0) + 1,
            destination_cluster=payload.destination_cluster,
            area_name=payload.area_name,
            editorial_rationale=payload.editorial_rationale,
            suitable_intents=payload.suitable_intents,
            mobility_assumptions=payload.mobility_assumptions,
            geographic_reference=payload.geographic_reference,
            provenance_note=payload.provenance_note,
            status="draft",
            author_id=admin.user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        await session.flush()
        record_admin_audit(
            session,
            admin,
            action="cms.accommodation_draft_created",
            entity_type="cms_accommodation_area",
            entity_id=row.id,
            after={"area_key": row.area_key, "revision_no": row.revision_no},
        )
        result = _accom_dict(row)
    return result


@router.post("/accommodation/areas/{area_id}/transition")
async def transition_accommodation_area(
    area_id: UUID,
    payload: SimpleWorkflowTransitionRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("accommodation.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    if (
        payload.action in {"approve", "publish", "reject"}
        and "knowledge.publish" not in admin.permissions
    ):
        raise HTTPException(
            status_code=403,
            detail="Publishing accommodation areas requires knowledge.publish permission",
        )
    now = datetime.now(UTC)
    mapping = {
        "submit": "in_review",
        "approve": "approved",
        "publish": "published",
        "reject": "rejected",
        "archive": "archived",
    }
    async with session.begin():
        row = await session.scalar(
            select(CmsAccommodationArea).where(CmsAccommodationArea.id == area_id).with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Accommodation area not found")
        before = row.status
        row.status = mapping[payload.action]
        if payload.action in {"approve", "publish", "reject"}:
            row.reviewer_id = admin.user.id
        if payload.review_notes:
            row.review_notes = validate_safe_editorial_text(payload.review_notes, "review_notes")
        row.updated_at = now
        record_admin_audit(
            session,
            admin,
            action=f"cms.accommodation_{payload.action}",
            entity_type="cms_accommodation_area",
            entity_id=row.id,
            reason=payload.review_notes,
            before={"status": before},
            after={"status": row.status, "area_key": row.area_key},
        )
        result = _accom_dict(row)
    invalidate_runtime_overlay_cache()
    return result
