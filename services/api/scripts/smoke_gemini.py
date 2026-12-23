"""Opt-in provider-only synthetic smoke. No app, database or account imports.

Preparation: python scripts/smoke_gemini.py
After explicit owner approval ONLY: ADORA_PE02L_LIVE_SMOKE=1 plus
--approve-live --output <fresh external JSON path>. Exactly two calls; no retries.
"""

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
from app.modules.atelier.schemas import Extraction, ModelPlan  # noqa: E402

IDS = ["00000000-0000-0000-0000-000000000101", "00000000-0000-0000-0000-000000000102"]


def prepare_ledger(output: Path) -> None:
    if output.is_relative_to(REPOSITORY_ROOT) or output.exists():
        raise ValueError("Use a fresh result file outside the repository; never overwrite a ledger")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive ledger creation prevents accidental repeated execution against one approval run.
    with output.open("x", encoding="utf-8") as ledger:
        ledger.write('{"reserved_calls":0,"results":[]}')


def smoke_cases(settings: Settings) -> list[tuple[str, str, str, dict[str, Any]]]:
    """Fixed synthetic inputs, shared with offline serialization reconstruction."""
    return [
        (
            "FAST",
            "extract",
            settings.gemini_fast_model,
            {
                "synthetic_only": True,
                "text": "DỮ LIỆU GIẢ LẬP: Hai người lớn muốn chuyến đi yên tĩnh hai ngày, "
                "ngân sách minh họa 4.000.000 VND. Không có thông tin cá nhân.",
                "confirmed": {},
            },
        ),
        (
            "PLANNER",
            "plan",
            settings.gemini_planner_model,
            {
                "synthetic_only": True,
                "candidate_ids": IDS,
                "facts": {"days": 2, "travelers": 2, "pace": "balanced"},
                "synthetic_catalog": [
                    {"id": value, "label": "TEST ONLY fictional stop"} for value in IDS
                ],
                "instruction": "Choose only supplied IDs. One stop per day for days 1 and 2. "
                "Return stops only; no money or commercial claims.",
            },
        ),
    ]


async def run(output: Path, settings: Settings) -> None:
    await asyncio.to_thread(prepare_ledger, output)
    logging.disable(logging.CRITICAL)
    scoped = settings.model_copy(
        update={
            "environment": "test",
            "gemini_enabled": True,
            "atelier_synthetic_inputs_only": True,
        }
    )
    provider = GeminiProvider(scoped)
    results: list[dict[str, object]] = []
    for index, (label, operation, model, payload) in enumerate(smoke_cases(settings), 1):
        # Persist reservation before inference. An ambiguous failure never authorizes a retry.
        await asyncio.to_thread(
            output.write_text,
            json.dumps({"reserved_calls": index, "results": results}),
            encoding="utf-8",
        )
        started = perf_counter()
        record: dict[str, object] = {"role": label, "model": model, "request_attempted": True}
        try:
            result, usage = await provider.request(operation, payload)
            record.update(
                api_success=True,
                pydantic_valid=True,
                structured_output_valid=True,
                latency_ms=usage.latency_ms,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                category="success",
                http_status=usage.http_status,
            )
            if operation == "extract":
                parsed = Extraction.model_validate_json(result.model_dump_json())
                record["expected_preferences_match"] = (
                    parsed.inferred.days == 2
                    and parsed.inferred.travelers == 2
                    and parsed.inferred.budget_vnd == 4000000
                )
            else:
                parsed_plan = ModelPlan.model_validate_json(result.model_dump_json())
                record["candidate_ids_authorized"] = all(
                    str(s.place_id) in IDS for s in parsed_plan.stops
                )
                record["requested_day_coverage"] = {s.day for s in parsed_plan.stops} == {1, 2}
        except AIError as error:
            record.update(
                api_success=False,
                pydantic_valid=None,
                category=error.code,
                http_status=error.http_status,
                failure_stage=error.stage,
                exception_type=error.exception_type,
                input_tokens=None,
                output_tokens=None,
            )
        except Exception:
            record.update(api_success=False, category="local_smoke_validation_error")
        record["elapsed_ms"] = int((perf_counter() - started) * 1000)
        results.append(record)
        await asyncio.to_thread(
            output.write_text,
            json.dumps({"reserved_calls": index, "results": results}, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(record))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve-live", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    settings = Settings()
    if not args.approve_live:
        print(
            json.dumps(
                {
                    "live_calls": 0,
                    "key_configured": bool(settings.gemini_api_key),
                    "fast_model": settings.gemini_fast_model,
                    "planner_model": settings.gemini_planner_model,
                    "planned_calls": 2,
                    "retries": 0,
                    "output_tokens_per_call": 2048,
                    "timeout_seconds": settings.gemini_timeout_seconds,
                    "status": "approval_required",
                }
            )
        )
        return
    if os.getenv("ADORA_PE02L_LIVE_SMOKE") != "1" or args.output is None:
        parser.error("Explicit live-smoke process switch and fresh external ledger are required")
    if (
        not settings.gemini_api_key
        or not settings.gemini_fast_model
        or not settings.gemini_planner_model
    ):
        parser.error("Backend key and both configured model IDs are required")
    asyncio.run(run(args.output.resolve(), settings))


if __name__ == "__main__":
    main()
