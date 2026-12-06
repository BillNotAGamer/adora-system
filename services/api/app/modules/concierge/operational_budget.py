"""Durable PostgreSQL-backed operational Gemini budget reservation, rate limiting, and telemetry.

Separates two explicit runtime profiles:
1. `operational`: Owner-managed paid billing profile using PostgreSQL transactional advisory locks
   and `adora.ai_operational_usage` rows for restart-safe, multi-worker-safe daily & monthly USD
   budgets, daily request ceilings, per-request token limits, and per-customer/app RPM limits.
2. `bounded_verification`: Preserves the existing file-based approval + ledger contract for
   controlled engineering verification and automated tests.

Fail-closed invariants:
- Operational live inference is NEVER enabled unless `gemini_enabled`, `gemini_api_key`,
  `gemini_operational_enabled`, positive daily & monthly USD budgets, positive daily request cap,
  and a verified model with known pricing (`MODEL_PRICING_PER_1M_USD`) are all explicitly set.
- Never silently switches to an unverified or more expensive model.
- Never resets historical usage rows or file-based verification ledgers.
"""

from __future__ import annotations

import hashlib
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


@dataclass(frozen=True)
class OperationalBudgetStatus:
    profile_mode: Literal["operational", "bounded_verification"]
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
) -> AiOperationalUsage:
    """Atomically reserve operational Gemini budget under a PostgreSQL advisory lock.

    Raises AIError (fail-closed) when unauthorized, rate-limited, token-limited, or over budget.
    """
    if kill_switch_active:
        raise AIError("admin_runtime_kill_switch_active")
    if settings.gemini_profile_mode != "operational":
        raise AIError("operational_profile_not_active")

    runtime_model = settings.gemini_planner_model or settings.gemini_fast_model or ""
    if (
        not settings.gemini_enabled
        or not settings.gemini_operational_enabled
        or not settings.gemini_api_key
        or runtime_model not in MODEL_PRICING_PER_1M_USD
    ):
        raise AIError("concierge_authorization_required")
    if (
        settings.gemini_daily_budget_usd <= 0
        or settings.gemini_monthly_budget_usd <= 0
        or settings.gemini_max_requests_per_day <= 0
    ):
        raise AIError("concierge_authorization_required")

    total_est_tokens = max(0, estimated_input_tokens) + max(0, max_output_tokens)
    if total_est_tokens > settings.gemini_max_tokens_per_request:
        raise AIError("concierge_input_budget_exceeded")

    reserved_cost_usd = calculate_cost_usd(runtime_model, estimated_input_tokens, max_output_tokens)
    reserved_microusd = max(1, int(round(reserved_cost_usd * 1_000_000)))
    now = datetime.now(UTC)
    day_vn, month_vn = current_vn_periods(now)
    minute_ago = now - timedelta(seconds=60)
    safe_actor = anonymize_actor_key(actor_key)

    # Serialize concurrent budget reservations transactionally across all API workers.
    await session.execute(text(f"SELECT pg_advisory_xact_lock({OPERATIONAL_BUDGET_LOCK_ID})"))

    # Enforce per-customer and application-level 60-second rate limits.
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

    customer_rpm = int(
        (
            await session.scalar(
                select(func.count(AiOperationalUsage.id)).where(
                    AiOperationalUsage.profile_mode == "operational",
                    AiOperationalUsage.actor_key == safe_actor,
                    AiOperationalUsage.created_at >= minute_ago,
                    AiOperationalUsage.status != "released_pre_transport",
                )
            )
        )
        or 0
    )
    if customer_rpm >= settings.gemini_customer_rpm_limit:
        raise AIError("ai_rate_limited")

    # Enforce daily request cap and daily/monthly USD ceilings including in-flight reservations.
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
        reservation_key=reservation_key,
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
    """Reconcile a previously reserved operational usage row with actual provider usage.

    Safety invariants:
    - Thinking/reasoning tokens are billed at the output token rate and added to output tokens.
    - A reservation whose HTTP request was already dispatched (`transport_dispatched=True`) is
      NEVER released as zero-cost (`released_pre_transport`); ambiguous failures stay counted
      conservatively as `failed_unknown` via `reserved_cost_microusd`.
    """
    row = await session.scalar(
        select(AiOperationalUsage)
        .where(AiOperationalUsage.reservation_key == reservation_key)
        .with_for_update()
    )
    if row is None:
        return None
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
        actual_usd = calculate_cost_usd(row.model_name, billed_in, billed_out)
        row.actual_cost_microusd = max(0, int(round(actual_usd * 1_000_000)))
    await session.flush()
    return row


async def recover_stale_reservations(
    session: AsyncSession,
    *,
    stale_after_seconds: int = 180,
) -> int:
    """Convert abandoned in-flight reservations after worker crash into `failed_unknown`.

    Preserves `reserved_cost_microusd` so crashed or interrupted calls never undercount spend.
    """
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


async def combined_ai_runtime_summary(
    session: AsyncSession,
    settings: Settings,
    *,
    kill_switch_active: bool = False,
) -> dict[str, Any]:
    """Return unified Admin & API visibility across operational and verification profiles."""
    op = await evaluate_operational_status(session, settings, kill_switch_active=kill_switch_active)
    bounded = evaluate_live_authorization(settings)
    active_authorized = (
        op.operational_authorized
        if settings.gemini_profile_mode == "operational"
        else (bounded.authorized and not kill_switch_active)
    )
    active_reason = (
        op.reason
        if settings.gemini_profile_mode == "operational"
        else ("admin_runtime_kill_switch_active" if kill_switch_active else bounded.reason)
    )
    return {
        "profile_mode": settings.gemini_profile_mode,
        "active_authorized": active_authorized,
        "active_reason": active_reason,
        "runtime_model": op.runtime_model,
        "model_pricing_verified": op.runtime_model in MODEL_PRICING_PER_1M_USD,
        "pricing_per_1m_usd": MODEL_PRICING_PER_1M_USD.get(op.runtime_model),
        "operational": {
            "enabled": settings.gemini_operational_enabled,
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
