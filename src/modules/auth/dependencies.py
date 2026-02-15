import uuid
from collections.abc import AsyncGenerator
from typing import Annotated

from dependency_injector.wiring import Provide, inject
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.dependencies.containers import Container
from src.core.exceptions import AuthenticationError, ForbiddenError
from src.db.session import AsyncSessionMaker
from src.modules.auth.factories import create_jwt_service
from src.modules.auth.models import User
from src.modules.auth.repositories import UserRepository


@inject
async def get_db_session(
    db_session_maker: Annotated[AsyncSessionMaker, Depends(Provide[Container.db_session_maker])],
) -> AsyncGenerator[AsyncSession]:
    async with db_session_maker as session:
        yield session


DBSession = Annotated[AsyncSession, Depends(get_db_session)]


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


async def _resolve_user_from_token(token: str, session: AsyncSession) -> User:
    jwt_service = create_jwt_service()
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


async def get_current_user(
    request: Request,
    session: DBSession,
) -> User:
    token = _extract_token(request)
    if token is None:
        msg = "No authentication token provided"
        raise AuthenticationError(msg)

    return await _resolve_user_from_token(token, session)


async def get_optional_user(
    request: Request,
    session: DBSession,
) -> User | None:
    token = _extract_token(request)
    if token is None:
        return None

    try:
        return await _resolve_user_from_token(token, session)
    except (AuthenticationError, ForbiddenError):
        return None


def require_permission(user: User, permission: str) -> None:
    if permission not in user.permission_slugs:
        msg = f"Missing required permission: {permission}"
        raise ForbiddenError(msg)


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(get_optional_user)]
