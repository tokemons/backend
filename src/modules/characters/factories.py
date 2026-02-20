from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.characters.repositories import PlayerCharacterRepository
from src.modules.characters.services import PlayerCharacterService
from src.modules.maps.repositories import MapRepository


def create_character_service(session: AsyncSession) -> PlayerCharacterService:
    return PlayerCharacterService(
        character_repo=PlayerCharacterRepository(session),
        map_repo=MapRepository(session),
    )
