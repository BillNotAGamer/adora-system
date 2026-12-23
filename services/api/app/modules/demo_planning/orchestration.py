"""Versioned least-data provider boundary, closed until transmission approval exists."""

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from app.core.config import Settings, get_settings
from app.modules.atelier.ai_provider import AIError, GeminiProvider, Provider
from app.modules.demo_planning.knowledge import MANIFEST_HASH, Knowledge
from app.modules.demo_planning.schemas import (
    DemoDTO,
    ReferenceProposal,
    ReferenceRequest,
    ReferenceResult,
)
from app.modules.demo_planning.service import PreviewError, candidates, plan, validate_proposal

CONTRACT = "demo02-reference-plan-v1"
FIELDS = ["id", "area", "topics", "latitude", "longitude"]
SHAREABLE_DATASETS = {"osm", "Wikidata", "Wikimedia Commons", "Overture Maps"}


class TransferCandidate(DemoDTO):
    id: str = Field(
        pattern=(
            r"^(osm:(node|way|relation)/[0-9]+|wikidata:Q[0-9]+|commons:[0-9]+"
            r"|overture:[a-f0-9-]{36})$"
        )
    )
    area: str = Field(pattern=r"^[a-z0-9-]{2,40}$")
    topics: list[Literal["culture", "nature", "discovery"]] = Field(max_length=3)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class ReferenceTransfer(DemoDTO):
    contract: Literal["demo02-reference-plan-v1"]
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    synthetic_only: Literal[False]
    days: int = Field(ge=1, le=7)
    pace: Literal["slow", "balanced", "active"]
    max_daily_geodesic_km: int = Field(ge=1, le=30)
    candidates: list[TransferCandidate] = Field(min_length=1, max_length=48)


def reserve_call(settings: Settings) -> None:
    path = settings.reference_ai_approval_file
    if path is None or not transmission_approved(settings):
        raise AIError("ai_privacy_gate")
    if path.resolve().is_relative_to(Path(__file__).resolve().parents[5]):
        raise AIError("external_call_ledger_required")
    for number in range(1, 4):
        reservation = (
            path.parent / f"reference-{settings.reference_ai_approval_sha256}-call-{number}.json"
        )
        try:
            with reservation.open("x", encoding="utf-8") as handle:
                json.dump(
                    {"purpose": CONTRACT, "reserved_unix": time.time(), "number": number}, handle
                )
                handle.flush()
                os.fsync(handle.fileno())
            return
        except FileExistsError:
            continue
        except OSError:
            raise AIError("call_ledger_unavailable") from None
    raise AIError("approved_call_budget_exhausted")


def transmission_approved(settings: Settings) -> bool:
    path = settings.reference_ai_approval_file
    if not settings.reference_ai_enabled or not path or not settings.reference_ai_approval_sha256:
        return False
    try:
        raw = path.read_bytes()
        if (
            len(raw) > 4096
            or hashlib.sha256(raw).hexdigest() != settings.reference_ai_approval_sha256
        ):
            return False
        approval = json.loads(raw)
        return bool(
            approval["contract"] == CONTRACT
            and approval["manifest_sha256"] == MANIFEST_HASH
            and approval["source"] == "osm"
            and approval["allowed_fields"] == FIELDS
            and approval["external_gemini_transmission_permitted"] is True
            and approval["max_calls"] == 3
            and approval["expires_unix"] > time.time()
        )
    except (OSError, ValueError, KeyError, TypeError):
        return False


def payload_for(knowledge: Knowledge, request: ReferenceRequest) -> dict[str, Any]:
    pool = candidates(knowledge, request)
    # Balanced round-robin over areas, never proprietary provider fields or website annotations.
    areas = sorted({p.area for p in pool.values()})
    groups = {
        area: sorted(
            (
                p
                for p in pool.values()
                if p.area == area and all(e.dataset in SHAREABLE_DATASETS for e in p.evidence)
            ),
            key=lambda p: p.id,
        )
        for area in areas
    }
    selected: list[dict[str, Any]] = []
    for i in range(48):
        for area in areas:
            if i < len(groups[area]) and len(selected) < 48:
                p = groups[area][i]
                selected.append(
                    {
                        "id": p.id,
                        "area": p.area,
                        "topics": p.topics,
                        "latitude": p.latitude,
                        "longitude": p.longitude,
                    }
                )
    return {
        "contract": CONTRACT,
        "manifest_sha256": knowledge.manifest_sha256,
        "synthetic_only": False,
        "days": request.days,
        "pace": request.pace,
        "max_daily_geodesic_km": request.max_daily_geodesic_km,
        "candidates": selected,
    }


async def generate(
    knowledge: Knowledge, request: ReferenceRequest, provider: Provider | None = None
) -> ReferenceResult:
    settings = get_settings()
    if provider is None and not transmission_approved(settings):
        result = await plan(knowledge, request)
        result.provider_status = "source-transmission-not-approved"
        return result
    if request.require_verified_access or request.require_verified_budget:
        return await plan(knowledge, request)
    payload = payload_for(knowledge, request)
    if not payload["candidates"]:
        result = await plan(knowledge, request)
        result.provider_status = "insufficient-approved-candidates"
        return result
    try:
        model, _usage = await (provider or GeminiProvider(settings)).request(
            "reference_plan_v1", payload
        )
        proposal = ReferenceProposal.model_validate_json(model.model_dump_json())
        ids = {item["id"] for item in payload["candidates"]}
        if not proposal.stops or any(s.reference_id not in ids for s in proposal.stops):
            raise PreviewError("unauthorized_candidate")
        validate_proposal(proposal, candidates(knowledge, request), request)
        result = await plan(knowledge, request, authored_proposal=proposal)
        result.mode = "live-ai"
        result.provider_status = "validated-provider-inference"
        result.warnings[0] = result.warnings[0].replace(
            "deterministic preview, not live AI", "AI reference proposal"
        )
        return result
    except (AIError, ValueError):
        result = await plan(knowledge, request)
        result.provider_status = "provider-failed-deterministic-fallback"
        result.warnings.append(
            "Provider output could not be verified; this is a deterministic preview."
        )
        return result
