"""Future bounded Overture sampling; exact taxonomy instead of substring false positives."""

import math
from collections.abc import Iterable

TAXA = {
    "hotel": ("hotel", "hostel", "guest_house", "resort", "lodging", "motel", "bed_and_breakfast"),
    "attraction": (
        "attraction",
        "tourist_attraction",
        "museum",
        "history_museum",
        "historic_site",
        "landmark",
        "monument",
        "temple",
        "buddhist_temple",
        "pagoda",
        "park",
        "garden",
        "botanical_garden",
        "beach",
        "viewpoint",
        "theme_park",
        "amusement_park",
        "zoo",
        "nature_reserve",
        "national_park",
        "cultural_center",
    ),
    "transport_hub": (
        "airport",
        "international_airport",
        "regional_airport",
        "aerodrome",
        "bus_station",
        "bus_terminal",
        "train_station",
        "railway_station",
        "station",
        "railroad_station",
        "ferry_terminal",
        "transport_hub",
        "metro_station",
        "subway_station",
    ),
}


def overture_query(bbox: list[float]) -> str:
    if len(bbox) != 4 or not all(math.isfinite(v) for v in bbox):
        raise ValueError("Finite rectangle required")
    x1, y1, x2, y2 = bbox
    if not -180 <= x1 < x2 <= 180 or not -90 <= y1 < y2 <= 90:
        raise ValueError("Invalid WGS84 rectangle")

    def quoted(values: Iterable[str]) -> str:
        return ",".join("'" + v + "'" for v in values)

    branches = " ".join(
        f"WHEN taxonomy.primary IN ({quoted(values)}) THEN '{kind}'"
        for kind, values in TAXA.items()
    )
    accepted = quoted(sorted({v for values in TAXA.values() for v in values}))
    # Bbox coordinates only select a stratum. The adapter still decodes the actual WKB point.
    return f"""SELECT id, version, filename, to_json(names) AS names,
        to_json(taxonomy) AS taxonomy, basic_category, confidence, operating_status,
        to_json(sources) AS sources, to_json(addresses) AS addresses,
        bbox.xmin AS longitude, bbox.ymin AS latitude, hex(geometry) AS geometry_hex,
        least(3,greatest(0,floor((bbox.xmin-{x1})/({x2}-{x1})*4))) AS sample_x,
        least(3,greatest(0,floor((bbox.ymin-{y1})/({y2}-{y1})*4))) AS sample_y,
        CASE {branches} END AS sample_type
        FROM read_parquet(?, union_by_name=true, filename=true)
        WHERE bbox.xmin BETWEEN ? AND ? AND bbox.ymin BETWEEN ? AND ?
        AND taxonomy.primary IN ({accepted})
        QUALIFY row_number() OVER (
            PARTITION BY sample_x,sample_y,sample_type ORDER BY sha256(id),id
        ) <= 8"""
