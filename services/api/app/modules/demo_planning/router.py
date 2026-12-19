"""Anonymous local research preview. No sessions, DB, AI clients or catalog mutation."""

from collections import Counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import get_settings
from app.modules.demo_planning.knowledge import (
    Knowledge,
    load,
    load_from_database,
    load_verified,
)
from app.modules.demo_planning.local_safety import runtime_proof
from app.modules.demo_planning.schemas import ReferenceRequest, ReferenceResult
from app.modules.demo_planning.service import PreviewError

router = APIRouter(prefix="/demo-planning", tags=["demo-planning"])
router.add_api_route("/runtime", runtime_proof, methods=["GET"], include_in_schema=False)


def get_knowledge() -> Knowledge:
    settings = get_settings()
    runtime_allowed = settings.environment in {"development", "test"} or (
        settings.cloud_runtime_enabled and settings.environment in {"staging", "production"}
    )
    if not settings.demo_reference_enabled or not runtime_allowed:
        raise HTTPException(404, detail={"code": "reference_preview_disabled"})
    if settings.cloud_catalog_profile == "verified_attractions":
        try:
            return load_verified()
        except (ValueError, OSError, KeyError, TypeError):
            raise HTTPException(
                503, detail={"code": "reference_data_integrity_unavailable"}
            ) from None
    if settings.demo_knowledge_workspace is not None:
        try:
            return load(settings.demo_knowledge_workspace)
        except (ValueError, OSError, KeyError, TypeError):
            raise HTTPException(
                503, detail={"code": "reference_data_integrity_unavailable"}
            ) from None
    if settings.cloud_runtime_enabled:
        try:
            return load_from_database(
                settings.database_url,
                catalog_profile=settings.cloud_catalog_profile,
            )
        except Exception:
            raise HTTPException(
                503, detail={"code": "reference_data_unavailable"}
            ) from None
    raise HTTPException(503, detail={"code": "reference_data_unavailable"})


@router.post("/preview", response_model=ReferenceResult)
async def preview(
    body: ReferenceRequest, knowledge: Annotated[Knowledge, Depends(get_knowledge)]
) -> ReferenceResult:
    try:
        from app.modules.demo_planning.journeys import receipt
        from app.modules.demo_planning.orchestration import generate

        result = await generate(knowledge, body)
        result.generation_receipt = receipt(result)
        return result
    except PreviewError:
        raise HTTPException(422, detail={"code": "reference_constraints_unsatisfied"}) from None


@router.get("/coverage")
def coverage(knowledge: Annotated[Knowledge, Depends(get_knowledge)]) -> dict[str, object]:
    return {
        "mode": "deterministic-preview",
        "manifest_sha256": knowledge.manifest_sha256,
        "suggestion_counts": dict(Counter(p.cluster for p in knowledge.places.values())),
        "considered": len(knowledge.decisions),
        "rejections": knowledge.rejection_counts(),
        "live_provider_enabled": False,
    }
