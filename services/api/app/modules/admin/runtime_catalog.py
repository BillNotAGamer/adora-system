"""Published CMS runtime overlay loader consumed live by customer Discovery, Detail & Concierge.

Strictly serves ONLY `status = 'published'` revisions (never draft, in_review, rejected,
or archived records) and invalidates immediately upon publication or rollback.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.admin_ops import (
    AdminAiConfig,
    AdminSystemSetting,
    CmsAccommodationArea,
    CmsCatalogPublication,
    CmsMediaAsset,
    CmsTransportTemplate,
)


@dataclass(frozen=True)
class PublishedRuntimeOverlay:
    publication_version: int | None = None
    publication_sha256: str | None = None
    entries_by_source_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    clusters_by_key: dict[str, dict[str, Any]] = field(default_factory=dict)
    media_by_slug: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    transport_by_route: dict[tuple[str, str], list[dict[str, Any]]] = field(default_factory=dict)
    accommodation_by_cluster: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    ai_force_fallback_only: bool = False
    ai_max_calls_cap: int = 40
    ai_prompt_version: int | None = None


_CACHE_GENERATION: int = 0
_CACHED_OVERLAY: tuple[int, PublishedRuntimeOverlay] | None = None


def invalidate_runtime_overlay_cache() -> None:
    """Immediately invalidate the in-process runtime overlay cache after any publication."""
    global _CACHE_GENERATION, _CACHED_OVERLAY
    _CACHE_GENERATION += 1
    _CACHED_OVERLAY = None


async def load_published_runtime_overlay(session: AsyncSession) -> PublishedRuntimeOverlay:
    """Load active published CMS catalog, media, transport, accommodation & AI guard."""
    global _CACHED_OVERLAY
    if _CACHED_OVERLAY is not None and _CACHED_OVERLAY[0] == _CACHE_GENERATION:
        return _CACHED_OVERLAY[1]

    gen = _CACHE_GENERATION

    async def _query() -> PublishedRuntimeOverlay:
        pub = await session.scalar(
            select(CmsCatalogPublication)
            .where(CmsCatalogPublication.status == "published")
            .order_by(CmsCatalogPublication.version_no.desc())
            .limit(1)
        )
        entries_map: dict[str, dict[str, Any]] = {}
        clusters_map: dict[str, dict[str, Any]] = {}
        if pub is not None and isinstance(pub.snapshot_payload, dict):
            raw_entries = pub.snapshot_payload.get("entries")
            if isinstance(raw_entries, dict):
                for sid, data in raw_entries.items():
                    if isinstance(data, dict):
                        entries_map[str(sid)] = data
            raw_clusters = pub.snapshot_payload.get("clusters")
            if isinstance(raw_clusters, dict):
                for ck, data in raw_clusters.items():
                    if isinstance(data, dict):
                        clusters_map[str(ck)] = data

        media_rows = (
            await session.scalars(
                select(CmsMediaAsset)
                .where(
                    CmsMediaAsset.status == "published",
                    CmsMediaAsset.allowed_scope == "customer_presentation",
                )
                .order_by(CmsMediaAsset.display_order.asc(), CmsMediaAsset.created_at.desc())
                .limit(200)
            )
        ).all()
        media_by_slug: dict[str, list[dict[str, Any]]] = {}
        for asset in media_rows:
            media_by_slug.setdefault(asset.target_slug, []).append(
                {
                    "id": str(asset.id),
                    "url": f"/api/customer/concierge?action=media&id={asset.id}",
                    "api_url": f"/api/v1/concierge/media/{asset.id}",
                    "alt_text": asset.alt_text,
                    "caption": asset.caption,
                    "attribution_text": asset.attribution_text,
                    "license_code": asset.license_code,
                    "display_order": asset.display_order,
                }
            )

        transport_rows = (
            await session.scalars(
                select(CmsTransportTemplate)
                .where(CmsTransportTemplate.status == "published")
                .order_by(
                    CmsTransportTemplate.revision_no.desc(), CmsTransportTemplate.updated_at.desc()
                )
                .limit(100)
            )
        ).all()
        latest_transport_by_key: dict[str, CmsTransportTemplate] = {}
        for trow in transport_rows:
            if trow.template_key not in latest_transport_by_key:
                latest_transport_by_key[trow.template_key] = trow
        transport_by_route: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for trow in latest_transport_by_key.values():
            if not trow.enabled:
                continue
            transport_by_route.setdefault((trow.origin_code, trow.destination_cluster), []).append(
                {
                    "id": f"cms:{trow.template_key}:v{trow.revision_no}",
                    "mode": trow.mode,
                    "carrier": f"{trow.carrier_name} (Mô phỏng CMS v{trow.revision_no})",
                    "estimated_minutes": trow.estimated_minutes,
                    "estimated_door_to_door_minutes": trow.door_to_door_minutes,
                    "illustrative_fare_vnd": int(trow.illustrative_fare_vnd),
                    "hub_origin": trow.hub_origin,
                    "hub_destination": trow.hub_destination,
                    "city_pickup_note": trow.city_pickup_note,
                    "transfer_minutes": trow.transfer_minutes,
                }
            )

        accom_rows = (
            await session.scalars(
                select(CmsAccommodationArea)
                .where(CmsAccommodationArea.status == "published")
                .order_by(
                    CmsAccommodationArea.revision_no.desc(), CmsAccommodationArea.updated_at.desc()
                )
                .limit(100)
            )
        ).all()
        latest_accom_by_key: dict[str, CmsAccommodationArea] = {}
        for arow in accom_rows:
            if arow.area_key not in latest_accom_by_key:
                latest_accom_by_key[arow.area_key] = arow
        accommodation_by_cluster: dict[str, list[dict[str, Any]]] = {}
        for arow in latest_accom_by_key.values():
            accommodation_by_cluster.setdefault(arow.destination_cluster, []).append(
                {
                    "area_key": arow.area_key,
                    "revision_no": arow.revision_no,
                    "area_name": arow.area_name,
                    "editorial_rationale": arow.editorial_rationale,
                    "suitable_intents": list(arow.suitable_intents or []),
                    "mobility_assumptions": arow.mobility_assumptions,
                    "geographic_reference": arow.geographic_reference,
                    "provenance_note": arow.provenance_note,
                }
            )

        ai_cfg = await session.scalar(
            select(AdminAiConfig)
            .where(AdminAiConfig.status == "active")
            .order_by(AdminAiConfig.version_no.desc())
            .limit(1)
        )
        kill_setting = await session.get(AdminSystemSetting, "ai.runtime_kill_switch")
        kill_switch = bool(
            kill_setting
            and isinstance(kill_setting.value_json, dict)
            and kill_setting.value_json.get("force_fallback_only") is True
        )

        return PublishedRuntimeOverlay(
            publication_version=pub.version_no if pub else None,
            publication_sha256=pub.snapshot_sha256 if pub else None,
            entries_by_source_id=entries_map,
            clusters_by_key=clusters_map,
            media_by_slug=media_by_slug,
            transport_by_route=transport_by_route,
            accommodation_by_cluster=accommodation_by_cluster,
            ai_force_fallback_only=kill_switch or bool(ai_cfg and ai_cfg.force_fallback_only),
            ai_max_calls_cap=ai_cfg.max_calls_cap if ai_cfg else 40,
            ai_prompt_version=ai_cfg.version_no if ai_cfg else None,
        )

    if session.in_transaction():
        overlay = await _query()
    else:
        async with session.begin():
            overlay = await _query()

    _CACHED_OVERLAY = (gen, overlay)
    return overlay
