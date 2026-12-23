"""Explicit new budget: <=3 synthetic intent-only calls, no retries or source transmission."""

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from time import perf_counter
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import REPOSITORY_ROOT, Settings  # noqa: E402
from app.modules.atelier.ai_provider import AIError, GeminiProvider  # noqa: E402
from app.modules.demo_planning.intent import preferences  # noqa: E402
from app.modules.demo_planning.intent_schemas import (  # noqa: E402
    OPERATION,
    IntentInterpretation,
    IntentRecommendation,
    IntentTransfer,
)
from app.modules.demo_planning.knowledge import load  # noqa: E402
from app.modules.demo_planning.smart import compose, recommendations  # noqa: E402
from app.modules.demo_planning.smart_schemas import SmartRequest  # noqa: E402


def create_ledger(path: Path, model: str) -> None:
    if path.is_relative_to(REPOSITORY_ROOT) or not path.parent.is_dir():
        raise ValueError("Existing external evidence directory required")
    with path.open("x", encoding="utf-8") as output:
        json.dump(
            {
                "contract": OPERATION,
                "maximum_calls": 3,
                "model": model,
                "owner_scope": "BACKEND DEMO FINALIZATION synthetic preferences only",
                "calls": [],
            },
            output,
        )
        output.flush()
        os.fsync(output.fileno())


async def run(path: Path, workspace: Path) -> None:
    settings = Settings()
    if not settings.gemini_api_key or not settings.gemini_fast_model:
        raise ValueError("Existing development credential/model required")
    create_ledger(path, settings.gemini_fast_model)
    logging.disable(logging.CRITICAL)
    scoped = settings.model_copy(
        update={
            "environment": "test",
            "gemini_enabled": True,
            "intent_ai_enabled": True,
            "intent_ai_ledger": path,
        }
    )
    provider = GeminiProvider(scoped)
    knowledge = load(workspace)
    results: list[dict[str, Any]] = []
    cases = [
        ("hanoi", "osm:way/340128580", ["culture"], "balanced"),
        ("dalat", "osm:node/11598941137", ["nature", "relaxation"], "slow"),
        ("danang-hoian", "osm:way/302872188", ["discovery", "culture"], "balanced"),
    ]
    for cluster, identity, interests, pace in cases:
        survey = SmartRequest.model_validate(
            {
                "destination_id": identity,
                "start_date": "2026-12-10",
                "intents": interests,
                "pace": pace,
            }
        )
        body = IntentRecommendation(survey=survey, consent=True)
        payload = IntentTransfer(preferences=preferences(body), consent=True, synthetic_only=True)
        started = perf_counter()
        result: dict[str, Any] = {"profile": cluster, "model": scoped.gemini_fast_model}
        try:
            response, usage = await provider.request(OPERATION, payload.model_dump(mode="json"))
            interpreted = IntentInterpretation.model_validate_json(response.model_dump_json())
            if interpreted.pace != survey.pace:
                raise AIError("intent_constraint_conflict", usage.http_status)
            effective = survey.model_copy(
                update={"intents": [i.intent for i in interpreted.ranked]}
            )
            ranked = recommendations(
                effective, knowledge, weights={i.intent: i.weight for i in interpreted.ranked}
            )
            trip = await compose(effective, knowledge)
            result.update(
                status="validated",
                http_status=usage.http_status,
                structured_output_valid=True,
                internal_valid=True,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                interpreted=interpreted.model_dump(),
                backend_recommendation_count=len(ranked["ranked"]),
                grounded_stops=sum(len(d.visits) for d in trip.days),
                trip_status=trip.status,
                effective_intents=effective.intents,
                payload_fields=list(type(payload.preferences).model_fields),
            )
        except AIError as error:
            result.update(
                status="failed",
                category=error.code,
                http_status=error.http_status,
                stage=error.stage,
                structured_output_valid=False,
            )
        except Exception as error:
            result.update(
                status="failed", category="local_validation", exception_type=type(error).__name__
            )
        result["elapsed_ms"] = int((perf_counter() - started) * 1000)
        results.append(result)
        await asyncio.to_thread(persist_results, path, results)
        print(json.dumps(result))


def persist_results(path: Path, results: list[dict[str, Any]]) -> None:
    with Path(str(path) + ".results.json").open("w", encoding="utf-8") as output:
        json.dump(results, output, indent=2)
        output.flush()
        os.fsync(output.fileno())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve-three-synthetic-calls", action="store_true")
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    if not args.approve_three_synthetic_calls:
        parser.error("Explicit bounded synthetic-call authorization required")
    asyncio.run(run(args.ledger.resolve(), args.workspace.resolve()))


if __name__ == "__main__":
    main()
