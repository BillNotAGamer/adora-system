"""Strict Pydantic contracts for ADORA V2-03 Personal Account APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.modules.service_commerce.order_state import PaymentState

ALLOWED_TRAVEL_INTERESTS = (
    "culture",
    "nature",
    "food",
    "quiet",
    "scenic",
    "heritage",
    "craft",
    "coastal",
    "coffee",
    "architecture",
)


class AccountDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TravelPreferences(AccountDTO):
    preferred_pace: Literal["slow", "balanced", "active"] | None = None
    budget_tier: Literal["low", "balanced", "comfortable"] | None = None
    interests: list[str] = Field(default_factory=list, max_length=6)
    avoid_flight: bool = False
    opt_in_concierge_defaults: bool = False

    @field_validator("interests")
    @classmethod
    def validate_interests(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            norm = item.strip().lower()
            if norm not in ALLOWED_TRAVEL_INTERESTS:
                raise ValueError(f"Unsupported travel interest: {item}")
            if norm not in cleaned:
                cleaned.append(norm)
        return cleaned


class AccountProfileView(AccountDTO):
    id: UUID
    email: EmailStr
    display_name: str
    status: str
    roles: list[str]
    email_verified: bool
    email_verified_at: datetime | None = None
    preferred_language: Literal["vi", "en"] = "vi"
    travel_preferences: TravelPreferences = Field(default_factory=TravelPreferences)
    ai_consent_default: bool = False
    created_at: datetime
    updated_at: datetime


class UpdateAccountProfileRequest(AccountDTO):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    preferred_language: Literal["vi", "en"] | None = None
    travel_preferences: TravelPreferences | None = None
    ai_consent_default: bool | None = None
    clear_travel_preferences: bool = False

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("Display name cannot be blank")
        return normalized


class ActiveSessionView(AccountDTO):
    id: UUID
    client_label: str
    created_at: datetime
    last_used_at: datetime | None = None
    expires_at: datetime
    is_current: bool = False


class ActiveSessionsResponse(AccountDTO):
    sessions: list[ActiveSessionView]
    total_active: int


class RevokeOtherSessionsResponse(AccountDTO):
    revoked_count: int
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    message: str


class AccountJourneyItem(AccountDTO):
    id: UUID
    kind: Literal["saved", "draft"]
    title: str
    destination_label: str
    cluster: str | None = None
    days: int | None = None
    stop_count: int = 0
    revision: int
    mode: str
    archived: bool = False
    archived_at: datetime | None = None
    has_orders: bool = False
    order_count: int = 0
    latest_order_id: UUID | None = None
    latest_order_status: str | None = None
    can_open_workspace: bool = False
    can_checkout: bool = False
    created_at: datetime
    updated_at: datetime
    retention_until: datetime


class AccountJourneysPage(AccountDTO):
    items: list[AccountJourneyItem]
    total: int
    limit: int
    offset: int


class RenameJourneyRequest(AccountDTO):
    title: str = Field(min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("Journey title cannot be blank")
        return normalized


class DeleteJourneyResult(AccountDTO):
    journey_id: UUID
    action: Literal["deleted", "archived"]
    message: str


class AccountConversationItem(AccountDTO):
    id: UUID
    title: str
    revision: int
    destination_name: str | None = None
    cluster: str | None = None
    days: int | None = None
    message_count: int = 0
    has_itinerary: bool = False
    mode: Literal["live-ai", "fallback"] = "fallback"
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class AccountConversationsPage(AccountDTO):
    items: list[AccountConversationItem]
    total: int
    limit: int
    offset: int


class AccountOrderItem(AccountDTO):
    id: UUID
    journey_id: UUID
    journey_title: str
    destination_label: str
    journey_revision: int
    service_sku: str
    service_name: str
    amount_vnd: int
    currency: str
    status: str
    has_travel_pack: bool = False
    payment_mode: Literal["simulated", "sepay_demo", "sepay_commercial"] = "simulated"
    charge_amount: int | None = None
    received_amount: int | None = None
    payment_state: PaymentState = "simulated"
    payment_expires_at: datetime | None = None
    transferred_amount: int = 0
    refunded_amount: int = 0
    latest_attempt_id: UUID | None = None
    latest_attempt_status: str | None = None
    receipt_available: bool = False
    created_at: datetime
    updated_at: datetime
    disclaimer: str


class AccountOrdersPage(AccountDTO):
    items: list[AccountOrderItem]
    total: int
    limit: int
    offset: int


class AccountDocumentItem(AccountDTO):
    document_type: Literal["travel_dossier", "demo_receipt", "sepay_receipt"]
    order_id: UUID
    attempt_id: UUID | None = None
    journey_id: UUID
    journey_title: str
    destination_label: str
    service_name: str
    amount_vnd: int
    issued_at: datetime
    pdf_cached: bool = False
    sha256_prefix: str | None = None
    disclaimer: str


class AccountDocumentsPage(AccountDTO):
    items: list[AccountDocumentItem]
    total: int
    limit: int
    offset: int


class AccountOverviewCounts(AccountDTO):
    saved_journeys: int
    active_drafts: int
    conversations: int
    orders: int
    paid_orders: int
    documents: int


class AccountOverviewResponse(AccountDTO):
    profile: AccountProfileView
    counts: AccountOverviewCounts
    featured_journey: AccountJourneyItem | None = None
    recent_journeys: list[AccountJourneyItem]
    recent_conversations: list[AccountConversationItem]
    recent_orders: list[AccountOrderItem]
    recent_documents: list[AccountDocumentItem]
