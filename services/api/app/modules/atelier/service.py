"""Explicit short transactions around external inference; no model-owned business facts."""

import asyncio
import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.domain.models import (
    AIGenerationLog,
    AtelierMessage,
    AtelierSession,
    DataSource,
    Destination,
    IdempotencyRequest,
    Itinerary,
    ItineraryRevision,
    Place,
    PlaceProvenance,
)
from app.domain.models.atelier import PricingProfile as StoredProfile
from app.infrastructure.rate_limit import AuthRateLimiter, RateLimitExceeded, RateLimitUnavailable
from app.modules.atelier.ai_provider import PROMPT_VERSION, AIError, Provider
from app.modules.atelier.pricing import PriceRequest, PricingProfile, Tier, price
from app.modules.atelier.schemas import (
    Extraction,
    Journey,
    Message,
    ModelPlan,
    Preferences,
    SessionView,
    Turn,
)
from app.modules.atelier.spatial import geodesic_meters
from app.modules.atelier.validator import Candidate, Leg, Proposal, validate_itinerary

REQUIRED = ("destination_id", "days", "travelers", "start_date", "budget_vnd", "tier", "pace")


def fail(code: str, status: int = 422, details: Any = None) -> HTTPException:
    return HTTPException(status, detail={"code": code, "details": details})


def merge_facts(confirmed: Preferences, inferred: Preferences) -> Preferences:
    return Preferences.model_validate(
        {**inferred.model_dump(exclude_none=True), **confirmed.model_dump(exclude_none=True)}
    )


