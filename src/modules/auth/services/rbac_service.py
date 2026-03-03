from typing import TYPE_CHECKING

from sqlalchemy import delete

from src.core.exceptions import NotFoundError
from src.modules.auth.models import Role, UserRole
from src.modules.auth.repositories import RoleRepository, UserRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession


async def _get_role(session: AsyncSession, role_slug: str) -> Role:
    role_repo = RoleRepository(session)
    role = await role_repo.get_by_slug(role_slug)
    if role is None:
        msg = f"Role '{role_slug}' not found"
        raise NotFoundError(msg)
    return role


async def assign_role(session: AsyncSession, user_id: uuid.UUID, role_slug: str) -> None:
    role = await _get_role(session, role_slug)
    user_repo = UserRepository(session)
    user = await user_repo.get_by_id_or_raise(user_id, "User not found")

    if role_slug in user.role_slugs:
        return

    user_role = UserRole(user_id=user_id, role_id=role.id)
    session.add(user_role)
    await session.flush()


async def revoke_role(session: AsyncSession, user_id: uuid.UUID, role_slug: str) -> None:
    role = await _get_role(session, role_slug)

    stmt = delete(UserRole).where(
        UserRole.user_id == user_id,
        UserRole.role_id == role.id,
    )
    result = await session.execute(stmt)
    if result.rowcount == 0:  # type: ignore[attr-defined]
        msg = f"User does not have role '{role_slug}'"
        raise NotFoundError(msg)
    await session.flush()


async def revoke_role_by_id(session: AsyncSession, user_id: uuid.UUID, role_id: uuid.UUID) -> None:
    stmt = delete(UserRole).where(
        UserRole.user_id == user_id,
        UserRole.role_id == role_id,
    )
    result = await session.execute(stmt)
    if result.rowcount == 0:  # type: ignore[attr-defined]
        msg = "User does not have this role"
        raise NotFoundError(msg)
    await session.flush()


async def get_user_permissions(session: AsyncSession, user_id: uuid.UUID) -> list[str]:
    user_repo = UserRepository(session)
    user = await user_repo.get_by_id_or_raise(user_id, "User not found")
    return user.permission_slugs
