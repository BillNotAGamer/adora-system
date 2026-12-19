"""Live-audited travel taxonomy mapping grounded in ADORA's 170 discovery & 407 activity refs.

Every category count and coverage status is computed directly from the pinned knowledge workspace
and discovery catalog. Categories with zero verified records (such as waterfalls and camping) are
explicitly flagged as `unavailable_in_current_dataset` — never implied as available inventory.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from app.modules.demo_planning import editorial as core_editorial
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.schemas import ReferencePlace
from app.modules.demo_planning.smart import discovery as smart_discovery
from app.modules.discovery_survey.schemas import SurveyTaxonomyResponse, TaxonomyCategoryAudit

NON_THERAPEUTIC_NOTICE_VI = (
    "Thông tin cảm xúc chỉ dùng để gợi ý nhịp điệu và không gian chuyến đi phù hợp. "
    "ADORA không chẩn đoán sức khỏe tinh thần hay cam kết tác dụng trị liệu."
)

REVIEW_DATA_NOTICE_VI = (
    "Mức độ ưu tiên đánh giá cộng đồng được lưu vào hồ sơ của bạn. Hiện hệ dữ liệu ADORA "
    "chưa tích hợp điểm xếp hạng hay nhận xét du khách đã xác thực và tuyệt đối không tự tạo."
)

MOBILITY_DATA_NOTICE_VI = (
    "Tùy chọn di chuyển nhẹ nhàng giúp ADORA giảm mật độ điểm mỗi ngày và khoảng cách đi bộ "
    "ước tính; tuy nhiên điều kiện tiếp cận thực tế tại từng điểm chưa được kiểm định hiện trường."
)

EMOTIONAL_SUGGESTIONS: dict[str, list[dict[str, str]]] = {
    "mood": [
        {"code": "need_calm", "label_vi": "Cần khoảng lặng & thư thái"},
        {"code": "curious", "label_vi": "Háo hức khám phá điều mới"},
        {"code": "tired_city", "label_vi": "Muốn rời nhịp phố ồn ào"},
        {"code": "celebrate", "label_vi": "Dịp kỷ niệm cùng người thương"},
        {"code": "family_bonding", "label_vi": "Gắn kết gia đình cuối tuần"},
    ],
    "desired_outcome": [
        {"code": "recharge", "label_vi": "Nạp lại năng lượng chậm rãi"},
        {"code": "cultural_depth", "label_vi": "Hiểu sâu văn hóa & di sản"},
        {"code": "scenic_nature", "label_vi": "Chạm vào thiên nhiên thoáng đãng"},
        {"code": "fun_variety", "label_vi": "Vui chơi đa dạng, sôi nổi"},
        {"code": "local_rhythm", "label_vi": "Sống chậm theo nhịp địa phương"},
    ],
    "meaningful": [
        {"code": "unhurried_pace", "label_vi": "Không chạy show, có khoảng nghỉ"},
        {"code": "shared_memories", "label_vi": "Kỷ niệm đáng nhớ bên người đồng hành"},
        {"code": "architecture_stories", "label_vi": "Kiến trúc, bảo tàng & câu chuyện địa phương"},
        {"code": "nature_views", "label_vi": "Cảnh quan đẹp để dừng chân ngắm nhìn"},
        {"code": "transparent_budget", "label_vi": "Kế hoạch rõ ràng, kiểm soát ngân sách"},
    ],
}


@dataclass(frozen=True)
class CategorySpec:
    code: str
    label_vi: str
    description_vi: str
    mapped_intents: tuple[str, ...]
    place_taxonomies: tuple[str, ...]
    editorial_cats: tuple[str, ...]
    discovery_types: tuple[str, ...]
    cluster_affinities: tuple[str, ...]
    disclosure_vi: str


CATEGORY_SPECS: tuple[CategorySpec, ...] = (
    CategorySpec(
        code="mountains_highlands",
        label_vi="Núi & Cao nguyên",
        description_vi="Không gian cao nguyên thông xanh, điểm ngắm cảnh và địa hình núi non.",
        mapped_intents=("nature", "relaxation", "discovery"),
        place_taxonomies=("viewpoint",),
        editorial_cats=("landscape", "viewpoint", "mountain"),
        discovery_types=("PK", "MT", "viewpoint", "CAVE"),
        cluster_affinities=("dalat",),
        disclosure_vi=(
            "Có lịch trình chi tiết tại Đà Lạt và thông tin khám phá vùng núi toàn quốc."
        ),
    ),
    CategorySpec(
        code="beaches_islands",
        label_vi="Biển & Đảo",
        description_vi="Bờ biển, điểm ngắm ven biển và đảo thuộc các vùng duyên hải Việt Nam.",
        mapped_intents=("nature", "relaxation", "discovery"),
        place_taxonomies=("beach",),
        editorial_cats=("beach", "coastal"),
        discovery_types=("BCH", "ISL"),
        cluster_affinities=("danang-hoian",),
        disclosure_vi=(
            "Có lịch trình chi tiết tại cụm Đà Nẵng – Hội An; các đảo khác hiện ở mức "
            "mức khám phá, chưa có thông tin chỗ tàu hay khách sạn."
        ),
    ),
    CategorySpec(
        code="forests_parks",
        label_vi="Rừng, Công viên & Khu bảo tồn",
        description_vi="Công viên xanh, vườn cảnh quan, hồ nước và khu bảo tồn thiên nhiên.",
        mapped_intents=("nature", "relaxation"),
        place_taxonomies=("park",),
        editorial_cats=("park", "garden", "landscape", "lake"),
        discovery_types=("PRK", "RESN", "LK"),
        cluster_affinities=("dalat", "danang-hoian", "hanoi"),
        disclosure_vi=(
            "Có thông tin mảng xanh & khu bảo tồn; quy định vào cửa "
            "cần xác minh trực tiếp."
        ),
    ),
    CategorySpec(
        code="waterfalls",
        label_vi="Thác nước & Suối",
        description_vi="Thác nước tự nhiên giữa rừng thông và cao nguyên.",
        mapped_intents=("nature", "discovery"),
        place_taxonomies=("waterfall",),
        editorial_cats=("waterfall",),
        discovery_types=("FLLS",),
        cluster_affinities=("dalat",),
        disclosure_vi=(
            "Các thác nước nằm quanh Đà Lạt; "
            "lưu lượng nước theo mùa và giá vé cần kiểm tra trước khi đi."
        ),
    ),
    CategorySpec(
        code="traditional_villages",
        label_vi="Làng nghề & Làng truyền thống",
        description_vi=(
            "Làng gốm Bát Tràng, lụa Vạn Phúc, gốm Thanh Hà, mộc Kim Bồng và rau Trà Quế."
        ),
        mapped_intents=("culture", "discovery"),
        place_taxonomies=(),
        editorial_cats=("craft",),
        discovery_types=(),
        cluster_affinities=("danang-hoian", "hanoi"),
        disclosure_vi=(
            "Có các làng nghề và không gian thủ công; giờ mở cửa xưởng "
            "và lịch trải nghiệm trực tiếp cần xác nhận trước."
        ),
    ),
    CategorySpec(
        code="historical_sites",
        label_vi="Di tích lịch sử",
        description_vi="Di tích lịch sử, đài tưởng niệm và không gian ký ức đô thị.",
        mapped_intents=("culture", "discovery"),
        place_taxonomies=("historic_site", "monument", "history_museum"),
        editorial_cats=("historic_site", "history", "monument", "history_museum"),
        discovery_types=("HSTS", "MNMT"),
        cluster_affinities=("hanoi", "danang-hoian", "dalat"),
        disclosure_vi=(
            "Tập trung nhiều tại Hà Nội và Đà Nẵng – Hội An; "
            "giờ mở cửa và giá vé cần kiểm tra trước khi đi."
        ),
    ),
    CategorySpec(
        code="architecture_heritage",
        label_vi="Kiến trúc & Di sản",
        description_vi="Công trình kiến trúc tiêu biểu, chùa, đền và không gian phố di sản.",
        mapped_intents=("culture", "discovery"),
        place_taxonomies=("historic_site", "monument"),
        editorial_cats=("architecture", "historic_site", "monument"),
        discovery_types=("PGDA", "TMPL", "MNMT"),
        cluster_affinities=("hanoi", "danang-hoian", "dalat"),
        disclosure_vi=(
            "Gồm các công trình kiến trúc & di sản; giá vé vào cửa chưa được xác minh."
        ),
    ),
    CategorySpec(
        code="art_culture",
        label_vi="Nghệ thuật, Bảo tàng & Văn hóa",
        description_vi="Bảo tàng chuyên đề, không gian nghệ thuật, trưng bày và văn học.",
        mapped_intents=("culture", "discovery"),
        place_taxonomies=("museum", "history_museum"),
        editorial_cats=("museum", "art", "public-art", "literature", "performance-reference"),
        discovery_types=("MUS", "museum"),
        cluster_affinities=("hanoi", "danang-hoian", "dalat"),
        disclosure_vi=(
            "Có bảo tàng và điểm văn hóa ở cả ba khu vực; "
            "giờ mở cửa cần kiểm tra trước khi đi."
        ),
    ),
    CategorySpec(
        code="walking_streets_urban",
        label_vi="Phố đi bộ & Đô thị địa phương",
        description_vi="Không gian dạo bộ phố cổ, trục đô thị địa phương và điểm neo trung tâm.",
        mapped_intents=("discovery", "food", "culture"),
        place_taxonomies=("attraction",),
        editorial_cats=("streetscape", "attraction"),
        discovery_types=("PPLA", "PPLA2"),
        cluster_affinities=("hanoi", "danang-hoian", "dalat"),
        disclosure_vi=(
            "Có thông tin khu đô thị & phố cổ; lịch chợ đêm và quầy ẩm thực thực tế "
            "chưa có dữ liệu vận hành."
        ),
    ),
    CategorySpec(
        code="entertainment",
        label_vi="Giải trí & Công viên chủ đề",
        description_vi="Công viên giải trí, công viên chủ đề và không gian vui chơi gia đình.",
        mapped_intents=("entertainment", "family"),
        place_taxonomies=("amusement_park", "theme_park", "zoo"),
        editorial_cats=("amusement_park", "theme_park", "zoo"),
        discovery_types=(),
        cluster_affinities=("hanoi", "danang-hoian", "dalat"),
        disclosure_vi=(
            "Có công viên giải trí/chủ đề tại 3 khu vực đang hỗ trợ; lịch biểu diễn, "
            "giá vé và mức độ phù hợp trẻ nhỏ chưa được xác minh."
        ),
    ),
    CategorySpec(
        code="camping",
        label_vi="Cắm trại",
        description_vi="Khu cắm trại và lưu trú ngoài trời.",
        mapped_intents=("nature", "adventure"),
        place_taxonomies=(),
        editorial_cats=(),
        discovery_types=(),
        cluster_affinities=(),
        disclosure_vi=(
            "Chưa có điểm cắm trại xác thực trong tập dữ liệu hiện tại (0 bản ghi). "
            "ADORA không tự bịa điểm cắm trại hay điều kiện an toàn."
        ),
    ),
    CategorySpec(
        code="resort_relaxation",
        label_vi="Nghỉ dưỡng & Thư giãn",
        description_vi="Nhịp đi chậm bên hồ, đồi thông hoặc ven biển có khoảng nghỉ giữa ngày.",
        mapped_intents=("relaxation", "wellness"),
        place_taxonomies=("viewpoint", "park", "beach"),
        editorial_cats=("landscape", "lake", "garden", "park", "coastal", "beach", "viewpoint"),
        discovery_types=("LK", "BCH", "ISL", "PRK"),
        cluster_affinities=("dalat", "danang-hoian"),
        disclosure_vi=(
            "Hỗ trợ thiết kế nhịp nghỉ dưỡng nhẹ nhàng; hiện chưa có tồn kho phòng resort, "
            "spa hay giá lưu trú trực tiếp."
        ),
    ),
)

CATEGORY_BY_CODE: dict[str, CategorySpec] = {spec.code: spec for spec in CATEGORY_SPECS}

TAXONOMY_LABEL_VI: dict[str, str] = {
    "museum": "Bảo tàng",
    "history_museum": "Bảo tàng lịch sử",
    "historic_site": "Di tích lịch sử",
    "monument": "Tượng đài & Di sản",
    "viewpoint": "Điểm ngắm cảnh",
    "park": "Công viên & Vườn hoa",
    "beach": "Bãi biển",
    "theme_park": "Công viên chủ đề",
    "amusement_park": "Khu vui chơi",
    "zoo": "Vườn thú & Sinh thái",
    "attraction": "Điểm tham quan",
    "osm_explicit_tag_policy_v1": "Điểm tham quan",
}

AREA_LABEL_VI: dict[str, str] = {
    "dalat": "Đà Lạt",
    "hanoi": "Hà Nội",
    "danang": "Đà Nẵng",
    "hoian": "Hội An",
    "danang-hoian": "Đà Nẵng – Hội An",
}

_WATERFALL_NAME_TOKENS = ("thác ", "waterfall", "suối mơ")
_COASTAL_NAME_TOKENS = (
    "biển đông",
    "my khe beach",
    "biển thống nhất",
    "son tra",
    "sơn trà",
    "da nang bay",
    "bãi biển",
    "bãi tắm",
)
_COASTAL_EXCLUDE_TOKENS = ("bãi đậu xe", "bãi xe", "parking")
_VILLAGE_NAME_TOKENS = (
    "pottery village",
    "carpentry village",
    "triem tay village",
    "phuoc kieu village",
    "historical village",
    "terracotta park",
    "làng cổ tích",
    "làng đồng trụ",
    "làng trường lâm",
    "làng vân quật",
    "làng túy loan",
    "làng văn hóa",
)


def _is_verified_waterfall(place: ReferencePlace) -> bool:
    if place.category_label is not None:
        return place.category_label == "Thác nước"
    name_l = place.name.lower()
    if "hồ thác" in name_l:
        return False
    return any(tok in name_l for tok in _WATERFALL_NAME_TOKENS)


def _is_verified_coastal(place: ReferencePlace) -> bool:
    if place.cluster != "danang-hoian":
        return False
    name_l = place.name.lower()
    if any(ex in name_l for ex in _COASTAL_EXCLUDE_TOKENS):
        return False
    return place.taxonomy == "beach" or any(tok in name_l for tok in _COASTAL_NAME_TOKENS)


def _is_verified_village(place: ReferencePlace) -> bool:
    if place.category_label is not None:
        return place.category_label == "Làng nghề"
    name_l = place.name.lower()
    return place.id in {"osm:node/5513474821", "osm:node/4135863789"} or any(
        tok in name_l for tok in _VILLAGE_NAME_TOKENS
    )


def taxonomy_label_vi(place: ReferencePlace) -> str:
    """Return a clean human-readable Vietnamese category label for customer UI."""
    if place.category_label:
        return place.category_label
    if _is_verified_waterfall(place):
        return "Thác nước & Suối"
    if _is_verified_village(place):
        return "Làng nghề & Văn hóa"
    if _is_verified_coastal(place):
        return "Bãi biển & Duyên hải"
    return TAXONOMY_LABEL_VI.get(place.taxonomy, "Điểm tham quan")


def area_label_vi(area: str, cluster: str) -> str:
    """Return a practical Vietnamese location label (never raw cluster slugs)."""
    return AREA_LABEL_VI.get(area) or AREA_LABEL_VI.get(cluster) or area


def classify_place_categories(place: ReferencePlace) -> list[str]:
    """Return all audited Stage B category codes truthfully matching a verified pilot place."""
    ed_cat = core_editorial.SELECTION.get(place.id, (place.taxonomy, (), 0))[0]
    matched: list[str] = []
    for spec in CATEGORY_SPECS:
        if (
            place.taxonomy in spec.place_taxonomies
            or ed_cat in spec.editorial_cats
            or (spec.code == "waterfalls" and _is_verified_waterfall(place))
            or (spec.code == "traditional_villages" and _is_verified_village(place))
            or (
                spec.code == "mountains_highlands"
                and place.cluster == "dalat"
                and place.taxonomy in {"viewpoint", "park"}
            )
            or (
                spec.code == "beaches_islands"
                and (
                    _is_verified_coastal(place)
                    or (place.cluster == "danang-hoian" and ed_cat == "coastal")
                )
            )
        ):
            matched.append(spec.code)
    if not matched and place.taxonomy in {"attraction", "osm_explicit_tag_policy_v1"}:
        matched.append("walking_streets_urban")
    return matched


def classify_discovery_entry_categories(entry: dict[str, Any]) -> list[str]:
    """Return audited Stage B category codes matching a national discovery entry."""
    etype = str(entry.get("entity_type") or entry.get("type") or "")
    matched: list[str] = []
    for spec in CATEGORY_SPECS:
        if etype in spec.discovery_types:
            matched.append(spec.code)
    return matched


def audit_taxonomy(knowledge: Knowledge) -> SurveyTaxonomyResponse:
    """Compute real-time audited coverage across all 407 pilot activities and 170 discovery refs."""
    disc = smart_discovery(knowledge)
    entries = disc["entries"]
    places = list(knowledge.places.values())

    place_cats = {p.id: classify_place_categories(p) for p in places}
    entry_cats = {e["id"]: classify_discovery_entry_categories(e) for e in entries}

    audits: list[TaxonomyCategoryAudit] = []
    for spec in CATEGORY_SPECS:
        matched_places = [p for p in places if spec.code in place_cats[p.id]]
        matched_entries = [e for e in entries if spec.code in entry_cats[e["id"]]]
        clusters = sorted({p.cluster for p in matched_places})

        status: Literal[
            "itinerary_ready",
            "limited_editorial",
            "discovery_only",
            "unavailable_in_current_dataset",
        ]
        if len(matched_places) >= 3:
            status = "itinerary_ready"
        elif len(matched_places) > 0:
            status = "limited_editorial"
        elif len(matched_entries) > 0:
            status = "discovery_only"
        else:
            status = "unavailable_in_current_dataset"

        disclosure = spec.disclosure_vi
        if knowledge.catalog_profile == "public_unrestricted" and spec.code == "historical_sites":
            disclosure = (
                f"Hiện có {len(matched_places)} điểm di tích/bảo tàng được phép hiển thị công khai "
                "(đã loại trừ bản ghi ODbL-1.0 chờ thẩm định)."
            )

        audits.append(
            TaxonomyCategoryAudit(
                code=spec.code,
                label_vi=spec.label_vi,
                description_vi=spec.description_vi,
                coverage_status=status,
                itinerary_ready_count=len(matched_places),
                national_discovery_count=len(matched_entries),
                supported_clusters=clusters,
                disclosure_vi=disclosure,
            )
        )

    return SurveyTaxonomyResponse(
        dataset_manifest_sha256=knowledge.manifest_sha256,
        total_national_discovery_refs=len(entries),
        total_activity_refs=len(places),
        itinerary_ready_clusters=["dalat", "hanoi", "danang-hoian"],
        categories=audits,
        emotional_suggestions=EMOTIONAL_SUGGESTIONS,
        review_data_notice_vi=REVIEW_DATA_NOTICE_VI,
        mobility_data_notice_vi=MOBILITY_DATA_NOTICE_VI,
        non_therapeutic_notice_vi=NON_THERAPEUTIC_NOTICE_VI,
    )
