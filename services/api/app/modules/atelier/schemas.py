"""Internal and HTTP contracts. Models cannot supply prices or authoritative facts."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.atelier.pricing import PriceResult, Tier
from app.modules.atelier.validator import Stop, ValidationResult


class DTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Preferences(DTO):
    destination_id: UUID | None = None
    days: int | None = Field(default=None, ge=1, le=7)
    travelers: int | None = Field(default=None, ge=1, le=12)
    start_date: date | None = None
    budget_vnd: int | None = Field(default=None, ge=0, le=10**15)
    tier: Tier | None = None
    pace: Literal["slow", "balanced", "active"] | None = None
    require_accessible: bool | None = None
    intention: str | None = Field(default=None, max_length=200)
    companions: str | None = Field(default=None, max_length=100)


class Turn(DTO):
    expected_version: int = Field(ge=0)
    idempotency_key: str = Field(min_length=8, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    text: str = Field(default="", max_length=1000)
    confirmed: Preferences = Field(default_factory=Preferences)


class Extraction(DTO):
    inferred: Preferences


class ModelPlan(DTO):
    # No destination, user identity, monetary values, provenance or routing assertions.
    stops: list[Stop] = Field(min_length=1, max_length=49)


class Message(DTO):
    seq_no: int
    role: str
    content: str


class Journey(DTO):
    revision_no: int
    stops: list[Stop]
    cost: PriceResult
    validation: ValidationResult
    change_summary: str


class SessionView(DTO):
    session_id: UUID
    version: int
    expires_at: datetime
    confirmed: Preferences
    inferred: Preferences
    missing: list[str]
    next_question: str | None = None
    messages: list[Message]
    journey: Journey | None = None
    demo_disclaimer: str = "Illustrative planning, not a booking quotation."
