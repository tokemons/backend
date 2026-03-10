import random
from typing import TYPE_CHECKING

from src.core.constants import TimePeriod, get_current_time_period
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.characters.repositories import PlayerCharacterRepository
from src.modules.creature_species.repositories import CreatureSpeciesRepository
from src.modules.wild_encounters.constants import (
    calculate_wild_max_hp,
    calculate_wild_stat,
)
from src.modules.wild_encounters.dto import (
    EncounterResultDTO,
    WildCreatureInstanceCreateDTO,
    WildCreatureInstanceReadDTO,
)
from src.modules.wild_encounters.repositories import WildCreatureInstanceRepository, WildSpawnZoneRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.modules.wild_encounters.models import WildSpawnSpecies, WildSpawnZone


def _filter_species_by_time(
    species_list: "list[WildSpawnSpecies]",
    period: TimePeriod,
) -> "list[WildSpawnSpecies]":
    return [sp for sp in species_list if not sp.spawn_time_periods or period.value in sp.spawn_time_periods]


def _select_weighted_species(eligible: "list[WildSpawnSpecies]") -> "WildSpawnSpecies":
    weights = [sp.weight for sp in eligible]
    return random.choices(eligible, weights=weights, k=1)[0]  # noqa: S311


def _determine_level(zone: "WildSpawnZone", species: "WildSpawnSpecies") -> int:
    min_level = species.min_level_override if species.min_level_override is not None else zone.min_level
    max_level = species.max_level_override if species.max_level_override is not None else zone.max_level
    return random.randint(min_level, max_level)  # noqa: S311


def _calculate_wild_stats(
    base_hp: int,
    base_attack: int,
    base_defense: int,
    base_special_attack: int,
    base_special_defense: int,
    base_speed: int,
    level: int,
) -> dict[str, int]:
    max_hp = calculate_wild_max_hp(base_hp, level)
    return {
        "max_hp": max_hp,
        "current_hp": max_hp,
        "attack": calculate_wild_stat(base_attack, level),
        "defense": calculate_wild_stat(base_defense, level),
        "special_attack": calculate_wild_stat(base_special_attack, level),
        "special_defense": calculate_wild_stat(base_special_defense, level),
        "speed": calculate_wild_stat(base_speed, level),
    }


async def trigger_encounter(
    session: "AsyncSession",
    player_character_id: "uuid.UUID",
) -> EncounterResultDTO:
    char_repo = PlayerCharacterRepository(session)
    character = await char_repo.get_by_id_or_raise(player_character_id, "Character not found")

    if character.current_map_id is None:
        msg = "Character is not on any map"
        raise AppValidationError(msg)

    zone_repo = WildSpawnZoneRepository(session)
    zones = await zone_repo.get_active_zones_at_position(
        character.current_map_id,
        character.x,
        character.y,
    )

    if not zones:
        return EncounterResultDTO(encountered=False)

    for zone in zones:
        roll = random.randint(1, 100)  # noqa: S311
        if roll > zone.encounter_chance:
            continue

        period = get_current_time_period()
        eligible = _filter_species_by_time(list(zone.species), period)
        if not eligible:
            continue

        selected = _select_weighted_species(eligible)
        level = _determine_level(zone, selected)

        species_repo = CreatureSpeciesRepository(session)
        creature_species = await species_repo.get_by_id_or_raise(
            selected.species_id,
            "Creature species not found",
        )

        stats = _calculate_wild_stats(
            base_hp=creature_species.base_hp,
            base_attack=creature_species.base_attack,
            base_defense=creature_species.base_defense,
            base_special_attack=creature_species.base_special_attack,
            base_special_defense=creature_species.base_special_defense,
            base_speed=creature_species.base_speed,
            level=level,
        )

        create_dto = WildCreatureInstanceCreateDTO(
            species_id=selected.species_id,
            level=level,
            current_hp=stats["current_hp"],
            max_hp=stats["max_hp"],
            attack=stats["attack"],
            defense=stats["defense"],
            special_attack=stats["special_attack"],
            special_defense=stats["special_defense"],
            speed=stats["speed"],
        )
        instance_repo = WildCreatureInstanceRepository(session)
        creature_read = await instance_repo.save(create_dto)

        return EncounterResultDTO(
            encountered=True,
            creature=WildCreatureInstanceReadDTO.model_validate(creature_read),
        )

    return EncounterResultDTO(encountered=False)
