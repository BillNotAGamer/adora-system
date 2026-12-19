"""Customer reference drafts in the existing owner-bound AtelierSession store.

Versioned preferences hold only request, source IDs and generation metadata. No
operational itinerary, price, imported Catalog place or new identity store.
"""

import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models.atelier import AtelierSession
from app.infrastructure.database import get_session
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.demo_planning.router import get_knowledge
from app.modules.demo_planning.schemas import (
    DemoDTO,
    ReferenceProposal,
    ReferenceRequest,
    ReferenceResult,
)
from app.modules.demo_planning.service import PreviewError, candidates, plan, validate_proposal
from app.modules.demo_planning.smart_schemas import SmartRequest
from app.modules.identity.dependencies import CurrentPrincipal, get_verified_principal

CONTRACT = "demo02-reference-journey-v1"
router = APIRouter(
    prefix="/reference-journeys",
    tags=["reference-journeys"],
    dependencies=[Depends(local_customer_target)],
)


class SaveJourney(DemoDTO):
    composition: SmartRequest | None = None
    title: str = Field(min_length=1, max_length=120)
    request: ReferenceRequest
    proposal: ReferenceProposal
    mode: Literal["deterministic-preview", "live-ai"]
    manifest_sha256: str
    receipt: str = Field(max_length=200)
    confirm_attach: Literal[True]
    revision: int = Field(default=0, ge=0)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Title required")
        return value.strip()


class JourneyView(DemoDTO):
    id: UUID
    title: str
    revision: int
    created_at: datetime
    updated_at: datetime
    retention_until: datetime
    source_status: Literal["available", "stale_or_unavailable"]
    request: ReferenceRequest
    mode: Literal["deterministic-preview", "live-ai"]
    manifest_sha256: str
    contract: Literal["demo02-reference-journey-v1"] = "demo02-reference-journey-v1"
    result: ReferenceResult | None
    # The editable draft this was saved from, while that draft still exists.
    source_conversation_id: UUID | None = None


def proposal_from(result: ReferenceResult) -> ReferenceProposal:
    return ReferenceProposal.model_validate(
        {
            "stops": [
                {"reference_id": visit.place.id, "day": day.day}
                for day in result.days
                for visit in day.visits
            ]
        }
    )


