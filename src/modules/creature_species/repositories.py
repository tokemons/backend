import uuid

from sqlalchemy import select

from src.core.types.repositories import BaseRepository
from src.modules.creature_species.dto import (
    AbilityCreateDTO,
    AbilityReadDTO,
    CreatureSpeciesCreateDTO,
    CreatureSpeciesReadDTO,
)
from src.modules.creature_species.models import Ability, CreatureSpecies


class CreatureSpeciesRepository(
    BaseRepository[CreatureSpecies, CreatureSpeciesCreateDTO, CreatureSpeciesReadDTO],
):
    _model = CreatureSpecies
    _create_dto = CreatureSpeciesCreateDTO
    _read_dto = CreatureSpeciesReadDTO

    async def get_by_id(self, species_id: uuid.UUID) -> CreatureSpecies | None:
        query = select(CreatureSpecies).where(CreatureSpecies.id == species_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> CreatureSpecies | None:
        query = select(CreatureSpecies).where(CreatureSpecies.slug == slug)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_pokedex_number(self, number: int) -> CreatureSpecies | None:
        query = select(CreatureSpecies).where(CreatureSpecies.pokedex_number == number)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def delete(self, model: CreatureSpecies) -> None:
        await self._session.delete(model)
        await self._session.flush()


class AbilityRepository(
    BaseRepository[Ability, AbilityCreateDTO, AbilityReadDTO],
):
    _model = Ability
    _create_dto = AbilityCreateDTO
    _read_dto = AbilityReadDTO

    async def get_by_slug(self, slug: str) -> Ability | None:
        query = select(Ability).where(Ability.slug == slug)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()
