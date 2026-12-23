"""Durable PostgreSQL-backed operational Gemini budget reservation, rate limiting, and telemetry.

Supports four explicit runtime profiles:
1. `free_operational`: Gemini Free Tier (`gemini-3.5-flash-lite`) operational mode for ADORA
   cloud deployments. Eliminates bounded verification caps (24-call limit, 6-hour expiry,
   mandatory USD spend budgets, artificial daily caps below Free Tier quota) while enforcing:
   - verified Free Tier model allowlist,
   - process-wide concurrency limiting (`asyncio.Semaphore`),
   - PostgreSQL-backed per-customer and app RPM abuse protection,
   - Admin runtime kill-switch,
   - bounded per-request token limits,
   - strict Free Tier PII blocking/redaction (zero sensitive PII or credentials sent),
   - full telemetry in `adora.ai_operational_usage` with $0.00 billed cost.
2. `operational`: Owner-managed paid billing profile using PostgreSQL transactional advisory
   locks for daily/monthly USD ceilings and daily request caps.
3. `bounded_verification`: Preserves the file-based approval + ledger contract for controlled
   engineering verification and automated tests.
4. `disabled`: Explicitly disables all external Gemini inference (deterministic fallback only).
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models import AiOperationalUsage
from app.modules.atelier.ai_provider import AIError
from app.modules.concierge.privacy import (
    MODEL_PRICING_PER_1M_USD,
    calculate_cost_usd,
    evaluate_live_authorization,
)

VN_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
OPERATIONAL_BUDGET_LOCK_ID = 72049001

# Verified Google AI Studio Free Tier Flash / Flash-Lite models allowed in `free_operational`.
# NOTE: Model ID alone does NOT guarantee zero billing; Free Tier eligibility requires that the
# Google AI Studio project owning GEMINI_API_KEY has NO linked Google Cloud Billing account.
FREE_TIER_VERIFIED_MODELS: frozenset[str] = frozenset(
    {
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash",
    }
)

# High-risk redaction categories that MUST block outbound Free Tier transmission.
FREE_TIER_BLOCKED_PII_KINDS: frozenset[str] = frozenset(
    {
        "email",
        "api_key_or_token",
        "payment_card",
        "phone_number",
        "national_id",
        "precise_coordinates",
    }
)

_CONCURRENCY_SEMAPHORES: dict[tuple[int, int], asyncio.Semaphore] = {}
_DEDUP_CACHE: dict[str, tuple[float, Any]] = {}
_DEDUP_TTL_SECONDS = 15.0


def get_gemini_concurrency_semaphore(max_concurrent: int) -> asyncio.Semaphore:
    """Return an event-loop-scoped semaphore bounding concurrent Gemini requests."""
    limit = max(1, int(max_concurrent))
    key = (id(asyncio.get_running_loop()), limit)
    sem = _CONCURRENCY_SEMAPHORES.get(key)
    if sem is None:
        sem = asyncio.Semaphore(limit)
        _CONCURRENCY_SEMAPHORES[key] = sem
    return sem


def free_tier_pii_blocked(redaction_kinds: list[str]) -> bool:
    """Return True when high-risk PII/credentials were detected and must not reach Free Tier."""
    return any(kind in FREE_TIER_BLOCKED_PII_KINDS for kind in redaction_kinds)


def get_dedup_cached(key: str) -> Any | None:
    """Retrieve a short-lived (15s) cached result to prevent duplicate rapid AI calls."""
    now = time.monotonic()
    entry = _DEDUP_CACHE.get(key)
    if entry is None:
        return None
    expires_at, value = entry
    if now >= expires_at:
        _DEDUP_CACHE.pop(key, None)
        return None
    return value


def set_dedup_cached(key: str, value: Any, *, ttl_seconds: float = _DEDUP_TTL_SECONDS) -> None:
    now = time.monotonic()
    # Keep cache strictly bounded in 512 MB RAM containers.
    if len(_DEDUP_CACHE) > 256:
        expired = [k for k, (exp, _) in _DEDUP_CACHE.items() if now >= exp]
        for k in expired:
            _DEDUP_CACHE.pop(k, None)
        if len(_DEDUP_CACHE) > 256:
            _DEDUP_CACHE.clear()
    _DEDUP_CACHE[key] = (now + max(1.0, ttl_seconds), value)


@dataclass(frozen=True)
class OperationalBudgetStatus:
    profile_mode: Literal["disabled", "bounded_verification", "free_operational", "operational"]
    operational_configured: bool
    operational_authorized: bool
    reason: str
    runtime_model: str
    daily_budget_usd: float
    monthly_budget_usd: float
    daily_spend_usd: float
    monthly_spend_usd: float
    daily_requests_used: int
    max_requests_per_day: int
    max_tokens_per_request: int
    customer_rpm_limit: int
    app_rpm_limit: int
    usage_day_vn: str
    usage_month_vn: str
    billing_prerequisites_met: bool


def anonymize_actor_key(raw_actor: str) -> str:
    """Return a non-PII SHA-256 actor bucket key for rate limiting and telemetry."""
    return hashlib.sha256(f"adora-ai-actor:{raw_actor}".encode()).hexdigest()[:32]


def current_vn_periods(now: datetime | None = None) -> tuple[str, str]:
    dt = (now or datetime.now(UTC)).astimezone(VN_ZONE)
    return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m")


def _effective_cost_microusd_expr() -> Any:
    return func.coalesce(
        AiOperationalUsage.actual_cost_microusd,
        AiOperationalUsage.reserved_cost_microusd,
    )


async def evaluate_operational_status(
    session: AsyncSession,
    settings: Settings,
    *,
    kill_switch_active: bool = False,
) -> OperationalBudgetStatus:
    """Evaluate restart-safe operational Gemini readiness and current daily/monthly usage."""
    day_vn, month_vn = current_vn_periods()
    runtime_model = (
        settings.gemini_planner_model or settings.gemini_fast_model or "gemini-3.5-flash-lite"
    )
    profile_mode = settings.gemini_profile_mode

    day_row = (
        await session.execute(
            select(
                func.count(AiOperationalUsage.id),
                func.coalesce(func.sum(_effective_cost_microusd_expr()), 0),
            ).where(
                AiOperationalUsage.profile_mode == "operational",
                AiOperationalUsage.usage_day_vn == day_vn,
                AiOperationalUsage.status != "released_pre_transport",
            )
        )
    ).one()
    month_micro = int(
        (
            await session.scalar(
                select(func.coalesce(func.sum(_effective_cost_microusd_expr()), 0)).where(
                    AiOperationalUsage.profile_mode == "operational",
                    AiOperationalUsage.usage_month_vn == month_vn,
                    AiOperationalUsage.status != "released_pre_transport",
                )
            )
        )
        or 0
    )

    daily_requests = int(day_row[0] or 0)
    daily_spend_usd = round(int(day_row[1] or 0) / 1_000_000.0, 6)
    monthly_spend_usd = round(month_micro / 1_000_000.0, 6)

    has_key = bool(settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip())
    has_pricing = runtime_model in MODEL_PRICING_PER_1M_USD
    is_free_model = runtime_model in FREE_TIER_VERIFIED_MODELS

    if profile_mode == "disabled":
        return OperationalBudgetStatus(
            profile_mode="disabled",
            operational_configured=False,
            operational_authorized=False,
            reason="gemini_profile_disabled",
            runtime_model=runtime_model,
            daily_budget_usd=0.0,
            monthly_budget_usd=0.0,
            daily_spend_usd=daily_spend_usd,
            monthly_spend_usd=monthly_spend_usd,
            daily_requests_used=daily_requests,
            max_requests_per_day=0,
            max_tokens_per_request=settings.gemini_max_tokens_per_request,
            customer_rpm_limit=settings.gemini_customer_rpm_limit,
            app_rpm_limit=settings.gemini_app_rpm_limit,
            usage_day_vn=day_vn,
            usage_month_vn=month_vn,
            billing_prerequisites_met=False,
        )

    if profile_mode == "free_operational":
        free_configured = settings.gemini_enabled and has_key and is_free_model
        if kill_switch_active:
            free_reason = "admin_runtime_kill_switch_active"
            free_auth = False
        elif not settings.gemini_enabled or not has_key:
            free_reason = "gemini_runtime_disabled_or_missing_api_key"
            free_auth = False
        elif not is_free_model:
            free_reason = "unverified_free_tier_model"
            free_auth = False
        else:
            free_reason = "free_operational_authorized"
            free_auth = True
        return OperationalBudgetStatus(
            profile_mode="free_operational",
            operational_configured=free_configured,
            operational_authorized=free_auth,
            reason=free_reason,
            runtime_model=runtime_model,
            daily_budget_usd=0.0,
            monthly_budget_usd=0.0,
            daily_spend_usd=0.0,
            monthly_spend_usd=0.0,
            daily_requests_used=daily_requests,
            max_requests_per_day=0,  # Governed by Gemini Free Tier provider quota
            max_tokens_per_request=settings.gemini_max_tokens_per_request,
            customer_rpm_limit=settings.gemini_customer_rpm_limit,
            app_rpm_limit=settings.gemini_app_rpm_limit,
            usage_day_vn=day_vn,
            usage_month_vn=month_vn,
            billing_prerequisites_met=free_configured,
        )

    budgets_positive = (
        settings.gemini_daily_budget_usd > 0
        and settings.gemini_monthly_budget_usd > 0
        and settings.gemini_max_requests_per_day > 0
    )
    operational_configured = (
        settings.gemini_enabled
        and settings.gemini_operational_enabled
        and has_key
        and has_pricing
        and budgets_positive
    )

    reason = "operational_authorized"
    authorized = False
    if kill_switch_active:
        reason = "admin_runtime_kill_switch_active"
    elif profile_mode != "operational":
        reason = "bounded_verification_profile_active"
    elif not settings.gemini_enabled or not has_key:
        reason = "gemini_runtime_disabled_or_missing_api_key"
    elif not settings.gemini_operational_enabled:
        reason = "operational_profile_not_enabled"
    elif not has_pricing:
        reason = "unverified_model_pricing"
    elif not budgets_positive:
        reason = "owner_daily_and_monthly_budgets_required"
    elif daily_requests >= settings.gemini_max_requests_per_day:
        reason = "operational_daily_request_cap_reached"
    elif daily_spend_usd >= settings.gemini_daily_budget_usd:
        reason = "operational_daily_budget_exhausted"
    elif monthly_spend_usd >= settings.gemini_monthly_budget_usd:
        reason = "operational_monthly_budget_exhausted"
    else:
        authorized = True

    return OperationalBudgetStatus(
        profile_mode=profile_mode,
        operational_configured=operational_configured,
        operational_authorized=authorized,
        reason=reason,
        runtime_model=runtime_model,
        daily_budget_usd=round(settings.gemini_daily_budget_usd, 6),
        monthly_budget_usd=round(settings.gemini_monthly_budget_usd, 6),
        daily_spend_usd=daily_spend_usd,
        monthly_spend_usd=monthly_spend_usd,
        daily_requests_used=daily_requests,
        max_requests_per_day=settings.gemini_max_requests_per_day,
        max_tokens_per_request=settings.gemini_max_tokens_per_request,
        customer_rpm_limit=settings.gemini_customer_rpm_limit,
        app_rpm_limit=settings.gemini_app_rpm_limit,
        usage_day_vn=day_vn,
        usage_month_vn=month_vn,
        billing_prerequisites_met=operational_configured,
    )


async def reserve_operational_budget(
    session: AsyncSession,
    settings: Settings,
    *,
    reservation_key: str,
    actor_key: str,
    operation: Literal["concierge_turn", "survey_normalize"],
    estimated_input_tokens: int,
    max_output_tokens: int,
    kill_switch_active: bool = False,
    continuation_round: int = 0,
) -> AiOperationalUsage:
    """Atomically reserve operational or Free Tier Gemini slot under PostgreSQL advisory lock.

    Raises AIError (fail-closed) when unauthorized, rate-limited, token-limited, or over budget.
    """
    if kill_switch_active:
        raise AIError("admin_runtime_kill_switch_active")
    if settings.gemini_profile_mode not in {"operational", "free_operational"}:
        raise AIError("operational_profile_not_active")

    is_free_mode = settings.gemini_profile_mode == "free_operational"
    runtime_model = (
        settings.gemini_planner_model or settings.gemini_fast_model or "gemini-3.5-flash-lite"
    )
    if not settings.gemini_enabled or not settings.gemini_api_key:
        raise AIError("concierge_authorization_required")

    if is_free_mode:
        if runtime_model not in FREE_TIER_VERIFIED_MODELS:
            raise AIError("unverified_free_tier_model")
    else:
        if (
            not settings.gemini_operational_enabled
            or runtime_model not in MODEL_PRICING_PER_1M_USD
            or settings.gemini_daily_budget_usd <= 0
            or settings.gemini_monthly_budget_usd <= 0
            or settings.gemini_max_requests_per_day <= 0
        ):
            raise AIError("concierge_authorization_required")

    total_est_tokens = max(0, estimated_input_tokens) + max(0, max_output_tokens)
    if total_est_tokens > settings.gemini_max_tokens_per_request:
        raise AIError("concierge_input_budget_exceeded")

    if is_free_mode:
        reserved_microusd = 0
        stored_key = (
            reservation_key
            if reservation_key.startswith("free_op:")
            else f"free_op:{reservation_key}"
        )
    else:
        reserved_cost_usd = calculate_cost_usd(
            runtime_model, estimated_input_tokens, max_output_tokens
        )
        reserved_microusd = max(1, int(round(reserved_cost_usd * 1_000_000)))
        stored_key = reservation_key

    now = datetime.now(UTC)
    day_vn, month_vn = current_vn_periods(now)
    minute_ago = now - timedelta(seconds=60)
    safe_actor = anonymize_actor_key(actor_key)

    # Serialize concurrent budget reservations transactionally across all API workers.
    await session.execute(text(f"SELECT pg_advisory_xact_lock({OPERATIONAL_BUDGET_LOCK_ID})"))

    # Enforce optional app-level 60s RPM cap when positive; `0` delegates global RPM directly to
    # Google's authoritative project quota (with graceful HTTP 429 handling).
    if settings.gemini_app_rpm_limit > 0:
        app_rpm = int(
            (
                await session.scalar(
                    select(func.count(AiOperationalUsage.id)).where(
                        AiOperationalUsage.profile_mode == "operational",
                        AiOperationalUsage.created_at >= minute_ago,
                        AiOperationalUsage.status != "released_pre_transport",
                    )
                )
            )
            or 0
        )
        if app_rpm >= settings.gemini_app_rpm_limit:
            raise AIError("ai_rate_limited")

    # Enforce per-customer 60s turn rate limit ONLY on root customer-initiated turns
    # (`continuation_round == 0`). Multi-round tool continuations (`:r1`..`:r3`) of an already
    # admitted turn are bounded by MAX_TOOL_ROUNDS, semaphore concurrency, app RPM, and provider
    # quotas so a legitimate tool-assisted turn is never aborted mid-flight by customer RPM.
    if continuation_round == 0:
        customer_rpm = int(
            (
                await session.scalar(
                    select(func.count(AiOperationalUsage.id)).where(
                        AiOperationalUsage.profile_mode == "operational",
                        AiOperationalUsage.actor_key == safe_actor,
                        AiOperationalUsage.created_at >= minute_ago,
                        AiOperationalUsage.status != "released_pre_transport",
                        ~AiOperationalUsage.reservation_key.like("%:r1"),
                        ~AiOperationalUsage.reservation_key.like("%:r2"),
                        ~AiOperationalUsage.reservation_key.like("%:r3"),
                    )
                )
            )
            or 0
        )
        if customer_rpm >= settings.gemini_customer_rpm_limit:
            raise AIError("ai_rate_limited")

    # Enforce daily request cap and daily/monthly USD ceilings ONLY in paid `operational` mode.
    # In `free_operational`, daily limits are governed natively by Google Gemini Free Tier quota.
    if not is_free_mode:
        day_row = (
            await session.execute(
                select(
                    func.count(AiOperationalUsage.id),
                    func.coalesce(func.sum(_effective_cost_microusd_expr()), 0),
                ).where(
                    AiOperationalUsage.profile_mode == "operational",
                    AiOperationalUsage.usage_day_vn == day_vn,
                    AiOperationalUsage.status != "released_pre_transport",
                )
            )
        ).one()
        daily_requests = int(day_row[0] or 0)
        daily_micro = int(day_row[1] or 0)
        daily_limit_micro = int(round(settings.gemini_daily_budget_usd * 1_000_000))
        if daily_requests + 1 > settings.gemini_max_requests_per_day:
            raise AIError("concierge_budget_exhausted")
        if daily_micro + reserved_microusd > daily_limit_micro:
            raise AIError("concierge_cost_ceiling_reached")

        month_micro = int(
            (
                await session.scalar(
                    select(func.coalesce(func.sum(_effective_cost_microusd_expr()), 0)).where(
                        AiOperationalUsage.profile_mode == "operational",
                        AiOperationalUsage.usage_month_vn == month_vn,
                        AiOperationalUsage.status != "released_pre_transport",
                    )
                )
            )
            or 0
        )
        monthly_limit_micro = int(round(settings.gemini_monthly_budget_usd * 1_000_000))
        if month_micro + reserved_microusd > monthly_limit_micro:
            raise AIError("concierge_cost_ceiling_reached")

    row = AiOperationalUsage(
        reservation_key=stored_key,
        profile_mode="operational",
        actor_key=safe_actor,
        operation=operation,
        model_name=runtime_model,
        status="reserved",
        reserved_input_tokens=max(0, estimated_input_tokens),
        reserved_output_tokens=max(0, max_output_tokens),
        reserved_cost_microusd=reserved_microusd,
        usage_day_vn=day_vn,
        usage_month_vn=month_vn,
        created_at=now,
    )
    session.add(row)
    await session.flush()
    return row


async def reconcile_operational_budget(
    session: AsyncSession,
    reservation_key: str,
    *,
    status: Literal[
        "completed",
        "cancelled_measured",
        "failed_measured",
        "failed_unknown",
        "released_pre_transport",
    ],
    actual_input_tokens: int | None = None,
    actual_output_tokens: int | None = None,
    actual_thinking_tokens: int = 0,
    transport_dispatched: bool = True,
    http_status: int | None = None,
    latency_ms: int | None = None,
    error_code: str | None = None,
) -> AiOperationalUsage | None:
    """Reconcile a previously reserved operational usage row with actual provider usage."""
    row = await session.scalar(
        select(AiOperationalUsage)
        .where(
            AiOperationalUsage.reservation_key.in_([reservation_key, f"free_op:{reservation_key}"])
        )
        .with_for_update()
    )
    if row is None:
        return None
    is_free_row = row.reservation_key.startswith("free_op:")
    effective_status = status
    if status == "released_pre_transport" and transport_dispatched:
        effective_status = "failed_unknown"
    row.status = effective_status
    row.http_status = http_status
    row.latency_ms = max(0, int(latency_ms)) if latency_ms is not None else row.latency_ms
    row.error_code = error_code
    row.completed_at = datetime.now(UTC)

    if effective_status == "released_pre_transport":
        row.actual_input_tokens = 0
        row.actual_output_tokens = 0
        row.actual_cost_microusd = 0
    elif actual_input_tokens is not None and (
        actual_output_tokens is not None or actual_thinking_tokens > 0
    ):
        billed_in = max(0, int(actual_input_tokens))
        billed_out = max(0, int(actual_output_tokens or 0)) + max(0, int(actual_thinking_tokens))
        row.actual_input_tokens = billed_in
        row.actual_output_tokens = billed_out
        if is_free_row:
            row.actual_cost_microusd = 0
        else:
            actual_usd = calculate_cost_usd(row.model_name, billed_in, billed_out)
            row.actual_cost_microusd = max(0, int(round(actual_usd * 1_000_000)))
    elif is_free_row:
        row.actual_cost_microusd = 0
    await session.flush()
    return row


async def recover_stale_reservations(
    session: AsyncSession,
    *,
    stale_after_seconds: int = 180,
) -> int:
    """Convert abandoned in-flight reservations after worker crash into `failed_unknown`."""
    cutoff = datetime.now(UTC) - timedelta(seconds=max(30, stale_after_seconds))
    rows = (
        await session.scalars(
            select(AiOperationalUsage)
            .where(
                AiOperationalUsage.profile_mode == "operational",
                AiOperationalUsage.status == "reserved",
                AiOperationalUsage.created_at < cutoff,
            )
            .with_for_update()
        )
    ).all()
    now = datetime.now(UTC)
    for row in rows:
        row.status = "failed_unknown"
        row.error_code = row.error_code or "stale_reservation_recovered"
        row.completed_at = now
    if rows:
        await session.flush()
    return len(rows)


def resolve_sync_live_ai_authorization(
    settings: Settings,
    *,
    kill_switch_active: bool = False,
    bounded_max_calls_cap: int | None = None,
) -> tuple[bool, str, str]:
    """Synchronously resolve effective live AI authorization & runtime model for view rendering.

    For `operational` mode (which depends on DB daily/monthly spend), use the async
    `resolve_effective_ai_authorization(session, settings, ...)` helper instead.
    """
    mode = settings.gemini_profile_mode
    has_key = bool(settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip())
    runtime_model = (
        settings.gemini_planner_model or settings.gemini_fast_model or "gemini-3.5-flash-lite"
    )
    if kill_switch_active:
        return False, "admin_runtime_kill_switch_active", runtime_model
    if mode == "disabled":
        return False, "gemini_profile_disabled", runtime_model
    if mode == "free_operational":
        if not settings.gemini_enabled or not has_key:
            return False, "gemini_runtime_disabled_or_missing_api_key", runtime_model
        if runtime_model not in FREE_TIER_VERIFIED_MODELS:
            return False, "unverified_free_tier_model", runtime_model
        return True, "free_operational_authorized", runtime_model
    if mode == "operational":
        budgets_positive = (
            settings.gemini_daily_budget_usd > 0
            and settings.gemini_monthly_budget_usd > 0
            and settings.gemini_max_requests_per_day > 0
        )
        if not settings.gemini_enabled or not has_key:
            return False, "gemini_runtime_disabled_or_missing_api_key", runtime_model
        if not settings.gemini_operational_enabled:
            return False, "operational_profile_not_enabled", runtime_model
        if runtime_model not in MODEL_PRICING_PER_1M_USD:
            return False, "unverified_model_pricing", runtime_model
        if not budgets_positive:
            return False, "owner_daily_and_monthly_budgets_required", runtime_model
        return True, "operational_authorized", runtime_model

    bounded = evaluate_live_authorization(settings)
    bounded_model = bounded.runtime_model or runtime_model
    if (
        bounded.authorized
        and bounded_max_calls_cap is not None
        and bounded.calls_used >= bounded_max_calls_cap
    ):
        return False, "admin_calls_cap_reached", bounded_model
    return bounded.authorized, bounded.reason, bounded_model


async def resolve_effective_ai_authorization(
    session: AsyncSession,
    settings: Settings,
    *,
    kill_switch_active: bool = False,
    bounded_max_calls_cap: int | None = None,
) -> tuple[bool, str, str]:
    """Authoritative async resolution of `(live_ai_authorized, reason, runtime_model)`."""
    mode = settings.gemini_profile_mode
    if mode in {"free_operational", "operational", "disabled"}:
        op = await evaluate_operational_status(
            session, settings, kill_switch_active=kill_switch_active
        )
        return op.operational_authorized, op.reason, op.runtime_model
    return resolve_sync_live_ai_authorization(
        settings,
        kill_switch_active=kill_switch_active,
        bounded_max_calls_cap=bounded_max_calls_cap,
    )


async def combined_ai_runtime_summary(
    session: AsyncSession,
    settings: Settings,
    *,
    kill_switch_active: bool = False,
    bounded_max_calls_cap: int | None = None,
) -> dict[str, Any]:
    """Return unified Admin & API visibility across free, paid, bounded, and disabled profiles."""
    op = await evaluate_operational_status(session, settings, kill_switch_active=kill_switch_active)
    bounded = evaluate_live_authorization(settings)
    mode = settings.gemini_profile_mode
    if mode in {"operational", "free_operational", "disabled"}:
        active_authorized = op.operational_authorized
        active_reason = op.reason
    else:
        cap_reached = (
            bounded.authorized
            and bounded_max_calls_cap is not None
            and bounded.calls_used >= bounded_max_calls_cap
        )
        active_authorized = bounded.authorized and not kill_switch_active and not cap_reached
        if kill_switch_active:
            active_reason = "admin_runtime_kill_switch_active"
        elif cap_reached:
            active_reason = "admin_calls_cap_reached"
        else:
            active_reason = bounded.reason

    return {
        "profile_mode": mode,
        "active_authorized": active_authorized,
        "active_reason": active_reason,
        "runtime_model": op.runtime_model,
        "model_pricing_verified": op.runtime_model in MODEL_PRICING_PER_1M_USD,
        "free_tier_model_verified": op.runtime_model in FREE_TIER_VERIFIED_MODELS,
        "pricing_per_1m_usd": MODEL_PRICING_PER_1M_USD.get(op.runtime_model),
        "max_concurrent_requests": settings.gemini_max_concurrent_requests,
        "operational": {
            "enabled": settings.gemini_operational_enabled or mode == "free_operational",
            "configured": op.operational_configured,
            "authorized": op.operational_authorized,
            "reason": op.reason,
            "daily_budget_usd": op.daily_budget_usd,
            "monthly_budget_usd": op.monthly_budget_usd,
            "daily_spend_usd": op.daily_spend_usd,
            "monthly_spend_usd": op.monthly_spend_usd,
            "daily_requests_used": op.daily_requests_used,
            "max_requests_per_day": op.max_requests_per_day,
            "max_tokens_per_request": op.max_tokens_per_request,
            "customer_rpm_limit": op.customer_rpm_limit,
            "app_rpm_limit": op.app_rpm_limit,
            "usage_day_vn": op.usage_day_vn,
            "usage_month_vn": op.usage_month_vn,
        },
        "bounded_verification": {
            "authorized": bounded.authorized,
            "reason": bounded.reason,
            "calls_used": bounded.calls_used,
            "max_calls": bounded.max_calls,
            "estimated_cost_usd": bounded.estimated_cost_usd,
            "max_cost_usd": bounded.max_cost_usd,
        },
    }
