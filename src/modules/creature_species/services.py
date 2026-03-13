from collections import defaultdict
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
    EvolutionChainDTO,
    EvolutionChainNodeDTO,
    EvolutionTriggerInfoDTO,
    MoveCreateDTO,
    MoveReadDTO,
    MoveUpdateDTO,
    SpeciesAbilityPoolCreateDTO,
    SpeciesAbilityPoolReadDTO,
    SpeciesAbilityPoolSaveDTO,
    SpeciesLearnsetCreateDTO,
    SpeciesLearnsetDetailedReadDTO,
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

    from src.modules.creature_species.models import CreatureSpecies
    from src.modules.evolution.models import EvolutionTrigger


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
) -> list[SpeciesLearnsetDetailedReadDTO]:
    species_repo = CreatureSpeciesRepository(session)
    await species_repo.get_by_id_or_raise(species_id, "Species not found")
    learnset_repo = SpeciesLearnsetRepository(session)
    entries = await learnset_repo.get_by_species(species_id)

    move_ids = {e.move_id for e in entries}
    move_repo = MoveRepository(session)
    moves = await move_repo.get_by_ids(move_ids)
    move_map: dict["uuid.UUID", MoveReadDTO] = {m.id: MoveReadDTO.model_validate(m) for m in moves}

    return [
        SpeciesLearnsetDetailedReadDTO(
            id=e.id,
            species_id=e.species_id,
            move=move_map[e.move_id],
            learn_method=e.learn_method,
            level_required=e.level_required,
        )
        for e in entries
    ]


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


# ── Evolution Chain ─────────────────────────────────────

MAX_CHAIN_DEPTH = 10


def _build_chain_node(
    sid: "uuid.UUID",
    trigger: "EvolutionTrigger | None",
    forward_map: "dict[uuid.UUID, list[tuple[uuid.UUID, EvolutionTrigger]]]",
    species_map: "dict[uuid.UUID, CreatureSpecies]",
    queried_id: "uuid.UUID",
) -> EvolutionChainNodeDTO:
    sp = species_map[sid]
    trigger_info: EvolutionTriggerInfoDTO | None = None
    if trigger is not None:
        trigger_info = EvolutionTriggerInfoDTO(
            trigger_type=str(trigger.trigger_type),
            trigger_value=trigger.trigger_value,
            trigger_item_slug=trigger.trigger_item_slug,
            time_period=str(trigger.time_period) if trigger.time_period else None,
        )
    children = [
        _build_chain_node(child_id, child_trigger, forward_map, species_map, queried_id)
        for child_id, child_trigger in forward_map.get(sid, [])
    ]
    return EvolutionChainNodeDTO(
        species_id=sp.id,
        name=sp.name,
        slug=sp.slug,
        pokedex_number=sp.pokedex_number,
        sprite_front=sp.sprite_front,
        is_queried=(sid == queried_id),
        trigger=trigger_info,
        evolutions=children,
    )


async def get_evolution_chain(session: "AsyncSession", species_id: "uuid.UUID") -> EvolutionChainDTO:
    from src.modules.evolution.repositories import EvolutionTriggerRepository  # noqa: PLC0415

    species_repo = CreatureSpeciesRepository(session)
    await species_repo.get_by_id_or_raise(species_id, "Species not found")

    trigger_repo = EvolutionTriggerRepository(session)

    # 1. Walk backwards to find the base form
    current_id = species_id
    visited: set[uuid.UUID] = {current_id}
    for _ in range(MAX_CHAIN_DEPTH):
        predecessors = await trigger_repo.get_triggers_to_species(current_id)
        if not predecessors:
            break
        prev_id = predecessors[0].from_species_id
        if prev_id in visited:
            break
        visited.add(prev_id)
        current_id = prev_id

    root_id = current_id

    # 2. BFS forward to collect the full tree
    forward_map: dict[uuid.UUID, list[tuple[uuid.UUID, "EvolutionTrigger"]]] = defaultdict(list)
    all_species_ids: set[uuid.UUID] = {root_id}
    current_level_ids: set[uuid.UUID] = {root_id}

    for _ in range(MAX_CHAIN_DEPTH):
        if not current_level_ids:
            break
        triggers = await trigger_repo.get_triggers_by_species_ids(current_level_ids)
        if not triggers:
            break
        next_level_ids: set[uuid.UUID] = set()
        for t in triggers:
            if t.to_species_id not in all_species_ids:
                forward_map[t.from_species_id].append((t.to_species_id, t))
                all_species_ids.add(t.to_species_id)
                next_level_ids.add(t.to_species_id)
        current_level_ids = next_level_ids

    # 3. Batch-load all species
    species_list = await species_repo.get_by_ids(all_species_ids)
    species_map: dict[uuid.UUID, "CreatureSpecies"] = {s.id: s for s in species_list}

    # 4. Build tree
    root = _build_chain_node(root_id, None, forward_map, species_map, species_id)
    return EvolutionChainDTO(root=root)
