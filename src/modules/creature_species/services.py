from math import floor
from typing import TYPE_CHECKING

from src.core.exceptions import ConflictError, NotFoundError
from src.core.types.repositories import PaginatedResult, apply_update
from src.modules.creature_species.constants import NATURE_MODIFIERS
from src.modules.creature_species.dto import (
    CreatureSpeciesCreateDTO,
    CreatureSpeciesReadDTO,
    CreatureSpeciesUpdateDTO,
)
from src.modules.creature_species.repositories import CreatureSpeciesRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession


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


async def create_species(session: AsyncSession, data: CreatureSpeciesCreateDTO) -> CreatureSpeciesReadDTO:
    repo = CreatureSpeciesRepository(session)
    existing = await repo.get_by_slug(data.slug)
    if existing is not None:
        msg = f"Species with slug '{data.slug}' already exists"
        raise ConflictError(msg)

    existing_num = await repo.get_by_pokedex_number(data.pokedex_number)
    if existing_num is not None:
        msg = f"Species with pokedex number {data.pokedex_number} already exists"
        raise ConflictError(msg)

    return await repo.save(data)


async def get_species_by_id(session: AsyncSession, species_id: uuid.UUID) -> CreatureSpeciesReadDTO:
    repo = CreatureSpeciesRepository(session)
    instance = await repo.get_by_id_or_raise(species_id, "Species not found")
    return CreatureSpeciesReadDTO.model_validate(instance)


async def get_species_by_slug(session: AsyncSession, slug: str) -> CreatureSpeciesReadDTO:
    repo = CreatureSpeciesRepository(session)
    instance = await repo.get_by_slug(slug)
    if instance is None:
        msg = f"Species with slug '{slug}' not found"
        raise NotFoundError(msg)
    return CreatureSpeciesReadDTO.model_validate(instance)


async def get_species_paginated(
    session: AsyncSession,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[CreatureSpeciesReadDTO]:
    repo = CreatureSpeciesRepository(session)
    return await repo.get_paginated(limit=limit, offset=offset)


async def update_species(
    session: AsyncSession,
    species_id: uuid.UUID,
    data: CreatureSpeciesUpdateDTO,
) -> CreatureSpeciesReadDTO:
    repo = CreatureSpeciesRepository(session)
    instance = await repo.get_by_id_or_raise(species_id, "Species not found")
    apply_update(instance, data)
    return await repo.save(instance)


async def delete_species(session: AsyncSession, species_id: uuid.UUID) -> None:
    repo = CreatureSpeciesRepository(session)
    instance = await repo.get_by_id_or_raise(species_id, "Species not found")
    await repo.delete(instance)
