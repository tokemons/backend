import uuid
from typing import TYPE_CHECKING

from src.core.exceptions import AuthenticationError, ForbiddenError
from src.modules.auth.repositories import UserRepository

if TYPE_CHECKING:
    from fastapi import Request
    from sqlalchemy.ext.asyncio import AsyncSession

    from src.modules.auth.models import User
    from src.modules.auth.services.jwt_service import JWTService


def _extract_token(request: Request) -> str | None:
    token = request.cookies.get("access_token")
    if token:
        return token
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header[len("Bearer ") :]
    return None


async def _check_and_clear_expired_ban(user: User, session: AsyncSession) -> None:
    if user.clear_expired_ban():
        await session.flush()


async def _resolve_user_from_token(token: str, session: AsyncSession, jwt_service: JWTService) -> User:
    payload = jwt_service.validate_token(token, expected_type="access")

    sub = payload.get("sub")
    if not isinstance(sub, str):
        msg = "Invalid token payload"
        raise AuthenticationError(msg)

    user_repo = UserRepository(session)
    user = await user_repo.get_by_id(uuid.UUID(sub))

    if user is None:
        msg = "User not found"
        raise AuthenticationError(msg)

    await _check_and_clear_expired_ban(user, session)
    return user


async def resolve_current_user(
    request: Request,
    session: AsyncSession,
    jwt_service: JWTService,
) -> User:
    token = _extract_token(request)
    if token is None:
        msg = "No authentication token provided"
        raise AuthenticationError(msg)

    return await _resolve_user_from_token(token, session, jwt_service)


async def resolve_optional_user(
    request: Request,
    session: AsyncSession,
    jwt_service: JWTService,
) -> User | None:
    token = _extract_token(request)
    if token is None:
        return None

    try:
        return await _resolve_user_from_token(token, session, jwt_service)
    except AuthenticationError, ForbiddenError:
        return None


def require_permission(user: User, permission: str) -> None:
    if permission not in user.permission_slugs:
        msg = f"Missing required permission: {permission}"
        raise ForbiddenError(msg)
