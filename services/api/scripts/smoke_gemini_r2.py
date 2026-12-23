"""R2-only budget: basic FAST, gated structured FAST, independent PLANNER. No retries."""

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
import httpx  # noqa: E402
from google import genai  # noqa: E402
from google.genai import errors, types  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.modules.atelier.ai_provider import GeminiProvider  # noqa: E402
from app.modules.atelier.schemas import Extraction, ModelPlan  # noqa: E402
from scripts.smoke_gemini import prepare_ledger, smoke_cases  # noqa: E402


def persist(path: Path, state: dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8") as output:
        json.dump(state, output, indent=2)
        output.flush()
        os.fsync(output.fileno())


async def basic(settings: Settings) -> dict[str, Any]:
    status: int | None = None
    stage = "request_configuration"

    async def before(request: httpx.Request) -> None:
        nonlocal stage
        stage = "transport"

    async def after(response: httpx.Response) -> None:
        nonlocal status, stage
        status = response.status_code
        stage = "http_response"

    started = perf_counter()
    result: dict[str, Any] = {}
    try:
        assert settings.gemini_api_key
        client = genai.Client(
            api_key=settings.gemini_api_key.get_secret_value(),
            http_options=types.HttpOptions(
                timeout=settings.gemini_timeout_seconds * 1000,
                retry_options=types.HttpRetryOptions(attempts=1),
                async_client_args={"event_hooks": {"request": [before], "response": [after]}},
            ),
        )
        async with client.aio as aio:
            async with asyncio.timeout(settings.gemini_timeout_seconds):
                response = await aio.models.generate_content(
                    model=settings.gemini_fast_model,
                    contents="DỮ LIỆU GIẢ LẬP: Hãy viết một câu ngắn về chuyến đi yên tĩnh.",
                    config=types.GenerateContentConfig(max_output_tokens=2048, temperature=0),
                )
        stage = "response_decoding"
        result.update(
            inference_success=bool(response.text and response.text.strip()),
            category="success" if response.text else "empty_output",
            input_tokens=response.usage_metadata.prompt_token_count
            if response.usage_metadata
            else None,
            output_tokens=response.usage_metadata.candidates_token_count
            if response.usage_metadata
            else None,
        )
    except errors.APIError as error:
        result.update(inference_success=False, category="http_rejected", sdk_status=error.code)
    except Exception as error:
        result.update(
            inference_success=False,
            category="timeout_usage_unknown"
            if isinstance(error, TimeoutError)
            else "local_or_transport_failure",
            exception_type=type(error).__name__,
        )
    result.update(
        http_status=status,
        http_transmission_established=status is not None,
        stage=stage,
        elapsed_ms=int((perf_counter() - started) * 1000),
    )
    return result


async def run(output: Path, settings: Settings) -> None:
    if (settings.gemini_fast_model, settings.gemini_planner_model) != (
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
    ):
        raise ValueError("Configured model IDs differ from R2 approval")
    if not settings.gemini_api_key:
        raise ValueError("Backend key is required")
    await asyncio.to_thread(prepare_ledger, output)
    logging.disable(logging.CRITICAL)
    scoped = settings.model_copy(
        update={
            "environment": "test",
            "gemini_enabled": True,
            "atelier_synthetic_inputs_only": True,
        }
    )
    state: dict[str, Any] = {
        "approval": "PE-02L-R2",
        "maximum_requests": 3,
        "reserved_calls": 0,
        "results": [],
    }

    async def reserve(purpose: str, model: str) -> dict[str, Any]:
        if state["reserved_calls"] >= 3:
            raise ValueError("R2 budget exhausted")
        state["reserved_calls"] += 1
        record = {"purpose": purpose, "model": model, "reserved": True, "completed": False}
        state["results"].append(record)
        await asyncio.to_thread(persist, output, state)
        return record

    first = await reserve("FAST_basic", scoped.gemini_fast_model)
    first.update(await basic(scoped), completed=True)
    await asyncio.to_thread(persist, output, state)
    print(json.dumps(first))
    provider = GeminiProvider(scoped)
    for label, operation, model, payload in smoke_cases(scoped):
        if label == "FAST" and not first.get("inference_success"):
            state["results"].append(
                {
                    "purpose": "FAST_structured",
                    "model": model,
                    "reserved": False,
                    "category": "skipped_basic_failed",
                }
            )
            await asyncio.to_thread(persist, output, state)
            continue
        record = await reserve(label + "_structured", model)
        start = perf_counter()
        try:
            result, usage = await provider.request(operation, payload)
            checks = True
            if operation == "plan":
                plan = ModelPlan.model_validate_json(result.model_dump_json())
                checks = all(str(s.place_id) in payload["candidate_ids"] for s in plan.stops)
                record["requested_day_coverage"] = {s.day for s in plan.stops} == {1, 2}
            else:
                facts = Extraction.model_validate_json(result.model_dump_json()).inferred
                record["expected_preferences_match"] = (
                    facts.days == 2 and facts.travelers == 2 and facts.budget_vnd == 4000000
                )
            record.update(
                inference_success=True,
                pydantic_valid=True,
                allowlist_valid=checks,
                http_status=usage.http_status,
                http_transmission_established=usage.http_status is not None,
                category="success" if checks else "unauthorized_ids",
                stage="pydantic_validation",
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
            )
        except Exception as error:
            status = getattr(error, "http_status", None)
            record.update(
                inference_success=False,
                pydantic_valid=None,
                http_status=status,
                http_transmission_established=status is not None,
                stage=getattr(error, "stage", "local_validation"),
                category=getattr(error, "code", "local_validation_failure"),
                exception_type=type(error).__name__,
            )
        record.update(completed=True, elapsed_ms=int((perf_counter() - start) * 1000))
        await asyncio.to_thread(persist, output, state)
        print(json.dumps(record))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve-r2", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.approve_r2 or os.getenv("ADORA_PE02L_R2") != "1" or args.output is None:
        parser.error("New R2 approval, explicit process switch and fresh external ledger required")
    asyncio.run(run(args.output.resolve(), Settings()))


if __name__ == "__main__":
    main()
