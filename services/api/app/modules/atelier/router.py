"""Authenticated-only Atelier API; frontend integration is a separate checkpoint."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.core.config import get_settings
from app.infrastructure.database import AsyncSessionFactory
from app.modules.atelier.ai_provider import GeminiProvider
from app.modules.atelier.schemas import SessionView, Turn
from app.modules.atelier.service import AtelierService
from app.modules.identity.dependencies import CurrentPrincipal, get_verified_principal

router = APIRouter(prefix="/atelier/sessions", tags=["atelier"])
Principal = Annotated[CurrentPrincipal, Depends(get_verified_principal)]


def get_service() -> AtelierService:
    settings = get_settings()
    return AtelierService(AsyncSessionFactory, GeminiProvider(settings), settings)


Service = Annotated[AtelierService, Depends(get_service)]


@router.post("", response_model=SessionView, status_code=201)
async def start(request: Request, principal: Principal, service: Service) -> SessionView:
    return await service.start(
        principal.user.id, request.client.host if request.client else "unknown"
    )


@router.get("/{session_id}", response_model=SessionView)
async def resume(
    session_id: UUID, request: Request, principal: Principal, service: Service
) -> SessionView:
    return await service.resume(
        principal.user.id, session_id, request.client.host if request.client else "unknown"
    )


@router.post("/{session_id}/turns", response_model=SessionView)
async def turn(
    session_id: UUID, body: Turn, request: Request, principal: Principal, service: Service
) -> SessionView:
    return await service.operate(
        principal.user.id,
        session_id,
        "turns",
        body,
        request.client.host if request.client else "unknown",
    )


@router.post("/{session_id}/generate", response_model=SessionView)
async def generate(
    session_id: UUID, body: Turn, request: Request, principal: Principal, service: Service
) -> SessionView:
    return await service.operate(
        principal.user.id,
        session_id,
        "generate",
        body,
        request.client.host if request.client else "unknown",
    )


@router.post("/{session_id}/refine", response_model=SessionView)
async def refine(
    session_id: UUID, body: Turn, request: Request, principal: Principal, service: Service
) -> SessionView:
    return await service.operate(
        principal.user.id,
        session_id,
        "refine",
        body,
        request.client.host if request.client else "unknown",
    )
