"""Server-priced ADORA planning labor and separately identified travel estimates."""

from typing import Any, Literal

from pydantic import Field

from app.modules.demo_planning.schemas import DemoDTO, ReferenceResult

PRICE_VERSION: Literal["adora-planning-demo-v2"] = "adora-planning-demo-v2"
Discount = Literal["group_5", "none"]


class PriceLine(DemoDTO):
    code: str
    label: str
    quantity: int
    unit_vnd: int
    total_vnd: int
    provenance: str


class QuotePricing(DemoDTO):
    travelers: int
    activity_count: int
    lines: list[PriceLine]
    discount: Discount
    grand_total: int
    estimated_travel_subtotal_vnd: int | None
    unknown_cost_categories: list[str] = Field(min_length=1)
    version: Literal["adora-planning-demo-v2"] = PRICE_VERSION


def round_basis_points(amount: int, basis_points: int) -> int:
    """Round a nonnegative VND adjustment to the nearest đồng, half up."""
    return (amount * basis_points + 5_000) // 10_000


def pricing(preferences: dict[str, Any], base_amount: int, catalog_sha: str) -> QuotePricing:
    travelers = preferences["request"]["travelers"]
    activities = len(preferences["proposal"]["stops"])
    lines = [
        PriceLine(
            code="planning",
            label="Phí lập hồ sơ hành trình ADORA",
            quantity=1,
            unit_vnd=base_amount,
            total_vnd=base_amount,
            provenance=f"catalog:{catalog_sha}",
        ),
        PriceLine(
            code="traveler_planning",
            label="Cá nhân hóa theo số khách",
            quantity=travelers - 1,
            unit_vnd=12_500,
            total_vnd=(travelers - 1) * 12_500,
            provenance=PRICE_VERSION,
        ),
        PriceLine(
            code="activity_planning",
            label="Chuẩn bị thông tin điểm tham quan",
            quantity=activities,
            unit_vnd=3_500,
            total_vnd=activities * 3_500,
            provenance=PRICE_VERSION,
        ),
    ]
    subtotal = sum(line.total_vnd for line in lines)
    discount: Discount = "group_5" if travelers >= 5 else "none"
    discount_amount = round_basis_points(subtotal, 750) if discount == "group_5" else 0
    if discount_amount:
        lines.append(
            PriceLine(
                code="group_discount",
                label="Ưu đãi nhóm từ 5 khách (7,5%)",
                quantity=1,
                unit_vnd=-discount_amount,
                total_vnd=-discount_amount,
                provenance=PRICE_VERSION,
            )
        )

    estimated = None
    unknown = ["transport", "accommodation", "activity_tickets", "meals"]
    if snapshot := preferences.get("composition_snapshot"):
        result = ReferenceResult.model_validate(snapshot)
        if result.composition:
            estimated = result.composition.estimated_transport_subtotal_vnd
            unknown = ["accommodation", "activity_tickets", "meals"]
    return QuotePricing(
        travelers=travelers,
        activity_count=activities,
        lines=lines,
        discount=discount,
        grand_total=subtotal - discount_amount,
        estimated_travel_subtotal_vnd=estimated,
        unknown_cost_categories=unknown,
    )
