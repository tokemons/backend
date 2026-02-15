import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import NotFoundError
from src.modules.auth.models import User
from src.modules.auth.repositories import UserRepository


class BanService:
    def __init__(self, session: AsyncSession, user_repo: UserRepository) -> None:
        self._session = session
        self._user_repo = user_repo

    async def _get_user(self, user_id: uuid.UUID) -> User:
        user = await self._user_repo.get_by_id(user_id)
        if user is None:
            msg = "User not found"
            raise NotFoundError(msg)
        return user

    async def ban_user(
        self,
        user_id: uuid.UUID,
        reason: str,
        duration_hours: int | None = None,
    ) -> User:
        user = await self._get_user(user_id)

        user.is_banned = True
        user.ban_reason = reason
        user.banned_until = (
            datetime.now(tz=UTC) + timedelta(hours=duration_hours) if duration_hours is not None else None
        )
        await self._session.flush()
        return user

    async def unban_user(self, user_id: uuid.UUID) -> User:
        user = await self._get_user(user_id)

        user.is_banned = False
        user.banned_until = None
        user.ban_reason = None
        await self._session.flush()
        return user
