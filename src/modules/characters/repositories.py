from typing import TYPE_CHECKING

from sqlalchemy import select

from src.core.types.repositories import BaseRepository
from src.modules.characters.dto import PlayerCharacterCreateDTO, PlayerCharacterReadDTO
from src.modules.characters.models import PlayerCharacter

if TYPE_CHECKING:
    import uuid


class PlayerCharacterRepository(
    BaseRepository[PlayerCharacter, PlayerCharacterCreateDTO, PlayerCharacterReadDTO],
):
    _model = PlayerCharacter
    _create_dto = PlayerCharacterCreateDTO
    _read_dto = PlayerCharacterReadDTO
    _default_order_by = (PlayerCharacter.created_at,)

    async def get_by_user_id(self, user_id: uuid.UUID) -> PlayerCharacter | None:
        query = select(PlayerCharacter).where(PlayerCharacter.user_id == user_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_display_name(self, name: str) -> PlayerCharacter | None:
        query = select(PlayerCharacter).where(PlayerCharacter.display_name == name)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()
