from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.creature_species.repositories import CreatureSpeciesRepository
from src.modules.creature_species.services import CreatureSpeciesService


def create_species_service(session: AsyncSession) -> CreatureSpeciesService:
    return CreatureSpeciesService(
        species_repo=CreatureSpeciesRepository(session),
    )
