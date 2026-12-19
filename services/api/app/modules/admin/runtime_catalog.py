"""Published CMS runtime overlay loader consumed live by customer Discovery, Detail & Concierge.

Strictly serves ONLY `status = 'published'` revisions (never draft, in_review, rejected,
or archived records) and invalidates immediately upon publication or rollback.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.admin_ops import (
    AdminAiConfig,
    AdminSystemSetting,
    CmsAccommodationArea,
    CmsCatalogPublication,
    CmsMediaAsset,
    CmsTransportTemplate,
)
from app.domain.models.base import SCHEMA_NAME

LICENSE_URLS = {
    "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
    **{
        f"CC-{kind.upper()}-{version}": f"https://creativecommons.org/licenses/{kind}/{version}/"
        for kind in ("by", "by-sa")
        for version in ("1.0", "2.0", "2.5", "3.0", "4.0")
    },
}


def public_source_url(reference: str | None) -> str | None:
    """Photo credits link to the original page only when the stored reference is a web address."""
    return reference if reference and reference.startswith("https://") else None


@dataclass(frozen=True)
class PublishedRuntimeOverlay:
    publication_version: int | None = None
    publication_sha256: str | None = None
    entries_by_source_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    clusters_by_key: dict[str, dict[str, Any]] = field(default_factory=dict)
    media_by_slug: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    media_by_activity: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    media_by_transport: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    media_by_accommodation: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    transport_by_route: dict[tuple[str, str], list[dict[str, Any]]] = field(default_factory=dict)
    accommodation_by_cluster: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    ai_force_fallback_only: bool = False
    ai_max_calls_cap: int = 40
    ai_prompt_version: int | None = None
    watermark: str = "none"


_WATERMARK_QUERY = text(
    f"""
    SELECT
      COALESCE(
        (SELECT version_no::text || ':' || snapshot_sha256
           FROM {SCHEMA_NAME}.cms_catalog_publications
          WHERE status = 'published'
          ORDER BY version_no DESC
          LIMIT 1),
        'none'
      ) AS pub_wm,
      COALESCE(
        (SELECT md5(
                  string_agg(
                    id::text || ':' || version_no::text || ':' || revision_no::text || ':'
                    || is_representative::text || ':' || display_order::text || ':'
                    || entity_type || ':' || COALESCE(entity_id, target_slug) || ':'
                    || extract(epoch FROM updated_at)::text,
                    ',' ORDER BY id
                  )
                )
           FROM {SCHEMA_NAME}.cms_media_assets
          WHERE status = 'published' AND allowed_scope = 'customer_presentation'),
        'none'
      ) AS media_wm,
      COALESCE(
        (SELECT md5(
                  string_agg(
                    id::text || ':' || enabled::text || ':'
                    || extract(epoch FROM updated_at)::text,
                    ',' ORDER BY id
                  )
                )
           FROM {SCHEMA_NAME}.cms_transport_templates
          WHERE status = 'published'),
        'none'
      ) AS tr_wm,
      COALESCE(
        (SELECT md5(
                  string_agg(
                    id::text || ':' || extract(epoch FROM updated_at)::text,
                    ',' ORDER BY id
                  )
                )
           FROM {SCHEMA_NAME}.cms_accommodation_areas
          WHERE status = 'published'),
        'none'
      ) AS ac_wm,
      COALESCE(
        (SELECT version_no::text || ':' || force_fallback_only::text || ':'
                || max_calls_cap::text
           FROM {SCHEMA_NAME}.admin_ai_configs
          WHERE status = 'active'
          ORDER BY version_no DESC
          LIMIT 1),
        'none'
      ) AS ai_wm,
      COALESCE(
        (SELECT extract(epoch FROM updated_at)::text || ':' || value_json::text
           FROM {SCHEMA_NAME}.admin_system_settings
          WHERE setting_key = 'ai.runtime_kill_switch'
          LIMIT 1),
        'none'
      ) AS kill_wm
    """
)

_CACHED_OVERLAY: tuple[str, PublishedRuntimeOverlay] | None = None


def invalidate_runtime_overlay_cache() -> None:
    """Clear the process-local cache entry; authoritative state is verified via DB watermark."""
    global _CACHED_OVERLAY
    _CACHED_OVERLAY = None


async def _fetch_runtime_watermark(session: AsyncSession) -> str:
    row = (await session.execute(_WATERMARK_QUERY)).one()
    return "|".join(str(part) for part in row)


async def load_published_runtime_overlay(
    session: AsyncSession,
    *,
    force_refresh: bool = False,
) -> PublishedRuntimeOverlay:
    """Load active published CMS catalog, media, transport, accommodation & AI guard.

    Uses a single PostgreSQL-authoritative watermark query so separate uvicorn worker
    processes immediately detect publications, rollbacks, media withdrawals, transport/
    accommodation updates, and AI kill-switch changes without stale cross-worker reads.
    """
    global _CACHED_OVERLAY

    async def _resolve() -> PublishedRuntimeOverlay:
        global _CACHED_OVERLAY
        watermark = await _fetch_runtime_watermark(session)
        if not force_refresh and _CACHED_OVERLAY is not None and _CACHED_OVERLAY[0] == watermark:
            return _CACHED_OVERLAY[1]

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
                .order_by(
                    CmsMediaAsset.is_representative.desc(),
                    CmsMediaAsset.display_order.asc(),
                    CmsMediaAsset.created_at.desc(),
                )
                .limit(300)
            )
        ).all()
        media_by_slug: dict[str, list[dict[str, Any]]] = {}
        media_by_activity: dict[str, list[dict[str, Any]]] = {}
        media_by_transport: dict[str, list[dict[str, Any]]] = {}
        media_by_accommodation: dict[str, list[dict[str, Any]]] = {}
        for asset in media_rows:
            ver = max(1, int(asset.version_no or 1))
            base_media_url = f"/api/customer/concierge?action=media&id={asset.id}"
            entry = {
                "id": str(asset.id),
                "url": f"{base_media_url}&variant=hero&v={ver}",
                "hero_url": f"{base_media_url}&variant=hero&v={ver}",
                "card_url": f"{base_media_url}&variant=card&v={ver}",
                "thumbnail_url": f"{base_media_url}&variant=thumbnail&v={ver}",
                "api_url": f"/api/v1/concierge/media/{asset.id}?variant=hero&v={ver}",
                "alt_text": asset.alt_text,
                "caption": asset.caption,
                "attribution_text": asset.attribution_text,
                "license_code": asset.license_code,
                "source_url": public_source_url(asset.source_reference),
                "license_url": LICENSE_URLS.get(asset.license_code),
                "display_order": asset.display_order,
                "is_representative": bool(asset.is_representative),
                "category": asset.category,
                "storage_provider": asset.storage_provider,
                "version_no": ver,
                "width": asset.width,
                "height": asset.height,
                "entity_type": asset.entity_type,
                "entity_id": asset.entity_id or asset.target_slug,
            }
            eid = asset.entity_id or asset.target_slug
            if asset.entity_type == "destination":
                media_by_slug.setdefault(asset.target_slug, []).append(entry)
                if eid != asset.target_slug:
                    media_by_slug.setdefault(eid, []).append(entry)
            elif asset.entity_type == "activity":
                media_by_activity.setdefault(eid, []).append(entry)
            elif asset.entity_type in {"transport_flight", "transport_coach", "transport_local"}:
                media_by_transport.setdefault(eid, []).append(entry)
            elif asset.entity_type == "accommodation_area":
                media_by_accommodation.setdefault(eid, []).append(entry)
                if asset.target_slug != eid:
                    media_by_accommodation.setdefault(asset.target_slug, []).append(entry)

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

        overlay = PublishedRuntimeOverlay(
            publication_version=pub.version_no if pub else None,
            publication_sha256=pub.snapshot_sha256 if pub else None,
            entries_by_source_id=entries_map,
            clusters_by_key=clusters_map,
            media_by_slug=media_by_slug,
            media_by_activity=media_by_activity,
            media_by_transport=media_by_transport,
            media_by_accommodation=media_by_accommodation,
            transport_by_route=transport_by_route,
            accommodation_by_cluster=accommodation_by_cluster,
            ai_force_fallback_only=kill_switch or bool(ai_cfg and ai_cfg.force_fallback_only),
            ai_max_calls_cap=ai_cfg.max_calls_cap if ai_cfg else 40,
            ai_prompt_version=ai_cfg.version_no if ai_cfg else None,
            watermark=watermark,
        )
        _CACHED_OVERLAY = (watermark, overlay)
        return overlay

    if session.in_transaction():
        return await _resolve()
    async with session.begin():
        return await _resolve()