class AtelierService:
    def __init__(
        self, factory: async_sessionmaker[AsyncSession], provider: Provider, settings: Settings
    ) -> None:
        self.factory, self.provider, self.settings = factory, provider, settings
        self.limiter = AuthRateLimiter(settings)

    async def limits(self, owner: UUID, ip: str, session_id: UUID | None = None) -> None:
        try:
            for action, subject, limit in (
                ("atelier-user", str(owner), 15),
                ("atelier-ip", ip, 30),
                ("atelier-session", str(session_id or owner), 15),
            ):
                async with asyncio.timeout(2):
                    await self.limiter.consume(action, subject, limit)
        except RateLimitExceeded as error:
            raise fail("rate_limited", 429, {"retry_after": error.retry_after}) from None
        except (RateLimitUnavailable, TimeoutError):
            raise fail("quota_unavailable", 503) from None

    async def inference(self, operation: str, payload: dict[str, Any]) -> Any:
        try:
            async with asyncio.timeout(2):
                await self.limiter.consume(
                    "atelier-project", "project", self.settings.atelier_project_calls_per_minute
                )
        except RateLimitExceeded:
            raise fail("project_quota", 429) from None
        except (RateLimitUnavailable, TimeoutError):
            raise fail("quota_unavailable", 503) from None
        try:
            async with asyncio.timeout(self.settings.gemini_timeout_seconds):
                return await self.provider.request(operation, payload)
        except AIError as error:
            raise fail(error.code, 429 if error.code == "ai_rate_limited" else 503) from None
        except TimeoutError:
            raise fail("ai_timeout_usage_unknown", 503) from None

    async def owned(
        self, db: AsyncSession, owner: UUID, sid: UUID, lock: bool = False
    ) -> AtelierSession:
        query = select(AtelierSession).where(
            AtelierSession.id == sid,
            AtelierSession.user_id == owner,
            AtelierSession.expires_at > datetime.now(UTC),
            # Reference drafts share storage, never the operational itinerary state machine.
            AtelierSession.preferences["contract"].astext.is_distinct_from(
                "demo02-reference-journey-v1"
            ),
        )
        row = await db.scalar(query.with_for_update() if lock else query)
        if row is None:
            raise fail("session_not_found", 404)
        return row

    async def view(self, db: AsyncSession, row: AtelierSession) -> SessionView:
        state = row.preferences
        confirmed = Preferences.model_validate(state.get("confirmed", {}))
        inferred = Preferences.model_validate(state.get("inferred", {}))
        combined = merge_facts(confirmed, inferred)
        messages = list(
            await db.scalars(
                select(AtelierMessage)
                .where(AtelierMessage.session_id == row.id)
                .order_by(AtelierMessage.seq_no.desc())
                .limit(20)
            )
        )
        return SessionView(
            session_id=row.id,
            version=state.get("version", 0),
            expires_at=row.expires_at,
            confirmed=confirmed,
            inferred=inferred,
            missing=[key for key in REQUIRED if getattr(combined, key) is None],
            next_question=next(
                (f"Please confirm {key}" for key in REQUIRED if getattr(confirmed, key) is None),
                None,
            ),
            messages=[
                Message(seq_no=m.seq_no, role=m.role, content=m.content) for m in reversed(messages)
            ],
            journey=Journey.model_validate_json(json.dumps(state["journey"]))
            if state.get("journey")
            else None,
        )

    async def start(self, owner: UUID, ip: str) -> SessionView:
        await self.limits(owner, ip)
        async with self.factory() as db, db.begin():
            row = AtelierSession(
                user_id=owner,
                expires_at=datetime.now(UTC) + timedelta(hours=4),
                preferences={"version": 0, "confirmed": {}, "inferred": {}},
            )
            db.add(row)
            await db.flush()
            return await self.view(db, row)

    async def resume(self, owner: UUID, sid: UUID, ip: str) -> SessionView:
        await self.limits(owner, ip, sid)
        async with self.factory() as db, db.begin():
            return await self.view(db, await self.owned(db, owner, sid))

    async def operate(
        self, owner: UUID, sid: UUID, action: str, request: Turn, ip: str
    ) -> SessionView:
        operation = f"atelier:{sid}:{action}"
        digest = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
        # Reserve before spending quota. Durable processing rows block ambiguous replay.
        async with self.factory() as db, db.begin():
            row = await self.owned(db, owner, sid, True)
            record = await db.scalar(
                select(IdempotencyRequest).where(
                    IdempotencyRequest.user_id == owner,
                    IdempotencyRequest.operation == operation,
                    IdempotencyRequest.idempotency_key == request.idempotency_key,
                )
            )
            if record:
                if record.request_hash != digest:
                    raise fail("idempotency_mismatch", 409)
                if record.status == "completed":
                    return SessionView.model_validate_json(json.dumps(record.response_metadata))
                raise fail("request_in_progress_or_failed", 409)
            if row.preferences.get("version", 0) != request.expected_version:
                raise fail("stale_version", 409)
            if action == "refine" and not row.preferences.get("journey"):
                raise fail("journey_required")
            # One expensive operation per session; different keys cannot fan out inference.
            processing = await db.scalar(
                select(IdempotencyRequest.id).where(
                    IdempotencyRequest.user_id == owner,
                    IdempotencyRequest.operation.like(f"atelier:{sid}:%"),
                    IdempotencyRequest.status == "processing",
                )
            )
            if processing:
                raise fail("session_busy", 409)
            await self.limits(owner, ip, sid)
            record = IdempotencyRequest(
                user_id=owner,
                operation=operation,
                idempotency_key=request.idempotency_key,
                request_hash=digest,
                status="processing",
            )
            db.add(record)
            state = dict(row.preferences)
        try:
            return await self.execute(owner, sid, action, request, state, operation, digest)
        except BaseException:
            # Cancellation/ambiguous provider use is never retried automatically.
            async def mark_failed() -> None:
                async with self.factory() as db, db.begin():
                    item = await db.scalar(
                        select(IdempotencyRequest)
                        .where(
                            IdempotencyRequest.user_id == owner,
                            IdempotencyRequest.operation == operation,
                            IdempotencyRequest.idempotency_key == request.idempotency_key,
                        )
                        .with_for_update()
                    )
                    if item and item.status == "processing":
                        item.status = "failed"

            await asyncio.shield(mark_failed())
            raise

    async def execute(
        self,
        owner: UUID,
        sid: UUID,
        action: str,
        request: Turn,
        state: dict[str, Any],
        operation: str,
        digest: str,
    ) -> SessionView:
        confirmed = Preferences.model_validate(
            {
                **state.get("confirmed", {}),
                **request.confirmed.model_dump(mode="json", exclude_none=True),
            }
        )
        inferred = Preferences.model_validate(state.get("inferred", {}))
        usage_records: list[dict[str, Any]] = []
        if request.text.strip():
            # Do not knowingly export contact identifiers to Free Tier inference.
            if re.search(r"@|\b\+?\d[\d .-]{7,}\d\b", request.text):
                raise fail("sensitive_text_not_supported")
            result, usage = await self.inference(
                "extract",
                {
                    "synthetic_only": self.settings.atelier_synthetic_inputs_only,
                    "text": request.text,
                    "confirmed": confirmed.model_dump(mode="json"),
                },
            )
            extracted = Extraction.model_validate_json(result.model_dump_json())
            inferred = Preferences.model_validate(
                {
                    **inferred.model_dump(exclude_none=True),
                    **extracted.inferred.model_dump(exclude_none=True),
                }
            )
            usage_records.append(vars(usage))
        facts = merge_facts(confirmed, inferred)
        missing = [key for key in REQUIRED if getattr(facts, key) is None]
        journey: Journey | None = None
        catalog_signature: dict[UUID, dict[str, Any]] = {}
        if action != "turns":
            if missing:
                raise fail("missing_preferences", 422, missing)
            # Require explicit confirmation before proposing a journey.
            unconfirmed = [key for key in REQUIRED if getattr(confirmed, key) is None]
            if unconfirmed:
                raise fail("confirmation_required", 422, unconfirmed)
            async with self.factory() as db, db.begin():
                destination = await db.scalar(
                    select(Destination.id).where(
                        Destination.id == facts.destination_id, Destination.status == "active"
                    )
                )
                if not destination:
                    raise fail("destination_unavailable")
                eligible = (
                    select(Place, DataSource.source_type)
                    .join(PlaceProvenance, PlaceProvenance.place_id == Place.id)
                    .join(DataSource, DataSource.id == PlaceProvenance.source_id)
                    .where(
                        Place.destination_id == facts.destination_id,
                        Place.status == "active",
                        PlaceProvenance.authenticity_tier.in_(
                            ["verified_fact", "curated_editorial"]
                        ),
                        PlaceProvenance.last_verified_at.is_not(None),
                        PlaceProvenance.last_verified_at
                        + PlaceProvenance.refresh_after_days * text("INTERVAL '1 day'")
                        > datetime.now(UTC),
                    )
                    .order_by(Place.id)
                    .limit(40)
                )
                candidates: dict[UUID, Candidate] = {}
                synthetic = True
                for place, source_type in (await db.execute(eligible)).all():
                    if source_type == "test_only" and self.settings.environment != "test":
                        continue
                    synthetic &= source_type == "test_only"
                    try:
                        candidates[place.id] = Candidate.model_validate_json(
                            json.dumps(
                                {
                                    "id": str(place.id),
                                    "destination_id": str(place.destination_id),
                                    "active": True,
                                    "intensity": place.attributes.get("intensity", 3),
                                    "accessibility": place.attributes.get(
                                        "accessibility", "unknown"
                                    ),
                                    "opening_hours": place.attributes.get("opening_hours"),
                                    "max_group": place.attributes.get("max_group"),
                                    "minimum_minutes": place.attributes.get("minimum_minutes", 15),
                                }
                            )
                        )
                    except ValidationError:
                        continue
                    catalog_signature[place.id] = dict(place.attributes)
                if not candidates:
                    raise fail("insufficient_catalog")
                profile = await db.scalar(
                    select(StoredProfile)
                    .where(
                        StoredProfile.destination_id == facts.destination_id,
                        StoredProfile.budget_tier == facts.tier,
                        StoredProfile.effective_from <= datetime.now(UTC),
                    )
                    .order_by(StoredProfile.version.desc())
                    .limit(1)
                )
                if profile is None:
                    raise fail("pricing_profile_missing")
                pricing_profile = PricingProfile(
                    destination_id=profile.destination_id,
                    tier=cast(Tier, profile.budget_tier),
                    version=profile.version,
                    provenance=profile.provenance,
                    **{
                        name: getattr(profile, name)
                        for name in (
                            "nightly_room_vnd",
                            "daily_vehicle_vnd",
                            "daily_food_per_person_vnd",
                            "daily_activity_per_person_vnd",
                            "room_capacity",
                            "vehicle_capacity",
                            "buffer_bps",
                        )
                    },
                )
                legs = {}
                ids = list(candidates)
                # Bounded spatial payload: at most 40 candidate IDs, only used edges measured later.
            payload = {
                "synthetic_only": synthetic and self.settings.atelier_synthetic_inputs_only,
                "facts": facts.model_dump(mode="json"),
                "candidate_ids": [str(key) for key in ids],
                "previous": state.get("journey"),
            }
            # Previous journey monetary values are not needed by the model.
            payload["previous"] = state.get("journey", {}).get("stops")
            for attempt in range(2):
                result, usage = await self.inference("plan" if attempt == 0 else "repair", payload)
                plan = ModelPlan.model_validate_json(result.model_dump_json())
                usage_records.append(vars(usage))
                proposal = Proposal.model_validate_json(
                    json.dumps(
                        {
                            **facts.model_dump(
                                mode="json",
                                exclude_none=True,
                                exclude={"tier", "intention", "companions"},
                            ),
                            "stops": [stop.model_dump(mode="json") for stop in plan.stops],
                        }
                    )
                )
                async with self.factory() as db, db.begin():
                    for first, second in zip(plan.stops, plan.stops[1:], strict=False):
                        if (
                            first.day == second.day
                            and first.place_id in candidates
                            and second.place_id in candidates
                        ):
                            distance = await geodesic_meters(db, first.place_id, second.place_id)
                            if distance is not None:
                                legs[first.place_id, second.place_id] = Leg(
                                    geodesic_meters=distance
                                )
                cost = price(
                    PriceRequest(
                        destination_id=proposal.destination_id,
                        travelers=proposal.travelers,
                        days=proposal.days,
                        tier=pricing_profile.tier,
                    ),
                    pricing_profile,
                )
                validation = validate_itinerary(proposal, candidates, cost, legs)
                if validation.valid:
                    old_number = state.get("journey", {}).get("revision_no", 0)
                    journey = Journey(
                        revision_no=old_number + 1,
                        stops=plan.stops,
                        cost=cost,
                        validation=validation,
                        change_summary="Validated initial plan"
                        if action == "generate"
                        else "Revalidated user-requested facts, catalog and pricing",
                    )
                    if (
                        action == "refine"
                        and journey.stops
                        == Journey.model_validate_json(json.dumps(state["journey"])).stops
                        and facts.model_dump(mode="json") == state.get("accepted_facts")
                    ):
                        raise fail("no_material_change")
                    break
                payload["violations"] = validation.model_dump(mode="json")
                payload["invalid_stops"] = plan.model_dump(mode="json")
            if journey is None:
                raise fail("infeasible_itinerary", 422, validation.model_dump(mode="json"))
        async with self.factory() as db, db.begin():
            row = await self.owned(db, owner, sid, True)
            if row.preferences.get("version", 0) != request.expected_version:
                raise fail("stale_version", 409)
            if facts.destination_id is not None:
                active_destination = await db.scalar(
                    select(Destination.id)
                    .where(Destination.id == facts.destination_id, Destination.status == "active")
                    .with_for_update()
                )
                if active_destination is None:
                    raise fail("destination_unavailable")
            if journey:
                fresh = list(
                    await db.scalars(
                        select(Place).where(Place.id.in_(catalog_signature)).with_for_update()
                    )
                )
                if any(
                    p.status != "active"
                    or p.destination_id != facts.destination_id
                    or p.attributes != catalog_signature[p.id]
                    for p in fresh
                ):
                    raise fail("catalog_changed", 409)
                eligible_now = {p.id for p, _source in (await db.execute(eligible)).all()}
                if not set(catalog_signature).issubset(eligible_now):
                    raise fail("catalog_changed", 409)
                assert facts.destination_id and facts.start_date and facts.days
                assert facts.budget_vnd is not None
                itinerary = (
                    await db.get(Itinerary, row.active_itinerary_id)
                    if row.active_itinerary_id
                    else None
                )
                if itinerary is None:
                    itinerary = Itinerary(
                        user_id=owner,
                        destination_id=facts.destination_id,
                        title="Personal journey",
                        start_date=facts.start_date,
                        end_date=facts.start_date + timedelta(days=facts.days - 1),
                        budget_vnd=facts.budget_vnd,
                        source="ai",
                    )
                    db.add(itinerary)
                    await db.flush()
                    row.active_itinerary_id = itinerary.id
                if itinerary.user_id != owner:
                    raise fail("session_not_found", 404)
                itinerary.current_revision_no = journey.revision_no
                itinerary.destination_id = facts.destination_id
                itinerary.start_date = facts.start_date
                itinerary.end_date = facts.start_date + timedelta(days=facts.days - 1)
                itinerary.budget_vnd = facts.budget_vnd
                itinerary.traveler_count = facts.travelers
                itinerary.budget_tier = facts.tier
                itinerary.pace = facts.pace
                db.add(
                    ItineraryRevision(
                        session_id=sid,
                        itinerary_id=itinerary.id,
                        owner_user_id=owner,
                        revision_no=journey.revision_no,
                        trigger_kind="refinement" if action == "refine" else "initial",
                        snapshot=journey.model_dump(mode="json"),
                    )
                )
            next_state = {
                **state,
                "version": request.expected_version + 1,
                "confirmed": confirmed.model_dump(mode="json", exclude_none=True),
                "inferred": inferred.model_dump(mode="json", exclude_none=True),
            }
            if journey:
                next_state.update(
                    journey=journey.model_dump(mode="json"),
                    accepted_facts=facts.model_dump(mode="json"),
                )
                row.phase = "reveal"
            row.preferences = next_state
            row.destination_id = facts.destination_id
            row.updated_at = datetime.now(UTC)
            seq = (
                await db.scalar(
                    select(func.max(AtelierMessage.seq_no)).where(AtelierMessage.session_id == sid)
                )
                or 0
            ) + 1
            db.add(
                AtelierMessage(
                    session_id=sid,
                    seq_no=seq,
                    role="user",
                    content=request.text.strip() or "Structured preference update",
                    provenance="user_input",
                    request_key=action + ":" + request.idempotency_key,
                )
            )
            db.add(
                AtelierMessage(
                    session_id=sid,
                    seq_no=seq + 1,
                    role="assistant",
                    content="Journey validated. Costs are illustrative, not live quotations."
                    if journey
                    else "Preferences recorded. Review inferred facts and confirm missing details.",
                    provenance="deterministic",
                )
            )
            # Usage only, never prompts, raw responses or identities.
            from app.domain.models.governance import AuditLog

            for usage in usage_records:
                db.add(
                    AIGenerationLog(
                        user_id=owner,
                        session_id=sid,
                        itinerary_id=row.active_itinerary_id,
                        model_id=usage["model"],
                        prompt_version=PROMPT_VERSION,
                        request_hash=digest,
                        input_tokens=usage["input_tokens"],
                        output_tokens=usage["output_tokens"],
                        latency_ms=usage.get("latency_ms"),
                        validation_status="accepted",
                        input_summary={"operation": action},
                        output_metadata={"valid_journey": journey is not None},
                    )
                )

            db.add(
                AuditLog(
                    actor_user_id=owner,
                    action="atelier." + action,
                    entity_type="atelier_session",
                    entity_id=sid,
                    event_metadata={"prompt_version": PROMPT_VERSION, "usage": usage_records},
                )
            )
            await db.flush()
            response = await self.view(db, row)
            item = await db.scalar(
                select(IdempotencyRequest)
                .where(
                    IdempotencyRequest.user_id == owner,
                    IdempotencyRequest.operation == operation,
                    IdempotencyRequest.idempotency_key == request.idempotency_key,
                )
                .with_for_update()
            )
            assert item is not None and item.request_hash == digest
            item.status = "completed"
            item.response_metadata = response.model_dump(mode="json")
            item.completed_at = datetime.now(UTC)
            return response
