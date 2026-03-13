from math import floor
from typing import TYPE_CHECKING

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.repositories import PaginatedResult, apply_update
from src.modules.creature_species.constants import HIDDEN_ABILITY_SLOT, NATURE_MODIFIERS, LearnMethod
from src.modules.creature_species.dto import (
    AbilityCreateDTO,
    AbilityReadDTO,
    AbilityUpdateDTO,
    CreatureSpeciesCreateDTO,
    CreatureSpeciesReadDTO,
    CreatureSpeciesUpdateDTO,
    MoveCreateDTO,
    MoveReadDTO,
    MoveUpdateDTO,
    SpeciesAbilityPoolCreateDTO,
    SpeciesAbilityPoolReadDTO,
    SpeciesAbilityPoolSaveDTO,
    SpeciesLearnsetCreateDTO,
    SpeciesLearnsetReadDTO,
    SpeciesLearnsetSaveDTO,
)
from src.modules.creature_species.repositories import (
    AbilityRepository,
    CreatureSpeciesRepository,
    MoveRepository,
    SpeciesAbilityPoolRepository,
    SpeciesLearnsetRepository,
)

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


# ── Species CRUD ─────────────────────────────────────────


async def create_species(session: "AsyncSession", data: CreatureSpeciesCreateDTO) -> CreatureSpeciesReadDTO:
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


async def get_species_by_id(session: "AsyncSession", species_id: "uuid.UUID") -> CreatureSpeciesReadDTO:
    repo = CreatureSpeciesRepository(session)
    instance = await repo.get_by_id_or_raise(species_id, "Species not found")
    return CreatureSpeciesReadDTO.model_validate(instance)


async def get_species_by_slug(session: "AsyncSession", slug: str) -> CreatureSpeciesReadDTO:
    repo = CreatureSpeciesRepository(session)
    instance = await repo.get_by_slug(slug)
    if instance is None:
        msg = f"Species with slug '{slug}' not found"
        raise NotFoundError(msg)
    return CreatureSpeciesReadDTO.model_validate(instance)


