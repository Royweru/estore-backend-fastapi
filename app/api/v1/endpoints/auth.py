from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps.rate_limit import auth_rate_limit
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_token_id,
)
from app.db.session import get_db_session
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, TokenPayload, UserOut
from app.services.auth import (
    authenticate_user,
    create_refresh_token_record,
    create_user,
    get_refresh_token,
    get_user_by_email,
    get_user_by_id,
    revoke_refresh_token,
    revoke_user_refresh_tokens,
)

router = APIRouter()


def _generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str, csrf_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.access_cookie_name,
        value=access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.access_token_ttl_min * 60,
        domain=settings.cookie_domain,
        path="/",
    )
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_ttl_days * 24 * 60 * 60,
        domain=settings.cookie_domain,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_ttl_days * 24 * 60 * 60,
        domain=settings.cookie_domain,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(settings.access_cookie_name, domain=settings.cookie_domain, path="/")
    response.delete_cookie(settings.refresh_cookie_name, domain=settings.cookie_domain, path="/")
    response.delete_cookie(settings.csrf_cookie_name, domain=settings.cookie_domain, path="/")


def _read_access_cookie(request: Request) -> str:
    settings = get_settings()
    access_token = request.cookies.get(settings.access_cookie_name)
    if not access_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing access token")
    return access_token


def _read_refresh_cookie(request: Request) -> str:
    settings = get_settings()
    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token")
    return refresh_token


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    _: None = Depends(auth_rate_limit),
    session: AsyncSession = Depends(get_db_session),
) -> AuthResponse:
    existing = await get_user_by_email(session, payload.email)
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already in use")

    user = await create_user(
        session,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
    )

    token_id = generate_token_id()
    expires_at = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_ttl_days)
    await create_refresh_token_record(
        session,
        token_id=token_id,
        user_id=user.id,
        expires_at=expires_at,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )

    access_token = create_access_token(user.id, user.role)
    refresh_token = create_refresh_token(user.id, token_id)
    _set_auth_cookies(response, access_token, refresh_token, _generate_csrf_token())

    return AuthResponse(user=UserOut.model_validate(user))


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    _: None = Depends(auth_rate_limit),
    session: AsyncSession = Depends(get_db_session),
) -> AuthResponse:
    user = await authenticate_user(session, payload.email, payload.password)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    token_id = generate_token_id()
    expires_at = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_ttl_days)
    await create_refresh_token_record(
        session,
        token_id=token_id,
        user_id=user.id,
        expires_at=expires_at,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )

    access_token = create_access_token(user.id, user.role)
    refresh_token = create_refresh_token(user.id, token_id)
    _set_auth_cookies(response, access_token, refresh_token, _generate_csrf_token())

    return AuthResponse(user=UserOut.model_validate(user))


@router.post("/refresh", response_model=AuthResponse)
async def refresh_tokens(
    request: Request,
    response: Response,
    _: None = Depends(auth_rate_limit),
    session: AsyncSession = Depends(get_db_session),
) -> AuthResponse:
    raw_token = _read_refresh_cookie(request)

    try:
        decoded = TokenPayload.model_validate(decode_token(raw_token, expected_type="refresh"))
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token") from exc

    if decoded.jti is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    token_record = await get_refresh_token(session, decoded.jti)
    if token_record is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    if token_record.revoked_at is not None or token_record.expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    user = await get_user_by_id(session, decoded.sub)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not available")

    new_token_id = generate_token_id()
    await revoke_refresh_token(session, token_record, replaced_by_token_id=new_token_id)
    expires_at = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_ttl_days)
    await create_refresh_token_record(
        session,
        token_id=new_token_id,
        user_id=user.id,
        expires_at=expires_at,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )

    access_token = create_access_token(user.id, user.role)
    refresh_token = create_refresh_token(user.id, new_token_id)
    _set_auth_cookies(response, access_token, refresh_token, _generate_csrf_token())

    return AuthResponse(user=UserOut.model_validate(user))


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    refresh = request.cookies.get(get_settings().refresh_cookie_name)
    if refresh:
        try:
            decoded = TokenPayload.model_validate(decode_token(refresh, expected_type="refresh"))
            if decoded.jti:
                token_record = await get_refresh_token(session, decoded.jti)
                if token_record and token_record.revoked_at is None:
                    await revoke_refresh_token(session, token_record)
        except JWTError:
            pass

    _clear_auth_cookies(response)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserOut)
async def me(request: Request, session: AsyncSession = Depends(get_db_session)) -> UserOut:
    raw_token = _read_access_cookie(request)
    try:
        decoded = TokenPayload.model_validate(decode_token(raw_token, expected_type="access"))
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token") from exc

    user = await get_user_by_id(session, decoded.sub)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not available")

    return UserOut.model_validate(user)


@router.post("/logout-all", status_code=status.HTTP_200_OK)
async def logout_all_sessions(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    raw_token = _read_access_cookie(request)
    try:
        decoded = TokenPayload.model_validate(decode_token(raw_token, expected_type="access"))
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token") from exc

    await revoke_user_refresh_tokens(session, decoded.sub)
    _clear_auth_cookies(response)
    return {"status": "logged_out_all"}
