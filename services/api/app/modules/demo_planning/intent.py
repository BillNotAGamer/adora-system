"""Explicit consent, durable bounded call reservation and local-only recommendation."""

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from app.core.config import REPOSITORY_ROOT, Settings
from app.modules.atelier.ai_provider import AIError, GeminiProvider, Provider
from app.modules.demo_planning.intent_schemas import (
    OPERATION,
    IntentInterpretation,
    IntentPreferences,
    IntentRecommendation,
    IntentTransfer,
    IntentWeight,
)
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.smart import recommendations


def reserve(settings: Settings, payload: dict[str, Any]) -> None:
    """One ledger, at most three calls including failures; no lock stealing or reset."""
    path = settings.intent_ai_ledger
    if path is None or path.resolve().is_relative_to(REPOSITORY_ROOT):
        raise AIError("intent_ledger_required")
    lock = Path(str(path) + ".lock")
    try:
        with lock.open("x", encoding="utf-8"):
            pass
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if (
                data["contract"] != OPERATION
                or data["maximum_calls"] != 3
                or data["model"] != settings.gemini_fast_model
                or not isinstance(data["calls"], list)
                or len(data["calls"]) >= 3
            ):
                raise ValueError("Ledger unavailable or exhausted")
            data["calls"].append(
                {
                    "reservation": len(data["calls"]) + 1,
                    "model": settings.gemini_fast_model,
                    "payload_sha256": hashlib.sha256(
                        json.dumps(payload, sort_keys=True).encode()
                    ).hexdigest(),
                    "reserved_before_call": True,
                }
            )
            pending = Path(str(path) + ".pending")
            with pending.open("x", encoding="utf-8") as output:
                output.write(json.dumps(data, indent=2))
                output.flush()
                os.fsync(output.fileno())
            os.replace(pending, path)
        finally:
            lock.unlink()
    except (OSError, ValueError, KeyError, TypeError):
        raise AIError("intent_ledger_unavailable_or_exhausted") from None


def preferences(body: IntentRecommendation) -> IntentPreferences:
    s = body.survey
    return IntentPreferences(
        interests=s.intents, days=s.days, pace=s.pace, budget=s.budget, party_size=s.travelers
    )


async def interpret(
    body: IntentRecommendation,
    settings: Settings,
    provider: Provider | None = None,
    *,
    synthetic: bool = False,
) -> tuple[IntentInterpretation, str, str]:
    p = preferences(body)
    local = IntentInterpretation(
        ranked=[IntentWeight(intent=i, weight=100 - n * 10) for n, i in enumerate(p.interests)],
        pace=p.pace,
        comfort="balanced",
        explanation="interest-match",
    )
    if not body.consent:
        return local, "deterministic-preview", "consent-not-given"
    if provider is None and not settings.intent_ai_enabled:
        return local, "deterministic-preview", "intent-provider-disabled"
    transfer = IntentTransfer(preferences=p, consent=True, synthetic_only=synthetic)
    try:
        model, _usage = await (provider or GeminiProvider(settings)).request(
            OPERATION, transfer.model_dump(mode="json")
        )
        result = IntentInterpretation.model_validate_json(model.model_dump_json())
        # Explicit survey constraints remain authoritative even if a model changes them.
        if result.pace != p.pace:
            raise AIError("intent_constraint_conflict")
        return result, "live-ai-assisted-intent", "validated-intent-only"
    except (AIError, ValueError):
        return local, "deterministic-preview", "provider-unavailable-or-invalid"


async def recommend(
    body: IntentRecommendation,
    knowledge: Knowledge,
    settings: Settings,
    provider: Provider | None = None,
) -> dict[str, Any]:
    result, mode, status = await interpret(body, settings, provider)
    effective = body.survey.model_copy(update={"intents": [i.intent for i in result.ranked]})
    return {
        "mode": mode,
        "provider_status": status,
        "interpretation": result.model_dump(),
        "effective_intents": effective.intents,
        "recommendation": recommendations(
            effective, knowledge, weights={i.intent: i.weight for i in result.ranked}
        ),
    }