async def get_species_paginated(
    session: "AsyncSession",
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[CreatureSpeciesReadDTO]:
    repo = CreatureSpeciesRepository(session)
    return await repo.get_paginated(limit=limit, offset=offset)


async def update_species(
    session: "AsyncSession",
    species_id: "uuid.UUID",
    data: CreatureSpeciesUpdateDTO,
) -> CreatureSpeciesReadDTO:
    repo = CreatureSpeciesRepository(session)
    instance = await repo.get_by_id_or_raise(species_id, "Species not found")
    apply_update(instance, data)
    return await repo.save(instance)


async def delete_species(session: "AsyncSession", species_id: "uuid.UUID") -> None:
    repo = CreatureSpeciesRepository(session)
    instance = await repo.get_by_id_or_raise(species_id, "Species not found")
    await repo.delete(instance)


# ── Move CRUD ────────────────────────────────────────────


async def create_move(session: "AsyncSession", data: MoveCreateDTO) -> MoveReadDTO:
    repo = MoveRepository(session)
    existing = await repo.get_by_slug(data.slug)
    if existing is not None:
        msg = f"Move with slug '{data.slug}' already exists"
        raise ConflictError(msg)
    return await repo.save(data)


async def get_move_by_id(session: "AsyncSession", move_id: "uuid.UUID") -> MoveReadDTO:
    repo = MoveRepository(session)
    instance = await repo.get_by_id_or_raise(move_id, "Move not found")
    return MoveReadDTO.model_validate(instance)


async def get_move_by_slug(session: "AsyncSession", slug: str) -> MoveReadDTO:
    repo = MoveRepository(session)
    instance = await repo.get_by_slug(slug)
    if instance is None:
        msg = f"Move with slug '{slug}' not found"
        raise NotFoundError(msg)
    return MoveReadDTO.model_validate(instance)


async def get_moves_paginated(
    session: "AsyncSession",
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[MoveReadDTO]:
    repo = MoveRepository(session)
    return await repo.get_paginated(limit=limit, offset=offset)


async def update_move(
    session: "AsyncSession",
    move_id: "uuid.UUID",
    data: MoveUpdateDTO,
) -> MoveReadDTO:
    repo = MoveRepository(session)
    instance = await repo.get_by_id_or_raise(move_id, "Move not found")
    apply_update(instance, data)
    return await repo.save(instance)


async def delete_move(session: "AsyncSession", move_id: "uuid.UUID") -> None:
    repo = MoveRepository(session)
    instance = await repo.get_by_id_or_raise(move_id, "Move not found")
    await repo.delete(instance)


# ── Ability CRUD ─────────────────────────────────────────


async def create_ability(session: "AsyncSession", data: AbilityCreateDTO) -> AbilityReadDTO:
    repo = AbilityRepository(session)
    existing = await repo.get_by_slug(data.slug)
    if existing is not None:
        msg = f"Ability with slug '{data.slug}' already exists"
        raise ConflictError(msg)
    return await repo.save(data)


async def get_ability_by_id(session: "AsyncSession", ability_id: "uuid.UUID") -> AbilityReadDTO:
    repo = AbilityRepository(session)
    instance = await repo.get_by_id_or_raise(ability_id, "Ability not found")
    return AbilityReadDTO.model_validate(instance)


async def get_ability_by_slug(session: "AsyncSession", slug: str) -> AbilityReadDTO:
    repo = AbilityRepository(session)
    instance = await repo.get_by_slug(slug)
    if instance is None:
        msg = f"Ability with slug '{slug}' not found"
        raise NotFoundError(msg)
    return AbilityReadDTO.model_validate(instance)


async def get_abilities_paginated(
    session: "AsyncSession",
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[AbilityReadDTO]:
    repo = AbilityRepository(session)
    return await repo.get_paginated(limit=limit, offset=offset)


async def update_ability(
    session: "AsyncSession",
    ability_id: "uuid.UUID",
    data: AbilityUpdateDTO,
) -> AbilityReadDTO:
    repo = AbilityRepository(session)
    instance = await repo.get_by_id_or_raise(ability_id, "Ability not found")
    apply_update(instance, data)
    return await repo.save(instance)


async def delete_ability(session: "AsyncSession", ability_id: "uuid.UUID") -> None:
    repo = AbilityRepository(session)
    instance = await repo.get_by_id_or_raise(ability_id, "Ability not found")
    await repo.delete(instance)


# ── Species Ability Pool ─────────────────────────────────


async def get_species_ability_pool(
    session: "AsyncSession",
    species_id: "uuid.UUID",
) -> list[SpeciesAbilityPoolReadDTO]:
    species_repo = CreatureSpeciesRepository(session)
    await species_repo.get_by_id_or_raise(species_id, "Species not found")
    pool_repo = SpeciesAbilityPoolRepository(session)
    return await pool_repo.get_by_species(species_id)


async def add_ability_to_species(
    session: "AsyncSession",
    species_id: "uuid.UUID",
    data: SpeciesAbilityPoolCreateDTO,
) -> SpeciesAbilityPoolReadDTO:
    species_repo = CreatureSpeciesRepository(session)
    await species_repo.get_by_id_or_raise(species_id, "Species not found")

    ability_repo = AbilityRepository(session)
    await ability_repo.get_by_id_or_raise(data.ability_id, "Ability not found")

    pool_repo = SpeciesAbilityPoolRepository(session)

    # BR-ABL-004: no duplicate ability for species
    existing_ability = await pool_repo.get_by_species_and_ability(species_id, data.ability_id)
    if existing_ability is not None:
        msg = "Ability already assigned to this species"
        raise ConflictError(msg)

    # Check no duplicate slot
    existing_slot = await pool_repo.get_by_species_and_slot(species_id, data.slot)
    if existing_slot is not None:
        msg = f"Slot {data.slot} already occupied for this species"
        raise ConflictError(msg)

    # BR-ABL-002: slot 2 → is_hidden=True
    is_hidden = data.slot == HIDDEN_ABILITY_SLOT

    save_dto = SpeciesAbilityPoolSaveDTO(
        species_id=species_id,
        ability_id=data.ability_id,
        slot=data.slot,
        is_hidden=is_hidden,
    )
    return await pool_repo.save(save_dto)


async def remove_ability_from_species(
    session: "AsyncSession",
    species_id: "uuid.UUID",
    ability_id: "uuid.UUID",
) -> None:
    pool_repo = SpeciesAbilityPoolRepository(session)
    instance = await pool_repo.get_by_species_and_ability(species_id, ability_id)
    if instance is None:
        msg = "Ability not found in species pool"
        raise NotFoundError(msg)
    await pool_repo.delete(instance)


# ── Species Learnset ─────────────────────────────────────


async def get_species_learnset(
    session: "AsyncSession",
    species_id: "uuid.UUID",
) -> list[SpeciesLearnsetReadDTO]:
    species_repo = CreatureSpeciesRepository(session)
    await species_repo.get_by_id_or_raise(species_id, "Species not found")
    learnset_repo = SpeciesLearnsetRepository(session)
    return await learnset_repo.get_by_species(species_id)


async def add_learnset_entry(
    session: "AsyncSession",
    species_id: "uuid.UUID",
    data: SpeciesLearnsetCreateDTO,
) -> SpeciesLearnsetReadDTO:
    species_repo = CreatureSpeciesRepository(session)
    await species_repo.get_by_id_or_raise(species_id, "Species not found")

    move_repo = MoveRepository(session)
    await move_repo.get_by_id_or_raise(data.move_id, "Move not found")

    # BR-ABL-008: level_up requires level_required
    if data.learn_method == LearnMethod.LEVEL_UP and data.level_required is None:
        msg = "level_required is required for level_up learn method"
        raise AppValidationError(msg)

    # BR-ABL-009: egg/tutor/tm must not have level_required
    if data.learn_method != LearnMethod.LEVEL_UP and data.level_required is not None:
        msg = "level_required must be null for non-level_up learn methods"
        raise AppValidationError(msg)

    learnset_repo = SpeciesLearnsetRepository(session)

    # BR-ABL-007: unique (species, move, method)
    existing = await learnset_repo.get_by_species_and_move_and_method(
        species_id,
        data.move_id,
        data.learn_method,
    )
    if existing is not None:
        msg = "Learnset entry already exists for this species, move, and method"
        raise ConflictError(msg)

    save_dto = SpeciesLearnsetSaveDTO(
        species_id=species_id,
        move_id=data.move_id,
        learn_method=data.learn_method,
        level_required=data.level_required,
    )
    return await learnset_repo.save(save_dto)


async def batch_add_learnset(
    session: "AsyncSession",
    species_id: "uuid.UUID",
    entries: list[SpeciesLearnsetCreateDTO],
) -> list[SpeciesLearnsetReadDTO]:
    species_repo = CreatureSpeciesRepository(session)
    await species_repo.get_by_id_or_raise(species_id, "Species not found")

    results: list[SpeciesLearnsetReadDTO] = []
    for entry in entries:
        result = await add_learnset_entry(session, species_id, entry)
        results.append(result)
    return results


async def remove_learnset_entry(
    session: "AsyncSession",
    species_id: "uuid.UUID",
    entry_id: "uuid.UUID",
) -> None:
    learnset_repo = SpeciesLearnsetRepository(session)
    instance = await learnset_repo.get_by_id(entry_id)
    if instance is None or instance.species_id != species_id:
        msg = "Learnset entry not found"
        raise NotFoundError(msg)
    await learnset_repo.delete(instance)
