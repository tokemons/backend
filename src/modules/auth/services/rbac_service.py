import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import NotFoundError
from src.modules.auth.models import Role, UserRole
from src.modules.auth.repositories import RoleRepository, UserRepository


class RBACService:
    def __init__(
        self,
        session: AsyncSession,
        user_repo: UserRepository,
        role_repo: RoleRepository,
    ) -> None:
        self._session = session
        self._user_repo = user_repo
        self._role_repo = role_repo

    async def _get_role(self, role_slug: str) -> Role:
        role = await self._role_repo.get_by_slug(role_slug)
        if role is None:
            msg = f"Role '{role_slug}' not found"
            raise NotFoundError(msg)
        return role

    async def assign_role(self, user_id: uuid.UUID, role_slug: str) -> None:
        role = await self._get_role(role_slug)
        user = await self._user_repo.get_by_id_or_raise(user_id)

        # Idempotent: skip if already assigned
        if role_slug in user.role_slugs:
            return

        user_role = UserRole(user_id=user_id, role_id=role.id)
        self._session.add(user_role)
        await self._session.flush()

    async def revoke_role(self, user_id: uuid.UUID, role_slug: str) -> None:
        role = await self._get_role(role_slug)

        stmt = delete(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.role_id == role.id,
        )
        result = await self._session.execute(stmt)
        if result.rowcount == 0:  # type: ignore[attr-defined]
            msg = f"User does not have role '{role_slug}'"
            raise NotFoundError(msg)
        await self._session.flush()

    async def revoke_role_by_id(self, user_id: uuid.UUID, role_id: uuid.UUID) -> None:
        stmt = delete(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.role_id == role_id,
        )
        result = await self._session.execute(stmt)
        if result.rowcount == 0:  # type: ignore[attr-defined]
            msg = "User does not have this role"
            raise NotFoundError(msg)
        await self._session.flush()

    async def get_user_permissions(self, user_id: uuid.UUID) -> list[str]:
        user = await self._user_repo.get_by_id_or_raise(user_id)
        return user.permission_slugs
