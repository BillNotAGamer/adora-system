"""FastAPI transport adapter for customer authentication, verification, and recovery."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.infrastructure.database import get_session
from app.infrastructure.rate_limit import (
    AuthRateLimiter,
    RateLimitExceeded,
    RateLimitUnavailable,
)
from app.modules.identity.dependencies import (
    CurrentPrincipal,
    get_current_principal,
    get_optional_principal,
)
from app.modules.identity.errors import (
    AlreadyVerifiedError,
    DuplicateEmailError,
    InactiveAccountError,
    InvalidActionTokenError,
    InvalidCredentialsError,
    InvalidOtpError,
    InvalidRefreshTokenError,
    OtpAttemptsExceededError,
    PasswordUnchangedError,
)
from app.modules.identity.schemas import (
    ChangePasswordRequest,
    EmailDeliveryStatusResponse,
    ForgotPasswordRequest,
    GenericAuthNoticeResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    RegistrationResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenResponse,
    UpdatePendingEmailRequest,
    UserResponse,
    VerificationStatusResponse,
    VerifyEmailOtpRequest,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from app.modules.identity.security import summarize_client_label
from app.modules.identity.service import (
    AuthResult,
    IdentityService,
    privacy_preserving_login_subject,
    user_response,
)
from app.modules.identity.verification import (
    TICKET_HEADER,
    open_ticket,
    verification_delivery_ready,
    verification_progress,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _client_label(request: Request, client_type: str) -> str:
    # Allow trusted BFF to forward the browser's User-Agent honestly.
    ua = request.headers.get("x-adora-client-ua") or request.headers.get("user-agent")
    return summarize_client_label(ua, client_type)


async def _enforce_rate_limit(
    action: str,
    subject: str,
    limit: int,
    settings: Settings,
    *,
    window_seconds: int | None = None,
) -> None:
    try:
        await AuthRateLimiter(settings).consume(
            action, subject, limit, window_seconds=window_seconds
        )
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except RateLimitUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication protection is temporarily unavailable",
        ) from exc


async def _spend_email_allowance(email: str, request: Request, settings: Settings) -> None:
    """Daily ceilings on identity emails, counted by what was typed, never by whether it exists."""
    await _enforce_rate_limit(
        "identity-email-day-ip",
        _client_ip(request),
        settings.identity_email_daily_per_ip,
        settings,
        window_seconds=86_400,
    )
    await _enforce_rate_limit(
        "identity-email-day-address",
        email.strip().lower(),
        settings.identity_email_daily_per_address,
        settings,
        window_seconds=86_400,
    )


def _require_verification_delivery(settings: Settings) -> None:
    """Fail clearly instead of accepting a request whose email cannot reach a real inbox."""
    if not verification_delivery_ready(settings):
        logger.error("email delivery is not operational; refusing an identity email request")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is temporarily unavailable",
        )


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        path=settings.auth_cookie_path,
    )


def _validate_cookie_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if origin not in settings.cors_origins:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed")


def _resolve_refresh_token(
    request: Request,
    body_token: str | None,
    settings: Settings,
) -> str:
    if body_token:
        return body_token
    cookie_token = request.cookies.get(settings.auth_cookie_name)
    if cookie_token:
        _validate_cookie_origin(request, settings)
        return cookie_token
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token required")


def _token_response(result: AuthResult, settings: Settings, include_refresh: bool) -> TokenResponse:
    return TokenResponse(
        access_token=result.access_token,
        expires_in=settings.access_token_minutes * 60,
        refresh_token=result.refresh_token if include_refresh else None,
        user=user_response(result.user),
    )


@router.get("/email-delivery-status", response_model=EmailDeliveryStatusResponse)
async def email_delivery_status() -> EmailDeliveryStatusResponse:
    """Return non-sensitive transactional email delivery channel status."""
    settings = get_settings()
    return EmailDeliveryStatusResponse(
        email_delivery_mode=settings.email_delivery_mode,
        external_delivery_enabled=settings.email_delivery_mode == "brevo",
    )


@router.get("/verification-status", response_model=VerificationStatusResponse)
async def verification_status(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> VerificationStatusResponse:
    """Report progress of the code this client asked for, identified by its sealed ticket."""
    settings = get_settings()
    raw_ticket = request.headers.get(TICKET_HEADER)
    ticket = open_ticket(settings, raw_ticket)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No verification in progress"
        )
    await _enforce_rate_limit("verification-status", str(ticket.challenge_id), 60, settings)
    progress = await verification_progress(session, settings, ticket)
    return VerificationStatusResponse(
        status=progress.state,
        resend_after_seconds=progress.resend_after_seconds,
        expires_in_seconds=progress.expires_in_seconds,
    )


@router.post(
    "/register",
    response_model=RegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RegistrationResponse:
    settings = get_settings()
    response.headers["X-Adora-Email-Delivery-Mode"] = settings.email_delivery_mode
    subject = privacy_preserving_login_subject(str(payload.email), _client_ip(request))
    await _enforce_rate_limit("register", subject, settings.register_rate_limit, settings)
    await _enforce_rate_limit(
        "register-ip", _client_ip(request), settings.auth_ip_rate_limit, settings
    )
    _require_verification_delivery(settings)
    await _spend_email_allowance(str(payload.email), request, settings)
    service = IdentityService(session, settings)
    try:
        user = await service.register(payload, client_ip=_client_ip(request))
    except DuplicateEmailError as exc:
        # Headers set on `response` are dropped once an exception is raised, so attach them here.
        ticket = await service.resume_pending_registration(payload, client_ip=_client_ip(request))
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
            headers={
                "X-Adora-Email-Delivery-Mode": settings.email_delivery_mode,
                TICKET_HEADER: ticket,
            },
        ) from exc
    response.headers[TICKET_HEADER] = await service.verification_ticket(user.email)
    dispatched = settings.email_delivery_mode == "brevo" or (
        settings.email_delivery_mode == "local_sink" and settings.email_sink_dir is not None
    )
    return RegistrationResponse(
        user=user_response(user),
        verification_dispatched=dispatched,
        email_delivery_mode=settings.email_delivery_mode,
        external_email_delivered=settings.email_delivery_mode == "brevo",
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TokenResponse:
    settings = get_settings()
    subject = privacy_preserving_login_subject(str(payload.email), _client_ip(request))
    await _enforce_rate_limit("login", subject, settings.login_rate_limit, settings)
    await _enforce_rate_limit(
        "login-ip", _client_ip(request), settings.auth_ip_rate_limit, settings
    )
    # Many addresses guessing at one account still meet a ceiling, set high enough that a stranger
    # cannot casually lock the owner out.
    await _enforce_rate_limit(
        "login-acct",
        privacy_preserving_login_subject(str(payload.email), "global"),
        settings.login_rate_limit * 10,
        settings,
    )
    try:
        result = await IdentityService(session, settings).login(
            payload, client_label=_client_label(request, payload.client_type)
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except InactiveAccountError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if payload.client_type == "web":
        _set_refresh_cookie(response, result.refresh_token, settings)
    return _token_response(result, settings, include_refresh=payload.client_type == "mobile")


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TokenResponse:
    settings = get_settings()
    body_token = payload.refresh_token.get_secret_value() if payload.refresh_token else None
    token = _resolve_refresh_token(request, body_token, settings)
    await _enforce_rate_limit(
        "refresh",
        f"{_client_ip(request)}:{token}",
        settings.refresh_rate_limit,
        settings,
    )
    try:
        result = await IdentityService(session, settings).refresh(
            token, client_label=_client_label(request, payload.client_type)
        )
    except InvalidRefreshTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except InactiveAccountError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if payload.client_type == "web":
        _set_refresh_cookie(response, result.refresh_token, settings)
    return _token_response(result, settings, include_refresh=payload.client_type == "mobile")


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: LogoutRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    settings = get_settings()
    body_token = payload.refresh_token.get_secret_value() if payload.refresh_token else None
    token = _resolve_refresh_token(request, body_token, settings)
    await IdentityService(session, settings).logout(token)
    response.delete_cookie(
        settings.auth_cookie_name,
        path=settings.auth_cookie_path,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=settings.auth_cookie_samesite,
    )


@router.post("/verify-email", response_model=VerifyEmailResponse)
async def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> VerifyEmailResponse:
    settings = get_settings()
    await _enforce_rate_limit(
        "verify-email",
        _client_ip(request),
        settings.auth_ip_rate_limit,
        settings,
    )
    try:
        verified_at = await IdentityService(session, settings).verify_email(
            payload.token.get_secret_value()
        )
    except InvalidActionTokenError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except InactiveAccountError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return VerifyEmailResponse(
        verified=True,
        email_verified_at=verified_at,
        message="Địa chỉ email của bạn đã được xác minh thành công.",
    )


@router.post("/verify-email-otp", response_model=VerifyEmailResponse)
async def verify_email_otp(
    payload: VerifyEmailOtpRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    principal: Annotated[CurrentPrincipal | None, Depends(get_optional_principal)] = None,
) -> VerifyEmailResponse:
    settings = get_settings()
    ip = _client_ip(request)
    # Enforce BOTH IP-level and account-level rate limits so creating new challenges cannot bypass.
    await _enforce_rate_limit(
        "verify-email-otp-ip",
        ip,
        settings.auth_ip_rate_limit,
        settings,
    )
    await _enforce_rate_limit(
        "verify-email-otp-acct",
        privacy_preserving_login_subject(str(payload.email), "global"),
        max(8, settings.email_otp_max_attempts + 3),
        settings,
    )
    try:
        verified_at = await IdentityService(session, settings).verify_email_otp(
            str(payload.email),
            payload.otp_code.get_secret_value(),
            expected_user_id=principal.user.id if principal is not None else None,
            ticket=request.headers.get(TICKET_HEADER),
        )
    except OtpAttemptsExceededError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except InvalidOtpError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except InactiveAccountError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return VerifyEmailResponse(
        verified=True,
        email_verified_at=verified_at,
        message="Địa chỉ email của bạn đã được xác minh thành công bằng mã OTP.",
    )


@router.post(
    "/resend-verification-otp",
    response_model=GenericAuthNoticeResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def resend_verification_otp(
    payload: ResendVerificationRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    principal: Annotated[CurrentPrincipal | None, Depends(get_optional_principal)] = None,
) -> GenericAuthNoticeResponse:
    settings = get_settings()
    response.headers["X-Adora-Email-Delivery-Mode"] = settings.email_delivery_mode
    target_email = (
        str(payload.email) if payload.email else (principal.user.email if principal else "")
    )
    subject = privacy_preserving_login_subject(target_email or "anonymous", _client_ip(request))
    await _enforce_rate_limit(
        "resend-verification-otp",
        subject,
        settings.verification_rate_limit,
        settings,
    )
    await _enforce_rate_limit(
        "resend-verification-otp-acct",
        privacy_preserving_login_subject(target_email or "anonymous", "global"),
        settings.verification_rate_limit,
        settings,
    )
    _require_verification_delivery(settings)
    await _spend_email_allowance(target_email or "anonymous", request, settings)
    service = IdentityService(session, settings)
    if principal is not None:
        target_email = principal.user.email
        await service.request_email_verification(
            user_id=principal.user.id, client_ip=_client_ip(request)
        )
    elif payload.email:
        await service.request_email_verification(
            email=str(payload.email), client_ip=_client_ip(request)
        )
    response.headers[TICKET_HEADER] = await service.verification_ticket(
        target_email, request.headers.get(TICKET_HEADER)
    )
    if settings.email_delivery_mode == "brevo":
        notice = (
            "Nếu địa chỉ email này thuộc tài khoản chưa xác minh và đã hết thời gian chờ, "
            "chúng tôi đã gửi mã OTP 6 chữ số mới (mã cũ tự động hết hiệu lực)."
        )
    else:
        notice = (
            "Hệ thống gửi email giao dịch ra bên ngoài hiện chưa được kích hoạt "
            "(đang ở chế độ lưu nội bộ). Mã OTP không được gửi tới hộp thư thật lúc này."
        )
    return GenericAuthNoticeResponse(message=notice)


@router.post("/update-pending-email", response_model=UserResponse)
async def update_pending_email(
    payload: UpdatePendingEmailRequest,
    request: Request,
    response: Response,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> UserResponse:
    settings = get_settings()
    response.headers["X-Adora-Email-Delivery-Mode"] = settings.email_delivery_mode
    await _enforce_rate_limit(
        "update-pending-email",
        f"{principal.user.id}:{_client_ip(request)}",
        settings.verification_rate_limit,
        settings,
    )
    _require_verification_delivery(settings)
    await _spend_email_allowance(str(payload.new_email), request, settings)
    await _enforce_rate_limit(
        "identity-email-day-account",
        str(principal.user.id),
        settings.identity_email_daily_per_address,
        settings,
        window_seconds=86_400,
    )
    service = IdentityService(session, settings)
    try:
        user = await service.update_pending_email(
            principal.user.id,
            payload.current_password.get_secret_value(),
            str(payload.new_email),
            client_ip=_client_ip(request),
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except AlreadyVerifiedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except DuplicateEmailError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InactiveAccountError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    response.headers[TICKET_HEADER] = await service.verification_ticket(
        user.email, request.headers.get(TICKET_HEADER)
    )
    return user_response(user)


@router.post(
    "/resend-verification",
    response_model=GenericAuthNoticeResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
    principal: Annotated[CurrentPrincipal | None, Depends(get_optional_principal)] = None,
) -> GenericAuthNoticeResponse:
    settings = get_settings()
    response.headers["X-Adora-Email-Delivery-Mode"] = settings.email_delivery_mode
    target_email = (
        str(payload.email) if payload.email else (principal.user.email if principal else "")
    )
    subject = privacy_preserving_login_subject(target_email or "anonymous", _client_ip(request))
    await _enforce_rate_limit(
        "resend-verification",
        subject,
        settings.verification_rate_limit,
        settings,
    )
    await _enforce_rate_limit(
        "resend-verification-acct",
        privacy_preserving_login_subject(target_email or "anonymous", "global"),
        settings.verification_rate_limit,
        settings,
    )
    _require_verification_delivery(settings)
    await _spend_email_allowance(target_email or "anonymous", request, settings)
    if principal is not None:
        await IdentityService(session, settings).request_email_verification(
            user_id=principal.user.id, client_ip=_client_ip(request)
        )
    elif payload.email:
        await IdentityService(session, settings).request_email_verification(
            email=str(payload.email), client_ip=_client_ip(request)
        )
    if settings.email_delivery_mode == "brevo":
        notice = (
            "Nếu địa chỉ email này thuộc tài khoản chưa xác minh, "
            "chúng tôi đã gửi liên kết xác minh mới."
        )
    else:
        notice = (
            "Dịch vụ gửi email ra bên ngoài hiện chưa kích hoạt (chế độ lưu nội bộ), "
            "nên không có liên kết xác minh nào được gửi tới hộp thư thật."
        )
    return GenericAuthNoticeResponse(message=notice)


@router.post(
    "/forgot-password",
    response_model=GenericAuthNoticeResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> GenericAuthNoticeResponse:
    settings = get_settings()
    response.headers["X-Adora-Email-Delivery-Mode"] = settings.email_delivery_mode
    subject = privacy_preserving_login_subject(str(payload.email), _client_ip(request))
    await _enforce_rate_limit(
        "forgot-password",
        subject,
        settings.password_reset_rate_limit,
        settings,
    )
    _require_verification_delivery(settings)
    await _spend_email_allowance(str(payload.email), request, settings)
    await IdentityService(session, settings).request_password_reset(
        str(payload.email), client_ip=_client_ip(request)
    )
    if settings.email_delivery_mode == "brevo":
        notice = (
            "Nếu email này gắn với tài khoản ADORA đang hoạt động, "
            "chúng tôi đã gửi hướng dẫn khôi phục mật khẩu."
        )
    else:
        notice = (
            "Yêu cầu đã được ghi nhận nội bộ, nhưng hệ thống gửi email ra bên ngoài "
            "hiện chưa kích hoạt nên thư khôi phục mật khẩu chưa thể gửi tới hộp thư thật."
        )
    return GenericAuthNoticeResponse(message=notice)


@router.post("/reset-password", response_model=GenericAuthNoticeResponse)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> GenericAuthNoticeResponse:
    settings = get_settings()
    await _enforce_rate_limit(
        "reset-password",
        _client_ip(request),
        settings.auth_ip_rate_limit,
        settings,
    )
    try:
        await IdentityService(session, settings).reset_password(
            payload.token.get_secret_value(),
            payload.new_password.get_secret_value(),
        )
    except InvalidActionTokenError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except InactiveAccountError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return GenericAuthNoticeResponse(
        message="Mật khẩu đã được cập nhật và toàn bộ phiên cũ đã thu hồi. Vui lòng đăng nhập lại."
    )


@router.post("/change-password", response_model=TokenResponse)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TokenResponse:
    settings = get_settings()
    await _enforce_rate_limit(
        "change-password",
        str(principal.user.id),
        settings.password_reset_rate_limit,
        settings,
    )
    try:
        result = await IdentityService(session, settings).change_password(
            principal.user.id,
            payload.current_password.get_secret_value(),
            payload.new_password.get_secret_value(),
            client_label=_client_label(request, payload.client_type),
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except PasswordUnchangedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except InactiveAccountError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if payload.client_type == "web":
        _set_refresh_cookie(response, result.refresh_token, settings)
    return _token_response(result, settings, include_refresh=payload.client_type == "mobile")


@router.get("/me", response_model=UserResponse)
async def me(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
) -> UserResponse:
    return user_response(principal.user)
