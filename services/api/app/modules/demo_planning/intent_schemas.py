"""Least-data intent contract: no source records, identity, location or free text."""

from typing import Literal

from pydantic import Field, model_validator

from app.modules.demo_planning.smart_schemas import Intent, SmartDTO, SmartRequest

OPERATION: Literal["adora-intent-interpretation-v1"] = "adora-intent-interpretation-v1"


class IntentPreferences(SmartDTO):
    interests: list[Intent] = Field(min_length=1, max_length=5)
    days: int = Field(ge=2, le=7)
    pace: Literal["slow", "balanced", "active"]
    budget: Literal["low", "balanced", "comfortable"]
    party_size: int = Field(ge=1, le=12)

    @model_validator(mode="after")
    def unique(self) -> "IntentPreferences":
        if len(self.interests) != len(set(self.interests)):
            raise ValueError("Duplicate interests")
        return self


class IntentTransfer(SmartDTO):
    contract: Literal["adora-intent-interpretation-v1"] = OPERATION
    preferences: IntentPreferences
    consent: Literal[True]
    synthetic_only: bool = False


class IntentWeight(SmartDTO):
    intent: Intent
    weight: int = Field(ge=1, le=100)


class IntentInterpretation(SmartDTO):
    ranked: list[IntentWeight] = Field(min_length=1, max_length=5)
    pace: Literal["slow", "balanced", "active"]
    comfort: Literal["rest", "time", "cost", "balanced"]
    explanation: Literal["interest-match", "rest-priority", "time-priority", "cost-priority"]

    @model_validator(mode="after")
    def unique(self) -> "IntentInterpretation":
        if len({item.intent for item in self.ranked}) != len(self.ranked):
            raise ValueError("Duplicate interpreted intents")
        return self


class IntentRecommendation(SmartDTO):
    survey: SmartRequest
    consent: bool = False
