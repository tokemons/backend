import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.core.exceptions import NotFoundError
from src.core.types.repositories import BaseRepository
from src.modules.auth.dto import UserCreateDTO, UserReadDTO
from src.modules.auth.models import Permission, Role, User

_user_eager_options: list[Any] = [
    selectinload(User.roles).selectinload(Role.permissions),
]


class UserRepository(BaseRepository[User, UserCreateDTO, UserReadDTO]):
    _model = User
    _create_dto = UserCreateDTO
    _read_dto = UserReadDTO

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        query = select(User).where(User.id == user_id).options(*_user_eager_options)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_id_or_raise(self, user_id: uuid.UUID) -> User:
        user = await self.get_by_id(user_id)
        if user is None:
            msg = "User not found"
            raise NotFoundError(msg)
        return user

    async def get_by_public_key(self, public_key: str) -> User | None:
        query = select(User).where(User.public_key == public_key).options(*_user_eager_options)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        query = select(User).where(User.telegram_id == telegram_id).options(*_user_eager_options)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_wallet_address(self, address: str) -> User | None:
        query = select(User).where(User.wallet_addresses.contains([address])).options(*_user_eager_options)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()


class RoleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_slug(self, slug: str) -> Role | None:
        query = select(Role).where(Role.slug == slug).options(selectinload(Role.permissions))
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_id(self, role_id: uuid.UUID) -> Role | None:
        query = select(Role).where(Role.id == role_id).options(selectinload(Role.permissions))
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_all_roles(self) -> list[Role]:
        query = select(Role).options(selectinload(Role.permissions))
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_permissions_for_role(self, role_id: uuid.UUID) -> list[str]:
        query = select(Permission.slug).join(Permission.roles).where(Role.id == role_id)
        result = await self._session.execute(query)
        return list(result.scalars().all())
