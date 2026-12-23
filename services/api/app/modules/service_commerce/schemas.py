from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.modules.demo_planning.schemas import DemoDTO
from app.modules.service_commerce.controlled_payment import PaymentAccess
from app.modules.service_commerce.pricing import QuotePricing
from app.modules.service_commerce.vietqr_preview import VietQrPreview

PaymentMode = Literal["simulated", "sepay_demo", "sepay_commercial"]
VietQR_MODES = ("sepay_demo", "sepay_commercial")
OrderStatus = Literal["pending_payment", "cancelled", "paid_demo", "paid", "manual_review"]


class ServiceCatalog(DemoDTO):
    contract: Literal["adora-demo-service-catalog-v1"]
    sku: Literal["ADORA-PLANNING-DEMO"]
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=600)
    category: Literal["adora_owned_planning"]
    demo_only: bool
    currency: Literal["VND"]
    amount_vnd: int = Field(ge=1, le=10**12)
    price_version: str = Field(min_length=1, max_length=60)
    available: Literal[True]
    exclusions: str = Field(min_length=1, max_length=1000)
    tax_status: Literal["undetermined"]


class DemoCatalog(ServiceCatalog):
    demo_only: Literal[True]


class CatalogView(ServiceCatalog):
    configuration_sha256: str
    sepay_demo_available: bool = False
    commercial_payment_available: bool = False


class QuoteRequest(DemoDTO):
    journey_id: UUID
    sku: Literal["ADORA-PLANNING-DEMO"]
    payment_mode: PaymentMode = "simulated"

    @field_validator("journey_id", mode="before")
    @classmethod
    def parse_uuid(cls, value: object) -> object:
        return UUID(value) if isinstance(value, str) else value


class QuoteClaims(DemoDTO):
    contract: Literal["adora-demo-checkout-v1"]
    purpose: Literal["create_demo_service_order", "create_commercial_service_order"]
    environment: Literal["local_disposable", "commercial"]
    quote_id: UUID
    owner_id: UUID
    journey_id: UUID
    journey_revision: int = Field(ge=1)
    sku: Literal["ADORA-PLANNING-DEMO"]
    currency: Literal["VND"]
    amount_vnd: int = Field(ge=1, le=10**12)
    price_version: str
    configuration_sha256: str
    created_unix: int
    expires_unix: int
    payment_mode: PaymentMode = "simulated"
    pricing: QuotePricing | None = None
    charge_amount: int | None = Field(default=None, ge=1, le=10**12)


class QuoteView(DemoDTO):
    quote: str
    claims: QuoteClaims
    service: CatalogView
    journey_title: str
    payment_access: PaymentAccess | None = None
    vietqr_preview: VietQrPreview | None = None


class CheckoutRequest(DemoDTO):
    quote: str = Field(min_length=1, max_length=12000)
    idempotency_key: str = Field(pattern=r"^[A-Za-z0-9_-]{16,100}$")
    confirm_demo_order: Literal[True] | None = None
    confirm_order: Literal[True] | None = None
    confirm_real_transfer: bool = False


class OrderView(DemoDTO):
    id: UUID
    journey_id: UUID
    journey_revision: int
    service_sku: str
    service_snapshot: CatalogView
    amount_vnd: int
    currency: Literal["VND"]
    price_version: str
    configuration_sha256: str
    status: OrderStatus
    created_at: datetime
    updated_at: datetime
    contract: Literal["adora-demo-checkout-v1"] = "adora-demo-checkout-v1"
    payment_execution_enabled: bool = False
    payment_mode: PaymentMode = "simulated"
    grand_total: int | None = None
    charge_amount: int | None = None
    received_amount: int | None = None
    payment_expires_at: datetime | None = None
    pricing: QuotePricing | None = None