def signature(
    request: ReferenceRequest,
    proposal: ReferenceProposal,
    mode: str,
    manifest: str,
    expires: int,
    composition: SmartRequest | None = None,
) -> str:
    signed_fields: list[object] = [
        CONTRACT,
        request.model_dump(),
        proposal.model_dump(),
        mode,
        manifest,
        expires,
    ]
    if composition is not None:
        signed_fields.append(composition.model_dump())
    body = json.dumps(
        signed_fields,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()
    key = get_settings().jwt_signing_key.get_secret_value().encode()
    return hmac.new(key, b"reference-generation-v1:" + body, hashlib.sha256).hexdigest()


def receipt(result: ReferenceResult) -> str:
    expires = int(time.time()) + 3600
    digest = signature(
        result.request,
        proposal_from(result),
        result.mode,
        result.manifest_sha256,
        expires,
        result.composition.request if result.composition else None,
    )
    return f"{expires}.{digest}"


def validate_save(body: SaveJourney, knowledge: Knowledge) -> None:
    try:
        expiry_text, digest = body.receipt.split(".")
        expires = int(expiry_text)
        if not int(time.time()) < expires <= int(time.time()) + 3600:
            raise ValueError
        expected = signature(
            body.request, body.proposal, body.mode, body.manifest_sha256, expires, body.composition
        )
        if (
            not hmac.compare_digest(digest, expected)
            or body.manifest_sha256 != knowledge.manifest_sha256
        ):
            raise ValueError
        validate_proposal(body.proposal, candidates(knowledge, body.request), body.request)
        if (
            not body.proposal.stops
            or body.request.require_verified_access
            or body.request.require_verified_budget
        ):
            raise ValueError
    except (ValueError, PreviewError):
        raise HTTPException(422, "Regenerate a valid grounded preview before saving") from None


def document(body: SaveJourney, revision: int) -> dict[str, object]:
    return {
        "contract": CONTRACT,
        "title": body.title.strip(),
        "revision": revision,
        "request": body.request.model_dump(),
        "proposal": body.proposal.model_dump(),
        "mode": body.mode,
        "manifest_sha256": body.manifest_sha256,
    }


def snapshot_document(
    result: ReferenceResult, title: str, revision: int, knowledge: Knowledge
) -> dict[str, object]:
    """Document for an itinerary ADORA itself holds, exactly as the traveler saw it.

    The receipt only proves that a browser sent back an untouched preview. This composition never
    left the server, so an expired receipt does not matter; the catalogue it was built from does.
    """
    if result.manifest_sha256 != knowledge.manifest_sha256:
        raise HTTPException(
            409,
            "Danh mục điểm tham quan đã được cập nhật sau khi bạn tạo lịch trình này. "
            "Hãy cập nhật lịch trình theo danh mục mới rồi lưu lại.",
        )
    proposal = proposal_from(result)
    try:
        validate_proposal(proposal, candidates(knowledge, result.request), result.request)
    except (ValueError, PreviewError):
        raise HTTPException(
            422,
            "Lịch trình này không còn khớp dữ liệu ADORA. Hãy chỉnh lại lịch trình rồi lưu.",
        ) from None
    return {
        "contract": CONTRACT,
        "title": title.strip(),
        "revision": revision,
        "request": result.request.model_dump(),
        "proposal": proposal.model_dump(),
        "mode": result.mode,
        "manifest_sha256": result.manifest_sha256,
        "composition_snapshot": result.model_dump(mode="json", exclude={"generation_receipt"}),
    }


async def full_document(
    body: SaveJourney, revision: int, knowledge: Knowledge
) -> dict[str, object]:
    data = document(body, revision)
    if body.composition is not None:
        from app.modules.demo_planning.smart import compose

        result = await compose(body.composition, knowledge, body.proposal)
        if result.status == "unsupported" or result.request != body.request:
            raise HTTPException(422, "Composition does not match saved references")
        data["composition_snapshot"] = result.model_dump(mode="json")
    return data


async def owned(session: AsyncSession, identifier: UUID, owner: UUID) -> AtelierSession:
    row = await session.scalar(
        select(AtelierSession)
        .where(
            AtelierSession.id == identifier,
            AtelierSession.user_id == owner,
            AtelierSession.preferences["contract"].astext == CONTRACT,
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Journey unavailable")
    return row


async def view(row: AtelierSession, knowledge: Knowledge | None) -> JourneyView:
    data = row.preferences
    request = ReferenceRequest.model_validate(data["request"])
    snapshot = (
        ReferenceResult.model_validate(data["composition_snapshot"])
        if data.get("composition_snapshot")
        else None
    )
    if snapshot is not None:
        snapshot.generation_receipt = None
    # What the traveler saved stays readable after the catalogue moves on; it only stops being
    # something new orders or edits can start from, so it carries no receipt.
    result = snapshot
    current = False
    if knowledge is not None and data["manifest_sha256"] == knowledge.manifest_sha256:
        try:
            if snapshot is not None:
                validate_proposal(proposal_from(snapshot), candidates(knowledge, request), request)
            else:
                # Rehydrate pinned source; these records contain IDs, never bulk place objects.
                proposal = ReferenceProposal.model_validate(data["proposal"])
                result = await plan(knowledge, request, authored_proposal=proposal)
            current = True
        except (ValueError, PreviewError):
            result = snapshot
    if result is not None and current:
        result.mode = data["mode"]
        result.provider_status = "saved-generation-no-new-inference"
        if result.mode == "live-ai" and result.warnings:
            result.warnings[0] = result.warnings[0].replace(
                "deterministic preview, not live AI", "previous AI reference proposal"
            )
        result.generation_receipt = receipt(result)
    return JourneyView(
        id=row.id,
        title=data["title"],
        revision=data["revision"],
        created_at=row.created_at,
        updated_at=row.updated_at,
        retention_until=row.expires_at,
        source_status="available" if current else "stale_or_unavailable",
        request=request,
        mode=data["mode"],
        manifest_sha256=data["manifest_sha256"],
        result=result,
    )


def available_knowledge() -> Knowledge | None:
    try:
        return get_knowledge()
    except HTTPException:
        return None


Principal = Annotated[CurrentPrincipal, Depends(get_verified_principal)]
Session = Annotated[AsyncSession, Depends(get_session)]
OptionalKnowledge = Annotated[Knowledge | None, Depends(available_knowledge)]


@router.post("", response_model=JourneyView, status_code=201)
async def create(
    body: SaveJourney,
    principal: Principal,
    session: Session,
    knowledge: Annotated[Knowledge, Depends(get_knowledge)],
) -> JourneyView:
    validate_save(body, knowledge)
    now = datetime.now(UTC)
    async with session.begin():
        row = AtelierSession(
            user_id=principal.user.id,
            phase="reveal",
            preferences=await full_document(body, 1, knowledge),
            updated_at=now,
            expires_at=now + timedelta(days=365),
        )
        session.add(row)
        await session.flush()
    return await view(row, knowledge)


@router.get("", response_model=list[JourneyView])
async def listing(
    principal: Principal, session: Session, knowledge: OptionalKnowledge
) -> list[JourneyView]:
    async with session.begin():
        rows = (
            await session.scalars(
                select(AtelierSession)
                .where(
                    AtelierSession.user_id == principal.user.id,
                    AtelierSession.preferences["contract"].astext == CONTRACT,
                )
                .order_by(AtelierSession.updated_at.desc(), AtelierSession.id)
                .limit(50)
            )
        ).all()
    return [await view(row, knowledge) for row in rows]


@router.get("/{identifier}", response_model=JourneyView)
async def read(
    identifier: UUID, principal: Principal, session: Session, knowledge: OptionalKnowledge
) -> JourneyView:
    async with session.begin():
        row = await owned(session, identifier, principal.user.id)
        source = row.preferences.get("source_conversation_id")
        if source is not None:
            source = await session.scalar(
                select(AtelierSession.id).where(
                    AtelierSession.id == UUID(source),
                    AtelierSession.user_id == principal.user.id,
                    AtelierSession.expires_at > datetime.now(UTC),
                )
            )
    result = await view(row, knowledge)
    result.source_conversation_id = source
    return result


@router.put("/{identifier}", response_model=JourneyView)
async def update(
    identifier: UUID,
    body: SaveJourney,
    principal: Principal,
    session: Session,
    knowledge: Annotated[Knowledge, Depends(get_knowledge)],
) -> JourneyView:
    # Resolve ownership first; another account gets the same 404 for all mutations.
    async with session.begin():
        row = await owned(session, identifier, principal.user.id)
        if body.revision != row.preferences["revision"]:
            raise HTTPException(409, "Journey changed; reopen before saving")
        validate_save(body, knowledge)
        row.preferences = await full_document(body, body.revision + 1, knowledge)
        row.updated_at = datetime.now(UTC)
    return await view(row, knowledge)


@router.delete("/{identifier}", status_code=204)
async def remove(identifier: UUID, principal: Principal, session: Session) -> None:
    async with session.begin():
        row = await owned(session, identifier, principal.user.id)
        from app.domain.models import ServiceOrder

        if await session.scalar(select(ServiceOrder.id).where(ServiceOrder.journey_id == row.id)):
            raise HTTPException(409, "A journey referenced by an order must remain available")
        await session.delete(row)
