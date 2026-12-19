"""Typed, versioned Dynamic Commerce Selection Contract (ADORA V2.1-03).

Strictly distinguishes:
- Estimated / simulated travel costs (intercity transport, local mobility, unverified stays/tickets)
- Chargeable ADORA planning service SKU (`ADORA-PLANNING-DEMO`, 100,000 VND simulated checkout)

Historical order snapshots and issued PDFs remain completely untouched.
No live payment gateway (VNPAY/MoMo) or real supplier ticketing is activated in V2.1-03.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

COMMERCIAL_SELECTION_CONTRACT: Literal["adora-commercial-selection-v1"] = (
    "adora-commercial-selection-v1"
)
CANONICAL_PLANNING_SKU: Literal["ADORA-PLANNING-DEMO"] = "ADORA-PLANNING-DEMO"
CANONICAL_PLANNING_FEE_VND = 100_000


class CommercialDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TravelerSelectionSpec(CommercialDTO):
    count: int = Field(ge=1, le=12)
    companions: Literal["solo", "couple", "family", "friends"] = "couple"


class TransportSelectionLine(CommercialDTO):
    category: Literal["intercity_transport", "local_transport"]
    mode: str
    label: str
    route_reference: str | None = None
    quantity: int = Field(ge=1)
    unit_label: str
    estimated_unit_vnd: int | None = Field(default=None, ge=0)
    estimated_total_vnd: int | None = Field(default=None, ge=0)
    availability_status: Literal[
        "simulated_not_bookable",
        "illustrative_estimate",
        "unknown_not_bookable",
    ]
    pricing_provenance: Literal[
        "simulated_transport_model",
        "illustrative_local_mobility",
        "unverified_unknown",
    ]
    simulation_status: Literal["simulated_only"] = "simulated_only"


class AccommodationSelectionLine(CommercialDTO):
    area_name: str
    nights: int = Field(ge=0, le=14)
    estimated_rooms: int = Field(ge=1, le=6)
    estimated_unit_vnd: int | None = None
    estimated_total_vnd: int | None = None
    availability_status: Literal["unknown_not_bookable"] = "unknown_not_bookable"
    pricing_provenance: Literal["unverified_unknown"] = "unverified_unknown"
    simulation_status: Literal["reference_only"] = "reference_only"
    note_vi: str


class ActivitySelectionLine(CommercialDTO):
    entity_id: str = Field(min_length=3, max_length=120)
    display_name: str = Field(min_length=1, max_length=240)
    day_number: int = Field(ge=1, le=7)
    quantity: int = Field(ge=1, le=12)
    estimated_visit_minutes: int = Field(ge=15, le=480)
    estimated_unit_vnd: int | None = None
    estimated_total_vnd: int | None = None
    availability_status: Literal["reference_only_unverified_price"] = (
        "reference_only_unverified_price"
    )
    pricing_provenance: Literal["source_reference_no_price"] = "source_reference_no_price"
    simulation_status: Literal["reference_only"] = "reference_only"


class ChargeableServiceLine(CommercialDTO):
    sku: Literal["ADORA-PLANNING-DEMO"] = CANONICAL_PLANNING_SKU
    name: str
    quantity: Literal[1] = 1
    service_fee_vnd: int = Field(default=CANONICAL_PLANNING_FEE_VND, ge=1)
    currency: Literal["VND"] = "VND"
    availability_status: Literal["demo_checkout_available"] = "demo_checkout_available"
    pricing_provenance: Literal["canonical_demo_catalog"] = "canonical_demo_catalog"
    simulation_status: Literal["demo_payment_only_not_real_charge"] = (
        "demo_payment_only_not_real_charge"
    )


class CommercialSelectionTotals(CommercialDTO):
    currency: Literal["VND"] = "VND"
    estimated_travel_subtotal_vnd: int = Field(ge=0)
    chargeable_service_total_vnd: int = Field(ge=0)
    unverified_cost_categories: list[str]
    disclaimer_vi: str


class CommercialSelectionContract(CommercialDTO):
    contract_version: Literal["adora-commercial-selection-v1"] = COMMERCIAL_SELECTION_CONTRACT
    destination_id: str
    destination_name: str
    duration_kind: Literal["half_day", "one_day", "multi_day"]
    duration_label_vi: str = "Nhiều ngày"
    time_budget_minutes: int | None = None
    days: int = Field(ge=1, le=7)
    travelers: TravelerSelectionSpec
    intercity_transport: TransportSelectionLine
    local_transport: TransportSelectionLine
    accommodation: AccommodationSelectionLine
    activities: list[ActivitySelectionLine]
    chargeable_service: ChargeableServiceLine
    totals: CommercialSelectionTotals


def build_commercial_selection(
    *,
    destination_id: str,
    destination_name: str,
    duration_kind: Literal["half_day", "one_day", "multi_day"],
    days: int,
    travelers: int,
    companions: Literal["solo", "couple", "family", "friends"],
    composition_dict: dict[str, Any],
) -> CommercialSelectionContract:
    """Build a typed commercial selection contract from a confirmed grounded ReferenceResult."""
    comp = composition_dict.get("composition") or composition_dict
    inbound = comp.get("inbound") or {}
    outbound = comp.get("outbound") or {}
    inbound_fare = int(inbound.get("illustrative_fare_vnd") or 0)
    outbound_fare = int(outbound.get("illustrative_fare_vnd") or 0)
    roundtrip_per_person = inbound_fare + outbound_fare
    intercity_total = roundtrip_per_person * travelers

    mode_name = str(inbound.get("mode") or outbound.get("mode") or "local")
    carrier = str(inbound.get("carrier") or outbound.get("carrier") or "")
    route_ref = f"{inbound.get('id') or 'local'} / {outbound.get('id') or 'local'}"

    intercity_line = TransportSelectionLine(
        category="intercity_transport",
        mode=mode_name,
        label=(
            f"{carrier} ({mode_name}, khứ hồi mô phỏng)"
            if carrier
            # No connection was arranged: this is not the same as a journey without one.
            else "Chưa tính di chuyển liên tỉnh (bạn tự sắp xếp)"
        ),
        route_reference=route_ref,
        quantity=travelers,
        unit_label="hành khách khứ hồi",
        estimated_unit_vnd=roundtrip_per_person,
        estimated_total_vnd=intercity_total,
        availability_status="simulated_not_bookable",
        pricing_provenance="simulated_transport_model",
    )

    req_obj = comp.get("request") or {}
    mobility_mode = str(req_obj.get("mobility") or "car")
    legs = comp.get("local_legs") or []
    legs_sum = sum(int(leg.get("illustrative_cost_vnd") or 0) for leg in legs)
    local_daily = 700_000 if mobility_mode == "car" else 1_100_000
    half_day_cap = local_daily // 2
    if duration_kind == "half_day":
        local_total = min(legs_sum, half_day_cap) if legs_sum > 0 else half_day_cap
    elif legs_sum > 0:
        local_total = legs_sum
    else:
        local_total = local_daily * days
    unit_days = 1 if duration_kind == "half_day" else max(1, days)
    unit_label = (
        "nửa ngày nội vùng (ước tính tối đa 4 giờ)"
        if duration_kind == "half_day"
        else "ngày di chuyển nội vùng (ước tính)"
    )

    local_line = TransportSelectionLine(
        category="local_transport",
        mode=mobility_mode,
        label="Xe nội vùng ước tính" if mobility_mode == "car" else "Xe minibus nhóm ước tính",
        route_reference=None,
        quantity=unit_days,
        unit_label=unit_label,
        estimated_unit_vnd=local_total // max(1, unit_days),
        estimated_total_vnd=local_total,
        availability_status="illustrative_estimate",
        pricing_provenance="illustrative_local_mobility",
    )

    accom = comp.get("accommodation") or {}
    nights = 0 if duration_kind in {"half_day", "one_day"} else max(1, days - 1)
    rooms = max(1, (travelers + 1) // 2)
    accom_line = AccommodationSelectionLine(
        area_name=str(accom.get("label") or f"Khu vực trung tâm {destination_name}"),
        nights=nights,
        estimated_rooms=rooms,
        note_vi=(
            "Chuyến đi nửa ngày không cần lưu trú qua đêm."
            if duration_kind == "half_day"
            else (
                "Chuyến đi trong ngày không cần lưu trú qua đêm."
                if nights == 0
                else "Chi phí và tình trạng phòng lưu trú thực tế chưa được xác minh."
            )
        ),
    )

    activity_lines: list[ActivitySelectionLine] = []
    for day_obj in composition_dict.get("days") or []:
        day_no = int(day_obj.get("day") or 1)
        for visit in day_obj.get("visits") or []:
            place_obj = visit.get("place") or {}
            entity_id = str(place_obj.get("id") or "")
            if not entity_id:
                continue
            activity_lines.append(
                ActivitySelectionLine(
                    entity_id=entity_id,
                    display_name=str(place_obj.get("name") or entity_id),
                    day_number=day_no,
                    quantity=travelers,
                    estimated_visit_minutes=max(
                        15, int(visit.get("estimated_visit_minutes") or 60)
                    ),
                )
            )

    chargeable = ChargeableServiceLine(
        name="Hồ sơ & kế hoạch hành trình ADORA",
        service_fee_vnd=CANONICAL_PLANNING_FEE_VND,
    )

    unverified = ["activity_tickets", "meals"]
    if nights > 0:
        unverified.insert(0, "accommodation")

    totals = CommercialSelectionTotals(
        estimated_travel_subtotal_vnd=intercity_total + local_total,
        chargeable_service_total_vnd=chargeable.service_fee_vnd,
        unverified_cost_categories=unverified,
        disclaimer_vi=(
            "Chi phí vận chuyển và di chuyển tại chỗ chỉ là ước tính mô phỏng; lưu trú, vé tham "
            "quan và ăn uống chưa có báo giá. Đơn hàng chỉ gồm phí dịch vụ lập kế hoạch "
            "ADORA (100.000\u00a0₫), không gồm chi phí chuyến đi."
        ),
    )

    duration_label_vi = (
        "Nửa ngày"
        if duration_kind == "half_day"
        else ("1 ngày" if duration_kind == "one_day" else f"{days} ngày")
    )
    time_budget_minutes = (
        240 if duration_kind == "half_day" else (480 if duration_kind == "one_day" else None)
    )

    return CommercialSelectionContract(
        destination_id=destination_id,
        destination_name=destination_name,
        duration_kind=duration_kind,
        duration_label_vi=duration_label_vi,
        time_budget_minutes=time_budget_minutes,
        days=days,
        travelers=TravelerSelectionSpec(count=travelers, companions=companions),
        intercity_transport=intercity_line,
        local_transport=local_line,
        accommodation=accom_line,
        activities=activity_lines,
        chargeable_service=chargeable,
        totals=totals,
    )
