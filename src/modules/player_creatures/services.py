import random
from typing import TYPE_CHECKING

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.repositories import PaginatedResult, apply_update
from src.modules.characters.repositories import PlayerCharacterRepository
from src.modules.creature_species.constants import NATURE_MODIFIERS
from src.modules.creature_species.repositories import CreatureSpeciesRepository
from src.modules.creature_species.services import StatCalculator
from src.modules.player_creatures.constants import MAX_IV_VALUE, MAX_PARTY_SIZE, SHINY_RATE_BASE
from src.modules.player_creatures.dto import (
    PartyAddDTO,
    PartySlotCreateDTO,
    PartySlotReadDTO,
    PartySlotUpdateDTO,
    PlayerCreatureCreateDTO,
    PlayerCreatureGrantDTO,
    PlayerCreatureReadDTO,
    PlayerCreatureUpdateDTO,
    StarterChoiceDTO,
    StarterInfoDTO,
)
from src.modules.player_creatures.models import CreatureBreedingInfo
from src.modules.player_creatures.repositories import (
    PartySlotRepository,
    PlayerCreatureRepository,
    StarterSpeciesRepository,
)

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.modules.creature_species.models import CreatureSpecies
    from src.modules.player_creatures.models import PlayerCreature


# ── Helpers ──────────────────────────────────────────────


def _roll_ivs() -> dict[str, int]:
    return {
        "iv_hp": random.randint(0, MAX_IV_VALUE),
        "iv_attack": random.randint(0, MAX_IV_VALUE),
        "iv_defense": random.randint(0, MAX_IV_VALUE),
        "iv_special_attack": random.randint(0, MAX_IV_VALUE),
        "iv_special_defense": random.randint(0, MAX_IV_VALUE),
        "iv_speed": random.randint(0, MAX_IV_VALUE),
    }


def _roll_shiny() -> bool:
    return random.randint(1, SHINY_RATE_BASE) == 1


def _pick_random_nature() -> str:
    return random.choice(list(NATURE_MODIFIERS.keys()))


def _calculate_all_stats(
    species: "CreatureSpecies",
    level: int,
    nature: str,
    ivs: dict[str, int],
    evs: dict[str, int],
) -> dict[str, int]:
    calc = StatCalculator

    max_hp = calc.calculate_max_hp(species.base_hp, ivs["iv_hp"], evs.get("ev_hp", 0), level)

    stats: dict[str, int] = {"max_hp": max_hp, "current_hp": max_hp}
    for stat_name, base_attr in [
        ("attack", "base_attack"),
        ("defense", "base_defense"),
        ("special_attack", "base_special_attack"),
        ("special_defense", "base_special_defense"),
        ("speed", "base_speed"),
    ]:
        base = getattr(species, base_attr)
        iv = ivs[f"iv_{stat_name}"]
        ev = evs.get(f"ev_{stat_name}", 0)
        modifier = calc.get_nature_modifier(nature, stat_name)
        stats[stat_name] = calc.calculate_stat(base, iv, ev, level, modifier)

    return stats


# ── CRUD ─────────────────────────────────────────────────


