import uuid
from math import floor

from src.core.exceptions import ConflictError, NotFoundError
from src.core.types.repositories import PaginatedResult
from src.modules.creature_species.constants import NATURE_MODIFIERS
from src.modules.creature_species.dto import (
    CreatureSpeciesCreateDTO,
    CreatureSpeciesReadDTO,
    CreatureSpeciesUpdateDTO,
)
from src.modules.creature_species.repositories import CreatureSpeciesRepository


class StatCalculator:
    @staticmethod
    def calculate_stat(
        base: int,
        iv: int,
        ev: int,
        level: int,
        nature_modifier: float,
    ) -> int:
        """Calculate a non-HP stat value using the standard formula."""
        return floor(((2 * base + iv + floor(ev / 4)) * level / 100 + 5) * nature_modifier)

    @staticmethod
    def calculate_max_hp(base: int, iv: int, ev: int, level: int) -> int:
        """Calculate HP stat value using the HP formula."""
        return floor((2 * base + iv + floor(ev / 4)) * level / 100) + level + 10

    @staticmethod
    def get_nature_modifier(nature: str, stat: str) -> float:
        """Get nature modifier for a given stat. HP is always neutral."""
        if stat == "hp":
            return 1.0
        modifiers = NATURE_MODIFIERS.get(nature)
        if modifiers is None:
            return 1.0
        boost, drop = modifiers
        if boost == stat:
            return 1.1
        if drop == stat:
            return 0.9
        return 1.0


class CreatureSpeciesService:
    def __init__(
        self,
        species_repo: CreatureSpeciesRepository,
    ) -> None:
        self._species_repo = species_repo

    async def create(self, data: CreatureSpeciesCreateDTO) -> CreatureSpeciesReadDTO:
        existing = await self._species_repo.get_by_slug(data.slug)
        if existing is not None:
            msg = f"Species with slug '{data.slug}' already exists"
            raise ConflictError(msg)

        existing_num = await self._species_repo.get_by_pokedex_number(data.pokedex_number)
        if existing_num is not None:
            msg = f"Species with pokedex number {data.pokedex_number} already exists"
            raise ConflictError(msg)

        return await self._species_repo.save(data)

    async def get_by_id(self, species_id: uuid.UUID) -> CreatureSpeciesReadDTO:
        instance = await self._species_repo.get_by_id(species_id)
        if instance is None:
            msg = "Species not found"
            raise NotFoundError(msg)
        return CreatureSpeciesReadDTO.model_validate(instance)

    async def get_by_slug(self, slug: str) -> CreatureSpeciesReadDTO:
        instance = await self._species_repo.get_by_slug(slug)
        if instance is None:
            msg = f"Species with slug '{slug}' not found"
            raise NotFoundError(msg)
        return CreatureSpeciesReadDTO.model_validate(instance)

    async def get_paginated(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[CreatureSpeciesReadDTO]:
        return await self._species_repo.get_paginated(limit=limit, offset=offset)

    async def update(
        self,
        species_id: uuid.UUID,
        data: CreatureSpeciesUpdateDTO,
    ) -> CreatureSpeciesReadDTO:
        instance = await self._species_repo.get_by_id(species_id)
        if instance is None:
            msg = "Species not found"
            raise NotFoundError(msg)

        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(instance, field, value)

        return await self._species_repo.save(instance)

    async def delete(self, species_id: uuid.UUID) -> None:
        instance = await self._species_repo.get_by_id(species_id)
        if instance is None:
            msg = "Species not found"
            raise NotFoundError(msg)
        await self._species_repo.delete(instance)
