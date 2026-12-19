"""Versioned V2-02 editorial presentation overlay for the 170-entry national discovery catalog.

IMPORTANT DATA GOVERNANCE:
- Never mutates `data/demo05/discovery.json`, `data/demo05/discovery-review.json`,
  or `services/api/app/modules/demo_planning/editorial.py`.
- Preserves exact 170/170 coverage accounting across all 34 administrative units and
  keeps every raw source name, coordinate, provenance URL, and license intact.
- Provides clean Vietnamese editorial labels, attraction vs. settlement-anchor
  classification (`44` PPLA/PPLA2 settlement anchors vs. `126` place/attraction
  references), editorial summaries grounded strictly in permitted facts, and
  stable URL slugs for `/destinations` and `/destinations/[slug]`.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from app.modules.demo_planning import editorial as core_editorial
from app.modules.demo_planning.knowledge import BATCH as PILOT_BATCH
from app.modules.demo_planning.knowledge import Knowledge

if TYPE_CHECKING:
    from app.modules.admin.runtime_catalog import PublishedRuntimeOverlay
from app.modules.demo_planning.smart import (
    CLUSTER_HUB,
)
from app.modules.demo_planning.smart import (
    discovery as smart_discovery,
)
from app.modules.demo_planning.smart import (
    transport_options as smart_transport_options,
)
from app.modules.demo_planning.smart_schemas import SmartRequest
from app.modules.discovery_survey.taxonomy import taxonomy_label_vi

OVERLAY_VERSION = "adora-v2-02-editorial-overlay-v1"

# Editorial label refinements for raw/English/administrative source names.
# Raw source name is ALWAYS retained in `source_name` for full provenance transparency.
EDITORIAL_LABEL_REFINEMENTS: dict[str, tuple[str, str]] = {
    # Mixed-language / raw OSM pilot entries
    "osm:node/4135863789": (
        "Làng tranh thêu XQ Đà Lạt",
        "Không gian nghệ thuật tranh thêu truyền thống và kiến trúc gỗ tại Đà Lạt.",
    ),
    "osm:relation/20657435": (
        "Biệt thự Hằng Nga (Ngôi nhà quái dị)",
        "Công trình kiến trúc nghệ thuật độc bản mang dấu ấn tạo hình hữu cơ tại Đà Lạt.",
    ),
    "osm:node/5513474821": (
        "Công viên Đất nung Thanh Hà",
        "Không gian trưng bày gốm và kiến trúc thu nhỏ gắn liền với làng nghề Thanh Hà, Hội An.",
    ),
    "osm:node/2810302635": (
        "Bảo tàng Binh chủng Thông tin",
        "Bảo tàng chuyên đề lịch sử kỹ thuật thông tin quân sự tại Hà Nội.",
    ),
    # Mixed-language / colonial-suffix GeoNames attraction entries
    "geonames:1569779": (
        "Đỉnh Phia Oắc (khu vực phía Nam)",
        "Đỉnh núi cao thuộc vùng Cao Bằng, hợp để khám phá thiên nhiên.",
    ),
    "geonames:11790610": (
        "Chùa Bái Đính",
        "Quần thể kiến trúc Phật giáo nổi bật tại Ninh Bình.",
    ),
    "geonames:10281266": (
        "Hang Sơn Đoòng",
        (
            "Hang động tự nhiên tại Quảng Trị/Quảng Bình; "
            "điều kiện tiếp cận cần xác minh riêng."
        ),
    ),
    "geonames:13732545": (
        "Bảo tàng Quảng Trị",
        "Bảo tàng văn hóa – lịch sử tại khu vực Quảng Trị.",
    ),
    "geonames:11790588": (
        "Chùa Thiên Mụ",
        "Di sản kiến trúc Phật giáo bên sông Hương, Huế.",
    ),
    "geonames:13732518": (
        "Bảo tàng Văn hóa Huế",
        "Nơi tìm hiểu di sản văn hóa Cố đô Huế.",
    ),
    "geonames:13732507": (
        "Bảo tàng Ninh Thuận",
        "Bảo tàng địa phương tại khu vực Khánh Hòa – Ninh Thuận.",
    ),
    # Raw English / administrative-prefix settlement anchors
    "geonames:1581298": (
        "Hải Phòng",
        "Vùng khám phá đô thị cảng và cửa ngõ duyên hải Bắc Bộ.",
    ),
    "geonames:1563704": (
        "Vùng khám phá Trùng Khánh",
        "Khu vực khám phá vùng biên giới Đông Bắc thuộc Cao Bằng.",
    ),
    "geonames:1582467": (
        "Vùng khám phá Đồng Văn",
        "Khu vực khám phá cao nguyên đá cực Bắc thuộc Tuyên Quang – Hà Giang.",
    ),
    "geonames:1567878": (
        "Vùng khám phá Sìn Hồ",
        "Khu vực khám phá cao nguyên mây núi thuộc Lai Châu.",
    ),
}

# Editorial travel-style notes per entity_type (strictly grounded in record type)
_ENTITY_TYPE_VI: dict[str, tuple[str, str]] = {
    "PPLA": (
        "Vùng khám phá trung tâm tỉnh",
        (
            "Trung tâm tỉnh, dùng để định vị khu vực khám phá; "
            "không phải một điểm tham quan đơn lẻ."
        ),
    ),
    "PPLA2": (
        "Vùng khám phá địa phương",
        (
            "Thị trấn hoặc trung tâm vùng, dùng làm mốc "
            "khi khám phá địa phương."
        ),
    ),
    "CAVE": (
        "Hang động tự nhiên",
        (
            "Cảnh quan hang động tự nhiên; cần kiểm tra "
            "điều kiện tham quan và an toàn thực tế."
        ),
    ),
    "LK": ("Hồ & mặt nước", "Cảnh quan mặt nước và thiên nhiên."),
    "HSTS": ("Di tích lịch sử", "Di tích gắn với lịch sử địa phương."),
    "MNMT": ("Công trình tưởng niệm", "Công trình tưởng niệm và di sản văn hóa."),
    "ISL": (
        "Đảo & duyên hải",
        "Đảo hoặc vùng biển; điều kiện di chuyển đường thủy cần xác nhận riêng.",
    ),
    "TMPL": ("Đền & không gian tín ngưỡng", "Kiến trúc tâm linh truyền thống."),
    "PGDA": (
        "Chùa & kiến trúc Phật giáo",
        "Kiến trúc chùa truyền thống và không gian tĩnh lặng.",
    ),
    "PRK": ("Công viên & không gian xanh", "Mảng xanh để dạo bộ và thư giãn."),
    "MUS": (
        "Bảo tàng",
        (
            "Bảo tàng văn hóa – lịch sử; giờ mở cửa và vé "
            "vào cửa cần xác nhận trực tiếp."
        ),
    ),
    "museum": (
        "Bảo tàng & di sản",
        "Điểm văn hóa có thể đưa vào lịch trình.",
    ),
    "RESN": (
        "Khu bảo tồn thiên nhiên",
        (
            "Khu bảo tồn sinh thái; quy định tham quan "
            "cần kiểm tra với đơn vị quản lý."
        ),
    ),
    "BCH": ("Bãi biển", "Cảnh quan bờ biển tự nhiên."),
    "PK": (
        "Đỉnh núi",
        (
            "Địa hình núi cao; điều kiện đường đi và "
            "thời tiết cần kiểm tra trước chuyến đi."
        ),
    ),
    "MT": ("Vùng núi", "Cảnh quan núi rừng tự nhiên."),
    "viewpoint": (
        "Cảnh quan & điểm ngắm",
        "Điểm ngắm cảnh thiên nhiên có thể đưa vào lịch trình.",
    ),
}

PILOT_CLUSTER_METADATA: dict[str, dict[str, Any]] = {
    "dalat": {
        "slug": "da-lat",
        "name": "Đà Lạt",
        "province_code": "VN68",
        "province_name": "Lâm Đồng",
        "region_label": "Cao nguyên Lâm Viên",
        "tagline": "Cao nguyên thông xanh, sương sớm và nhịp đi thong thả.",
        "story": (
            "Đà Lạt phù hợp cho những chuyến đi ưu tiên không gian yên tĩnh, "
            "cảnh quan hồ – đồi thông và lịch trình không vội vã."
        ),
        "exploration_style": (
            "Nhịp chậm đến cân bằng · 2–3 điểm/ngày, kết hợp khoảng nghỉ giữa ngày."
        ),
        "intents": ["nature", "relaxation", "culture", "discovery"],
        "hero_image": "/images/home/dalat-pine-trail.webp",
        "accommodation_area_note": core_editorial.AREAS["dalat"][1],
        "accommodation_alternatives": [
            (
                "Khu vực trung tâm quanh Hồ Xuân Hương & chợ Đà Lạt — "
                "thuận tiện di chuyển tới đa số điểm trong ngày."
            ),
            (
                "Vùng ven đồi thông hướng Hồ Tuyền Lâm — yên tĩnh hơn, "
                "cần thời gian di chuyển bằng ô tô vào trung tâm."
            ),
        ],
    },
    "hanoi": {
        "slug": "ha-noi",
        "name": "Hà Nội",
        "province_code": "VN01",
        "province_name": "Hà Nội",
        "region_label": "Đồng bằng sông Hồng",
        "tagline": "Phố cổ, kiến trúc di sản và đời sống văn hóa lâu đời.",
        "story": (
            "Hà Nội hợp để tìm hiểu lịch sử, thăm bảo tàng, "
            "ngắm kiến trúc phố cổ và cảm nhận nhịp sống đô thị."
        ),
        "exploration_style": (
            "Nhịp cân bằng · xen kẽ không gian đi bộ phố cổ và các bảo tàng di sản."
        ),
        "intents": ["culture", "discovery", "food", "relaxation"],
        # Deliberate editorial SVG composition — never mislabel another city's photo
        "hero_image": None,
        "accommodation_area_note": core_editorial.AREAS["hanoi"][1],
        "accommodation_alternatives": [
            (
                "Khu vực Phố cổ & quanh Hồ Hoàn Kiếm — thuận tiện tiếp cận "
                "các điểm kiến trúc và bảo tàng trung tâm."
            ),
            (
                "Khu vực Ba Đình / Tây Hồ — không gian thoáng và yên tĩnh hơn, "
                "di chuyển ngắn bằng xe vào trung tâm."
            ),
        ],
    },
    "danang-hoian": {
        "slug": "da-nang-hoi-an",
        "name": "Đà Nẵng – Hội An",
        "province_code": "VN48",
        "province_name": "Đà Nẵng",
        "region_label": "Duyên hải miền Trung",
        "tagline": "Biển Đà Nẵng và phố cổ Hội An, mỗi nơi một ngày riêng.",
        "story": (
            "Lịch trình Đà Nẵng – Hội An xếp riêng ngày đi biển ở Đà Nẵng "
            "và ngày thăm di sản, làng nghề ở Hội An để bạn đỡ phải đi đi về về."
        ),
        "exploration_style": (
            "Nhịp cân bằng · tách riêng ngày Đà Nẵng và ngày Hội An; ADORA báo rõ "
            "khi khung giờ chỉ đủ xếp một phần lịch."
        ),
        "intents": ["culture", "discovery", "nature", "relaxation"],
        # Deliberate editorial SVG composition — never mislabel another city's photo
        "hero_image": None,
        "accommodation_area_note": core_editorial.AREAS["danang-hoian"][1],
        "accommodation_alternatives": [
            (
                "Khu vực ven biển Đà Nẵng — thuận tiện cho ngày đến/đi qua sân bay DAD "
                "và các điểm trong thành phố."
            ),
            (
                "Cân nhắc đêm riêng tại khu vực phố cổ Hội An — giảm thời gian di chuyển "
                "khứ hồi khi khám phá Hội An."
            ),
        ],
    },
}

SLUG_TO_CLUSTER: dict[str, str] = {
    meta["slug"]: cluster for cluster, meta in PILOT_CLUSTER_METADATA.items()
}


def entry_slug(entry_id: str) -> str:
    """Stable URL-safe slug for any national catalog entry (no raw tokens)."""
    if entry_id.startswith("geonames:"):
        return f"gn-{entry_id.split(':', 1)[1]}"
    clean = re.sub(r"[^a-z0-9]+", "-", entry_id.lower()).strip("-")
    return f"ref-{clean}"


def classify_reference_kind(entry: dict[str, Any]) -> str:
    """Return 'settlement' for PPLA/PPLA2 exploration anchors, else 'attraction'."""
    etype = entry.get("entity_type")
    if etype in {"PPLA", "PPLA2"}:
        return "settlement"
    return "attraction"


def overlay_digest() -> str:
    return hashlib.sha256(
        json.dumps(
            [OVERLAY_VERSION, EDITORIAL_LABEL_REFINEMENTS, PILOT_CLUSTER_METADATA],
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()


_FileStatTuple = tuple[str, int, int, int, int]
_CACHE_LOCK = threading.RLock()
_KNOWLEDGE_CACHE: tuple[str, str, tuple[_FileStatTuple, ...], Knowledge] | None = None
_CATALOG_CACHE: tuple[str, str, str, tuple[_FileStatTuple, ...], dict[str, Any]] | None = None

_PINNED_BATCH_FILES: tuple[str, ...] = (
    "manifests/batch.json",
    "curated/entities.json",
    "curated/review-queue.json",
    "normalized/records.json",
)
_REPO_ROOT = Path(__file__).resolve().parents[5]
_DISCOVERY_FIXTURE_FILES: tuple[str, ...] = (
    "data/demo05/discovery.json",
    "data/demo05/discovery-review.json",
)


def reset_catalog_caches() -> None:
    """Clear in-process knowledge and editorial catalog caches (used by tests)."""
    global _KNOWLEDGE_CACHE, _CATALOG_CACHE
    with _CACHE_LOCK:
        _KNOWLEDGE_CACHE = None
        _CATALOG_CACHE = None


def _stat_tuple(label: str, path: Path) -> _FileStatTuple | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return (label, st.st_mtime_ns, st.st_ctime_ns, st.st_size, int(getattr(st, "st_ino", 0)))


def _knowledge_stat_fingerprint(
    workspace: Path, parent_batch_id: str | None
) -> tuple[_FileStatTuple, ...] | None:
    batch_dir = workspace / PILOT_BATCH
    entries: list[_FileStatTuple] = []
    for rel in _PINNED_BATCH_FILES:
        item = _stat_tuple(rel, batch_dir / rel)
        if item is None:
            return None
        entries.append(item)
    if parent_batch_id:
        parent_rel = f"{parent_batch_id}/manifests/batch.json"
        parent_item = _stat_tuple(parent_rel, workspace / parent_rel)
        if parent_item is None:
            return None
        entries.append(parent_item)
    return tuple(entries)


def _discovery_stat_fingerprint() -> tuple[_FileStatTuple, ...]:
    entries: list[_FileStatTuple] = []
    for rel in _DISCOVERY_FIXTURE_FILES:
        item = _stat_tuple(rel, _REPO_ROOT / rel)
        entries.append(item if item is not None else (rel, 0, 0, -1, 0))
    return tuple(entries)


def _read_parent_batch_id(workspace: Path) -> str:
    manifest_path = workspace / PILOT_BATCH / "manifests/batch.json"
    try:
        doc = json.loads(manifest_path.read_bytes())
        return str((doc.get("parent") or {}).get("id") or "")
    except (OSError, ValueError, TypeError):
        return ""


def get_cached_knowledge() -> Knowledge:
    """Return pinned Knowledge snapshot cached by workspace path and multi-file stat fingerprint.

    Tracks `(mtime_ns, ctime_ns, size, ino)` across `manifests/batch.json`, all pinned
    curated/normalized JSON files, and the parent batch manifest. Any modification,
    deletion, or atomic replacement of any underlying pinned file invalidates the cache
    immediately and delegates to fail-closed SHA-256 verification via `get_knowledge()`.
    """
    global _KNOWLEDGE_CACHE
    from app.core.config import get_settings
    from app.modules.demo_planning.router import get_knowledge

    settings = get_settings()
    workspace = settings.demo_knowledge_workspace
    if (
        workspace is None
        or not settings.demo_reference_enabled
        or settings.cloud_catalog_profile == "verified_attractions"
    ):
        return get_knowledge()
    try:
        resolved_path = workspace.resolve(strict=True)
    except OSError:
        with _CACHE_LOCK:
            _KNOWLEDGE_CACHE = None
        return get_knowledge()
    resolved = str(resolved_path)

    with _CACHE_LOCK:
        cached = _KNOWLEDGE_CACHE
        if cached is not None and cached[0] == resolved:
            current_fp = _knowledge_stat_fingerprint(resolved_path, cached[1] or None)
            if current_fp is not None and current_fp == cached[2]:
                return cached[3]
            _KNOWLEDGE_CACHE = None

    # Miss or fingerprint change: perform fail-closed SHA-256 verification.
    try:
        loaded = get_knowledge()
    except Exception:
        with _CACHE_LOCK:
            _KNOWLEDGE_CACHE = None
        raise

    parent_id = _read_parent_batch_id(resolved_path)
    fresh_fp = _knowledge_stat_fingerprint(resolved_path, parent_id or None)
    if fresh_fp is not None:
        with _CACHE_LOCK:
            _KNOWLEDGE_CACHE = (resolved, parent_id, fresh_fp, loaded)
    return loaded


def build_editorial_catalog(
    knowledge: Knowledge,
    *,
    overlay: PublishedRuntimeOverlay | None = None,
) -> dict[str, Any]:
    """Build enriched customer-facing catalog preserving exact 170/170 & 34-province accounting."""
    global _CATALOG_CACHE
    wm_key = (
        f"{overlay.watermark}:{overlay.publication_version}:{overlay.publication_sha256}"
        if overlay is not None
        else "none"
    )
    disc_fp = _discovery_stat_fingerprint()
    with _CACHE_LOCK:
        if (
            _CATALOG_CACHE is not None
            and _CATALOG_CACHE[0] == knowledge.manifest_sha256
            and _CATALOG_CACHE[1] == knowledge.catalog_profile
            and _CATALOG_CACHE[2] == wm_key
            and _CATALOG_CACHE[3] == disc_fp
        ):
            return _CATALOG_CACHE[4]

    raw = smart_discovery(knowledge)
    province_map = {p["code"]: p["name"] for p in raw["provinces"]}
    cms_entries = overlay.entries_by_source_id if overlay else {}
    cms_clusters = overlay.clusters_by_key if overlay else {}
    cms_media = overlay.media_by_slug if overlay else {}
    cms_activity_media = overlay.media_by_activity if overlay else {}
    cms_accom = overlay.accommodation_by_cluster if overlay else {}
    cms_transport = overlay.transport_by_route if overlay else {}

    enriched_entries: list[dict[str, Any]] = []
    settlement_count = 0
    attraction_count = 0
    refined_count = 0

    for entry in raw["entries"]:
        eid = entry["id"]
        ref_kind = classify_reference_kind(entry)
        if ref_kind == "settlement":
            settlement_count += 1
        else:
            attraction_count += 1

        etype = str(entry.get("entity_type") or entry.get("type") or "discovery")
        type_label_vi, default_summary = _ENTITY_TYPE_VI.get(
            etype,
            (
                "Địa danh",
                "Địa danh trong danh mục khám phá của ADORA.",
            ),
        )
        # Reviewed attractions bring their own category and description.
        type_label_vi = entry.get("type_label_vi") or type_label_vi
        default_summary = entry.get("editorial_summary") or default_summary

        cms_ov = cms_entries.get(eid)
        refined = EDITORIAL_LABEL_REFINEMENTS.get(eid)
        if cms_ov is not None:
            display_name = str(cms_ov.get("display_name") or entry["name"])
            editorial_summary = str(cms_ov.get("editorial_summary") or default_summary)
            refined_count += 1
        elif refined:
            display_name, editorial_summary = refined
            refined_count += 1
        else:
            display_name = entry["name"]
            editorial_summary = default_summary

        is_pilot = entry["cluster"] in PILOT_CLUSTER_METADATA
        slug_val = entry_slug(eid)
        cluster_slug = PILOT_CLUSTER_METADATA[entry["cluster"]]["slug"] if is_pilot else slug_val
        p_code = entry["province_code"]
        p_name = entry.get("province_name") or province_map.get(p_code, p_code)
        cms_intents = cms_ov.get("intent_tags") if isinstance(cms_ov, dict) else None
        intent_tags = (
            list(cms_intents)
            if isinstance(cms_intents, list) and cms_intents
            else list(entry.get("intent_tags") or [])
        )
        media_list = cms_media.get(slug_val) or cms_activity_media.get(eid) or []

        enriched_entries.append(
            {
                "id": eid,
                "slug": slug_val,
                "cluster_slug": cluster_slug,
                "display_name": display_name,
                "source_name": entry["name"],
                "label_refined": refined is not None or cms_ov is not None,
                "cms_published": cms_ov is not None,
                "province_code": p_code,
                "province_name": p_name,
                "cluster": entry["cluster"],
                "reference_kind": ref_kind,
                "entity_type": etype,
                "type_label_vi": type_label_vi,
                "planning_eligible": is_pilot,
                "intent_tags": intent_tags,
                "editorial_summary": editorial_summary,
                "hero_image": media_list[0]["hero_url"] if media_list else None,
                "card_image": media_list[0]["card_url"] if media_list else None,
                "media_alt_text": media_list[0]["alt_text"] if media_list else None,
                "media_attribution": media_list[0]["attribution_text"] if media_list else None,
                "latitude": float(entry["latitude"]),
                "longitude": float(entry["longitude"]),
                "quality": entry.get("quality", "R1"),
                "licenses": list(entry.get("licenses") or []),
                "source_url": entry.get("source_url"),
                "uncertainty": entry.get("uncertainty")
                or (
                    "ADORA mới có thông tin vị trí; giờ mở cửa, vé và tình trạng "
                    "tiếp cận cần xác nhận trực tiếp."
                ),
            }
        )

    # Build featured 3 pilot collections with real eligible counts & modeled transport
    featured_clusters: list[dict[str, Any]] = []
    for cluster_key, meta in PILOT_CLUSTER_METADATA.items():
        c_ov = cms_clusters.get(cluster_key) or {}
        eligible_places = [p for p in knowledge.places.values() if p.cluster == cluster_key]
        sample_origin: Literal["SGN", "HAN", "DAD"] = "SGN"
        sample_dest_id = (
            eligible_places[0].id if eligible_places else core_editorial.AREAS[cluster_key][0]
        )
        sample_req = SmartRequest(
            destination_id=sample_dest_id,
            origin=sample_origin,
            start_date="2026-12-14",
            days=3,
            intents=meta["intents"][:2],
            budget="balanced",
            pace="balanced",
            travelers=2,
        )
        t_opts = smart_transport_options(sample_req, CLUSTER_HUB[cluster_key])
        cms_t = cms_transport.get((sample_origin, cluster_key), [])
        all_fares = [o.illustrative_fare_vnd for o in t_opts] + [
            int(t["illustrative_fare_vnd"]) for t in cms_t
        ]
        all_mins = [o.estimated_door_to_door_minutes for o in t_opts] + [
            int(t["estimated_door_to_door_minutes"]) for t in cms_t
        ]
        all_modes = {o.mode for o in t_opts} | {str(t["mode"]) for t in cms_t}
        cluster_media = cms_media.get(meta["slug"], [])
        cluster_accom = cms_accom.get(cluster_key, [])
        accom_note = (
            f"{cluster_accom[0]['area_name']} — {cluster_accom[0]['editorial_rationale']}"
            if cluster_accom
            else meta["accommodation_area_note"]
        )
        featured_clusters.append(
            {
                "cluster": cluster_key,
                "slug": meta["slug"],
                "name": str(c_ov.get("display_name") or meta["name"]),
                "province_code": meta["province_code"],
                "province_name": meta["province_name"],
                "region_label": meta["region_label"],
                "tagline": str(c_ov.get("tagline") or meta["tagline"]),
                "story": str(c_ov.get("story") or c_ov.get("editorial_summary") or meta["story"]),
                "exploration_style": str(
                    c_ov.get("exploration_style") or meta["exploration_style"]
                ),
                "intents": list(c_ov.get("intent_tags") or meta["intents"]),
                "hero_image": (
                    cluster_media[0]["hero_url"] if cluster_media else meta["hero_image"]
                ),
                "card_image": (
                    cluster_media[0]["card_url"] if cluster_media else meta["hero_image"]
                ),
                "media_alt_text": cluster_media[0]["alt_text"] if cluster_media else None,
                "media_attribution": (
                    cluster_media[0]["attribution_text"] if cluster_media else None
                ),
                "planning_eligible": True,
                "eligible_activity_count": len(eligible_places),
                "accommodation_area_note": accom_note,
                "min_fare_vnd": min(all_fares, default=None),
                "min_minutes": min(all_mins, default=None),
                "transport_modes": sorted(all_modes),
            }
        )

    effective_overlay_version = (
        f"{OVERLAY_VERSION}+cms-pub-v{overlay.publication_version}"
        if overlay and overlay.publication_version is not None
        else OVERLAY_VERSION
    )

    result = {
        "overlay_version": effective_overlay_version,
        "publication_version": overlay.publication_version if overlay else None,
        "overlay_sha256": (
            overlay.publication_sha256
            if overlay and overlay.publication_sha256
            else overlay_digest()
        ),
        "source_catalog_sha256": raw["sha256"],
        "total_entries": len(enriched_entries),
        "province_count": len(raw["provinces"]),
        "planning_eligible_entries": sum(1 for e in enriched_entries if e["planning_eligible"]),
        "discovery_only_entries": sum(1 for e in enriched_entries if not e["planning_eligible"]),
        "settlement_anchor_count": settlement_count,
        "attraction_reference_count": attraction_count,
        "editorial_labels_refined_count": refined_count,
        "provinces": raw["provinces"],
        "featured_clusters": featured_clusters,
        "entries": enriched_entries,
    }
    with _CACHE_LOCK:
        _CATALOG_CACHE = (
            knowledge.manifest_sha256,
            knowledge.catalog_profile,
            wm_key,
            disc_fp,
            result,
        )
    return result


def get_destination_detail(
    knowledge: Knowledge,
    slug: str,
    *,
    overlay: PublishedRuntimeOverlay | None = None,
) -> dict[str, Any] | None:
    """Resolve editorial detail for a pilot cluster slug OR any of the 170 national entry slugs."""
    catalog = build_editorial_catalog(knowledge, overlay=overlay)
    normalized = slug.strip().lower()
    cms_clusters = overlay.clusters_by_key if overlay else {}
    cms_media = overlay.media_by_slug if overlay else {}
    cms_activity_media = overlay.media_by_activity if overlay else {}
    cms_transport_media = overlay.media_by_transport if overlay else {}
    cms_accom_media = overlay.media_by_accommodation if overlay else {}
    cms_accom = overlay.accommodation_by_cluster if overlay else {}
    cms_transport = overlay.transport_by_route if overlay else {}

    # Case 1: Pilot planning cluster (da-lat, ha-noi, da-nang-hoi-an)
    if normalized in SLUG_TO_CLUSTER:
        cluster_key = SLUG_TO_CLUSTER[normalized]
        meta = PILOT_CLUSTER_METADATA[cluster_key]
        c_ov = cms_clusters.get(cluster_key) or {}
        places = [p for p in knowledge.places.values() if p.cluster == cluster_key]
        ranked_places = sorted(
            places,
            key=lambda p: (
                -core_editorial.SELECTION.get(p.id, ("", (), 0))[2],
                0 if p.quality == "R2" else 1,
                p.name,
            ),
        )
        representative = [
            {
                "id": p.id,
                "name": EDITORIAL_LABEL_REFINEMENTS.get(p.id, (p.name, ""))[0],
                "source_name": p.name,
                "taxonomy": p.taxonomy,
                "category_label": taxonomy_label_vi(p),
                "summary": p.summary,
                "suggested_visit_minutes": p.suggested_visit_minutes,
                "source_url": p.source_url,
                "topics": list(p.topics),
                "quality": p.quality,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "licenses": list(p.licenses),
                "media": (
                    {
                        "id": cms_activity_media[p.id][0]["id"],
                        "thumbnail_url": cms_activity_media[p.id][0]["thumbnail_url"],
                        "card_url": cms_activity_media[p.id][0]["card_url"],
                        "alt_text": cms_activity_media[p.id][0]["alt_text"],
                        "caption": cms_activity_media[p.id][0]["caption"],
                        "attribution_text": cms_activity_media[p.id][0]["attribution_text"],
                        "source_url": cms_activity_media[p.id][0]["source_url"],
                        "license_url": cms_activity_media[p.id][0]["license_url"],
                    }
                    if cms_activity_media.get(p.id)
                    else None
                ),
            }
            for p in ranked_places
        ]
        transport_previews: list[dict[str, Any]] = []
        origins: tuple[Literal["SGN", "HAN", "DAD"], ...] = ("SGN", "HAN", "DAD")
        for origin in origins:
            detail_dest_id = places[0].id if places else core_editorial.AREAS[cluster_key][0]
            req = SmartRequest(
                destination_id=detail_dest_id,
                origin=origin,
                start_date="2026-12-14",
                days=3,
                intents=["culture", "nature"],
                budget="balanced",
                pace="balanced",
                travelers=2,
            )
            opts = [
                o.model_dump(mode="json")
                for o in smart_transport_options(req, CLUSTER_HUB[cluster_key])
            ]
            for extra_t in cms_transport.get((origin, cluster_key), []):
                opts.append(dict(extra_t))
            for opt in opts:
                mode_val = str(opt.get("mode") or "")
                t_key = str(opt.get("id") or "")
                t_media_list = (
                    cms_transport_media.get(t_key.split(":")[1] if t_key.startswith("cms:") else "")
                    or cms_transport_media.get(f"mode:{mode_val}")
                    or []
                )
                if t_media_list:
                    opt["illustrative_media"] = {
                        "id": t_media_list[0]["id"],
                        "thumbnail_url": t_media_list[0]["thumbnail_url"],
                        "card_url": t_media_list[0]["card_url"],
                        "alt_text": t_media_list[0]["alt_text"],
                        "caption": t_media_list[0]["caption"],
                        "attribution_text": t_media_list[0]["attribution_text"],
                        "illustrative_notice": "Ảnh minh họa cho dịch vụ di chuyển mô phỏng",
                    }
            transport_previews.append({"origin": origin, "options": opts})

        local_tr_list = cms_transport_media.get("mode:local") or []
        local_transfer_media = (
            {
                "id": local_tr_list[0]["id"],
                "thumbnail_url": local_tr_list[0]["thumbnail_url"],
                "card_url": local_tr_list[0]["card_url"],
                "alt_text": local_tr_list[0]["alt_text"],
                "caption": local_tr_list[0]["caption"],
                "attribution_text": local_tr_list[0]["attribution_text"],
                "illustrative_notice": "Ảnh minh họa cho dịch vụ di chuyển nội vùng mô phỏng",
            }
            if local_tr_list
            else None
        )

        cluster_media = cms_media.get(meta["slug"], [])
        cluster_accom = cms_accom.get(cluster_key, [])
        accom_media = (
            cms_accom_media.get(f"cluster:{cluster_key}") or cms_accom_media.get(meta["slug"]) or []
        )
        accom_note = (
            f"{cluster_accom[0]['area_name']} — {cluster_accom[0]['editorial_rationale']}"
            if cluster_accom
            else meta["accommodation_area_note"]
        )
        accom_alts = list(meta["accommodation_alternatives"])
        for extra_a in cluster_accom:
            entry_line = f"{extra_a['area_name']} — {extra_a['editorial_rationale']}"
            if entry_line not in accom_alts:
                accom_alts.insert(0, entry_line)

        return {
            "kind": "pilot_cluster",
            "slug": meta["slug"],
            "cluster": cluster_key,
            "name": str(c_ov.get("display_name") or meta["name"]),
            "source_name": meta["name"],
            "province_code": meta["province_code"],
            "province_name": meta["province_name"],
            "region_label": meta["region_label"],
            "tagline": str(c_ov.get("tagline") or meta["tagline"]),
            "story": str(c_ov.get("story") or c_ov.get("editorial_summary") or meta["story"]),
            "exploration_style": str(c_ov.get("exploration_style") or meta["exploration_style"]),
            "planning_eligible": True,
            "reference_kind": "cluster",
            "intents": list(c_ov.get("intent_tags") or meta["intents"]),
            "hero_image": cluster_media[0]["hero_url"] if cluster_media else meta["hero_image"],
            "governed_media": cluster_media,
            "eligible_activity_count": len(places),
            "representative_activities": representative,
            "accommodation_area_note": accom_note,
            "accommodation_alternatives": accom_alts,
            "accommodation_media": accom_media,
            "local_transfer_media": local_transfer_media,
            "transport_previews": transport_previews,
            "disclosures": [
                (
                    "Thời gian và chi phí di chuyển là ước tính mô phỏng, "
                    "chưa phải báo giá hay lịch chạy thực tế."
                ),
                (
                    "Giờ mở cửa, giá vé tham quan, điều kiện tiếp cận và chỗ lưu trú "
                    "cần được xác nhận trực tiếp trước chuyến đi."
                ),
                (
                    f"ADORA hiện có {len(places)} địa điểm dùng được "
                    "để lên lịch trình tại đây."
                ),
            ],
            "overlay_version": catalog["overlay_version"],
            "publication_version": catalog["publication_version"],
        }

    # Case 2: Individual national discovery entry (170 entries)
    match = next((e for e in catalog["entries"] if e["slug"] == normalized), None)
    if match is None:
        return None

    siblings = [
        {
            "slug": e["slug"],
            "display_name": e["display_name"],
            "reference_kind": e["reference_kind"],
            "type_label_vi": e["type_label_vi"],
        }
        for e in catalog["entries"]
        if e["province_code"] == match["province_code"] and e["slug"] != match["slug"]
    ][:4]
    entry_media = cms_media.get(match["slug"]) or (
        overlay.media_by_activity.get(match["id"], []) if overlay else []
    )

    return {
        "kind": "discovery_entry",
        "slug": match["slug"],
        "id": match["id"],
        "cluster": match["cluster"],
        "cluster_slug": match["cluster_slug"],
        "name": match["display_name"],
        "source_name": match["source_name"],
        "label_refined": match["label_refined"],
        "province_code": match["province_code"],
        "province_name": match["province_name"],
        "region_label": f"Tỉnh/Thành phố {match['province_name']} ({match['province_code']})",
        "tagline": match["type_label_vi"],
        "story": match["editorial_summary"],
        "exploration_style": (
            (
                "Khu vực để định hướng trước "
                "khi chọn điểm đến cụ thể."
            )
            if match["reference_kind"] == "settlement"
            else (
                "Điểm tham quan có thể đưa vào lịch trình "
                f"{PILOT_CLUSTER_METADATA[match['cluster']]['name']}."
            )
            if match["planning_eligible"]
            else (
                "Địa điểm để tham khảo, "
                "chưa hỗ trợ xếp lịch trình tự động."
            )
        ),
        "planning_eligible": match["planning_eligible"],
        "reference_kind": match["reference_kind"],
        "intents": match["intent_tags"],
        "hero_image": entry_media[0]["hero_url"] if entry_media else None,
        "governed_media": entry_media,
        "latitude": match["latitude"],
        "longitude": match["longitude"],
        "quality": match["quality"],
        "licenses": match["licenses"],
        "source_url": match["source_url"],
        "sibling_references": siblings,
        "disclosures": [
            match["uncertainty"],
            (
                "Giờ mở cửa và giá vé do nơi quản lý công bố, có thể thay đổi theo mùa."
                if match["planning_eligible"]
                else "Ngoài 3 khu vực đang hỗ trợ, ADORA chưa cung cấp lịch trình theo ngày, "
                "xếp hạng, thời tiết, giờ mở cửa hay giá vé."
            ),
        ],
        "overlay_version": catalog["overlay_version"],
        "publication_version": catalog["publication_version"],
    }
