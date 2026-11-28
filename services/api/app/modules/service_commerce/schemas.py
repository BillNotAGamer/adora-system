from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.modules.demo_planning.schemas import DemoDTO


class DemoCatalog(DemoDTO):
    contract: Literal["adora-demo-service-catalog-v1"]
    sku: Literal["ADORA-PLANNING-DEMO"]
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=600)
    category: Literal["adora_owned_planning"]
    demo_only: Literal[True]
    currency: Literal["VND"]
    amount_vnd: int = Field(ge=1, le=10**12)
    price_version: str = Field(min_length=1, max_length=60)
    available: Literal[True]
    exclusions: str = Field(min_length=1, max_length=1000)
    tax_status: Literal["undetermined"]


class CatalogView(DemoCatalog):
    configuration_sha256: str


class QuoteRequest(DemoDTO):
    journey_id: UUID
    sku: Literal["ADORA-PLANNING-DEMO"]

    @field_validator("journey_id", mode="before")
    @classmethod
    def parse_uuid(cls, value: object) -> object:
        return UUID(value) if isinstance(value, str) else value


class QuoteClaims(DemoDTO):
    contract: Literal["adora-demo-checkout-v1"]
    purpose: Literal["create_demo_service_order"]
    environment: Literal["local_disposable"]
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


class QuoteView(DemoDTO):
    quote: str
    claims: QuoteClaims
    service: CatalogView
    journey_title: str


class CheckoutRequest(DemoDTO):
    quote: str = Field(min_length=1, max_length=6000)
    idempotency_key: str = Field(pattern=r"^[A-Za-z0-9_-]{16,100}$")
    confirm_demo_order: Literal[True]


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
    status: Literal["pending_payment", "cancelled", "paid_demo"]
    created_at: datetime
    updated_at: datetime
    contract: Literal["adora-demo-checkout-v1"] = "adora-demo-checkout-v1"
    payment_execution_enabled: Literal[False] = False