async def get_my_creatures(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[PlayerCreatureReadDTO]:
    repo = PlayerCreatureRepository(session)
    return await repo.get_by_owner(character_id, limit, offset)


async def get_creature_by_id(
    session: "AsyncSession",
    creature_id: "uuid.UUID",
    character_id: "uuid.UUID",
) -> PlayerCreatureReadDTO:
    repo = PlayerCreatureRepository(session)
    instance = await repo.get_by_id_and_owner(creature_id, character_id)
    if instance is None:
        msg = "Creature not found"
        raise NotFoundError(msg)
    return PlayerCreatureReadDTO.model_validate(instance)


async def update_creature(
    session: "AsyncSession",
    creature_id: "uuid.UUID",
    character_id: "uuid.UUID",
    data: PlayerCreatureUpdateDTO,
) -> PlayerCreatureReadDTO:
    repo = PlayerCreatureRepository(session)
    instance = await repo.get_by_id_and_owner(creature_id, character_id)
    if instance is None:
        msg = "Creature not found"
        raise NotFoundError(msg)
    apply_update(instance, data)
    return await repo.save(instance)


async def grant_creature(
    session: "AsyncSession",
    data: PlayerCreatureGrantDTO,
) -> PlayerCreatureReadDTO:
    species_repo = CreatureSpeciesRepository(session)
    species = await species_repo.get_by_id(data.species_id)
    if species is None:
        msg = "Species not found"
        raise NotFoundError(msg)

    char_repo = PlayerCharacterRepository(session)
    character = await char_repo.get_by_id(data.owner_character_id)
    if character is None:
        msg = "Character not found"
        raise NotFoundError(msg)

    random_ivs = _roll_ivs()
    ivs = {
        "iv_hp": data.iv_hp if data.iv_hp is not None else random_ivs["iv_hp"],
        "iv_attack": data.iv_attack if data.iv_attack is not None else random_ivs["iv_attack"],
        "iv_defense": data.iv_defense if data.iv_defense is not None else random_ivs["iv_defense"],
        "iv_special_attack": data.iv_special_attack
        if data.iv_special_attack is not None
        else random_ivs["iv_special_attack"],
        "iv_special_defense": data.iv_special_defense
        if data.iv_special_defense is not None
        else random_ivs["iv_special_defense"],
        "iv_speed": data.iv_speed if data.iv_speed is not None else random_ivs["iv_speed"],
    }

    evs = {
        "ev_hp": 0,
        "ev_attack": 0,
        "ev_defense": 0,
        "ev_special_attack": 0,
        "ev_special_defense": 0,
        "ev_speed": 0,
    }

    stats = _calculate_all_stats(species, data.level, data.nature, ivs, evs)

    create_dto = PlayerCreatureCreateDTO(
        owner_character_id=data.owner_character_id,
        species_id=data.species_id,
        nickname=data.nickname,
        gender=data.gender,
        is_shiny=data.is_shiny,
        happiness=data.happiness,
        nature=data.nature,
        level=data.level,
        held_item_id=data.held_item_id,
        ability_id=data.ability_id,
        iv_hp=ivs["iv_hp"],
        iv_attack=ivs["iv_attack"],
        iv_defense=ivs["iv_defense"],
        iv_special_attack=ivs["iv_special_attack"],
        iv_special_defense=ivs["iv_special_defense"],
        iv_speed=ivs["iv_speed"],
        current_hp=stats["current_hp"],
        max_hp=stats["max_hp"],
        attack=stats["attack"],
        defense=stats["defense"],
        special_attack=stats["special_attack"],
        special_defense=stats["special_defense"],
        speed=stats["speed"],
    )

    repo = PlayerCreatureRepository(session)
    result = await repo.save(create_dto)

    breeding_info = CreatureBreedingInfo(creature_id=result.id, generation=0)
    session.add(breeding_info)
    await session.flush()

    return result


# ── Starters ─────────────────────────────────────────────


async def get_starters(session: "AsyncSession") -> list[StarterInfoDTO]:
    repo = StarterSpeciesRepository(session)
    return await repo.get_active_starters()


async def choose_starter(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    data: StarterChoiceDTO,
) -> PlayerCreatureReadDTO:
    creature_repo = PlayerCreatureRepository(session)
    existing = await creature_repo.get_by_owner(character_id, limit=1, offset=0)
    if existing.total > 0:
        msg = "Character already has creatures"
        raise ConflictError(msg)

    starter_repo = StarterSpeciesRepository(session)
    starter = await starter_repo.get_by_species_id(data.species_id)
    if starter is None or not starter.is_active:
        msg = "Invalid starter species"
        raise AppValidationError(msg)

    species_repo = CreatureSpeciesRepository(session)
    species = await species_repo.get_by_id_or_raise(data.species_id, "Species not found")

    ivs = _roll_ivs()
    nature = _pick_random_nature()
    is_shiny = _roll_shiny()
    level = 5

    evs = {
        "ev_hp": 0,
        "ev_attack": 0,
        "ev_defense": 0,
        "ev_special_attack": 0,
        "ev_special_defense": 0,
        "ev_speed": 0,
    }

    stats = _calculate_all_stats(species, level, nature, ivs, evs)

    create_dto = PlayerCreatureCreateDTO(
        owner_character_id=character_id,
        species_id=data.species_id,
        nature=nature,
        is_shiny=is_shiny,
        level=level,
        iv_hp=ivs["iv_hp"],
        iv_attack=ivs["iv_attack"],
        iv_defense=ivs["iv_defense"],
        iv_special_attack=ivs["iv_special_attack"],
        iv_special_defense=ivs["iv_special_defense"],
        iv_speed=ivs["iv_speed"],
        current_hp=stats["current_hp"],
        max_hp=stats["max_hp"],
        attack=stats["attack"],
        defense=stats["defense"],
        special_attack=stats["special_attack"],
        special_defense=stats["special_defense"],
        speed=stats["speed"],
    )

    result = await creature_repo.save(create_dto)

    breeding_info = CreatureBreedingInfo(creature_id=result.id, generation=0)
    session.add(breeding_info)
    await session.flush()

    party_repo = PartySlotRepository(session)
    party_dto = PartySlotCreateDTO(character_id=character_id, creature_id=result.id, slot=0)
    await party_repo.save(party_dto)

    return result


# ── Party ────────────────────────────────────────────────


async def get_party(
    session: "AsyncSession",
    character_id: "uuid.UUID",
) -> list[PartySlotReadDTO]:
    repo = PartySlotRepository(session)
    return await repo.get_party(character_id)


async def add_to_party(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    data: PartyAddDTO,
) -> PartySlotReadDTO:
    creature_repo = PlayerCreatureRepository(session)
    creature = await creature_repo.get_by_id_and_owner(data.creature_id, character_id)
    if creature is None:
        msg = "Creature not found"
        raise NotFoundError(msg)

    party_repo = PartySlotRepository(session)

    count = await party_repo.count_party(character_id)
    if count >= MAX_PARTY_SIZE:
        msg = "Party is full"
        raise AppValidationError(msg)

    existing_creature = await party_repo.get_by_creature(character_id, data.creature_id)
    if existing_creature is not None:
        msg = "Creature already in party"
        raise ConflictError(msg)

    existing_slot = await party_repo.get_by_slot(character_id, data.slot)
    if existing_slot is not None:
        msg = "Slot already occupied"
        raise ConflictError(msg)

    party_dto = PartySlotCreateDTO(
        character_id=character_id,
        creature_id=data.creature_id,
        slot=data.slot,
    )
    return await party_repo.save(party_dto)


async def reorder_party(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    slots: list[PartySlotUpdateDTO],
) -> list[PartySlotReadDTO]:
    creature_repo = PlayerCreatureRepository(session)

    creature_ids = {s.creature_id for s in slots}
    if len(creature_ids) != len(slots):
        msg = "Duplicate creatures in party"
        raise AppValidationError(msg)

    slot_numbers = {s.slot for s in slots}
    if len(slot_numbers) != len(slots):
        msg = "Duplicate slot numbers"
        raise AppValidationError(msg)

    for s in slots:
        creature = await creature_repo.get_by_id_and_owner(s.creature_id, character_id)
        if creature is None:
            msg = "Creature not found"
            raise NotFoundError(msg)

    party_repo = PartySlotRepository(session)
    await party_repo.delete_all_for_character(character_id)

    for s in slots:
        party_dto = PartySlotCreateDTO(
            character_id=character_id,
            creature_id=s.creature_id,
            slot=s.slot,
        )
        await party_repo.save(party_dto)

    return await party_repo.get_party(character_id)


async def remove_from_party(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    slot: int,
) -> None:
    repo = PartySlotRepository(session)
    instance = await repo.get_by_slot(character_id, slot)
    if instance is None:
        msg = "Party slot not found"
        raise NotFoundError(msg)
    await repo.delete(instance)


# ── Item Effects ────────────────────────────────────────


async def _apply_heal_hp(creature: "PlayerCreature", value: int) -> str:
    if creature.current_hp >= creature.max_hp:
        msg = "Creature already at full HP"
        raise AppValidationError(msg)
    old_hp = creature.current_hp
    creature.current_hp = min(creature.current_hp + value, creature.max_hp)
    return f"Healed {creature.current_hp - old_hp} HP (now {creature.current_hp}/{creature.max_hp})"


async def _apply_revive(creature: "PlayerCreature", value: int) -> str:
    if creature.current_hp > 0:
        msg = "Creature is not fainted"
        raise AppValidationError(msg)
    creature.current_hp = min(value, creature.max_hp)
    return f"Revived with {creature.current_hp} HP"


async def _apply_boost_exp(creature: "PlayerCreature", value: int) -> str:
    creature.experience += value
    return f"Gained {value} experience (now {creature.experience})"


_EFFECT_HANDLERS: dict[str, object] = {
    "heal_hp": _apply_heal_hp,
    "revive": _apply_revive,
    "boost_exp": _apply_boost_exp,
}


async def apply_item_effect(
    session: "AsyncSession",
    creature_id: "uuid.UUID",
    character_id: "uuid.UUID",
    effect_type: str,
    effect_value: int,
) -> str:
    """Apply item effect to creature. Returns human-readable message."""
    handler = _EFFECT_HANDLERS.get(effect_type)
    if handler is None:
        msg = f"Effect '{effect_type}' is not yet supported"
        raise AppValidationError(msg)
    repo = PlayerCreatureRepository(session)
    creature = await repo.get_by_id_and_owner(creature_id, character_id)
    if creature is None:
        msg = "Creature not found"
        raise NotFoundError(msg)
    return await handler(creature, effect_value)  # type: ignore[operator, no-any-return]
