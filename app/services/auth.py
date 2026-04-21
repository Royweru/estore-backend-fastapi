from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.models import RefreshToken, User, UserRole


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    statement = select(User).where(User.email == email.lower())
    result = await session.execute(statement)
    return result.scalar_one_or_none()


async def get_user_by_id(session: AsyncSession, user_id: str) -> User | None:
    statement = select(User).where(User.id == user_id)
    result = await session.execute(statement)
    return result.scalar_one_or_none()


async def create_user(
    session: AsyncSession,
    email: str,
    password: str,
    full_name: str | None,
    role: UserRole = UserRole.customer,
) -> User:
    user = User(
        email=email.lower(),
        password_hash=hash_password(password),
        full_name=full_name,
        role=role,
        is_active=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def authenticate_user(session: AsyncSession, email: str, password: str) -> User | None:
    user = await get_user_by_email(session, email)
    if user is None:
        return None
    if not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


async def create_refresh_token_record(
    session: AsyncSession,
    token_id: str,
    user_id: str,
    expires_at: datetime,
    user_agent: str | None,
    ip_address: str | None,
) -> RefreshToken:
    token = RefreshToken(
        id=token_id,
        user_id=user_id,
        expires_at=expires_at,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    session.add(token)
    await session.commit()
    await session.refresh(token)
    return token


async def get_refresh_token(session: AsyncSession, token_id: str) -> RefreshToken | None:
    statement = select(RefreshToken).where(RefreshToken.id == token_id)
    result = await session.execute(statement)
    return result.scalar_one_or_none()


async def revoke_refresh_token(
    session: AsyncSession,
    token: RefreshToken,
    replaced_by_token_id: str | None = None,
) -> None:
    token.revoked_at = datetime.now(UTC)
    token.replaced_by_token_id = replaced_by_token_id
    await session.commit()


async def revoke_user_refresh_tokens(session: AsyncSession, user_id: str) -> None:
    statement = select(RefreshToken).where(
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
    )
    rows = await session.execute(statement)
    tokens = list(rows.scalars().all())
    if not tokens:
        return
    now = datetime.now(UTC)
    for token in tokens:
        token.revoked_at = now
    await session.commit()
