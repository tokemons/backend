import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.wild_encounters.dto import (
    AddSpeciesToZoneDTO,
    EncounterResultDTO,
    WildCreatureInstanceReadDTO,
    WildSpawnSpeciesReadDTO,
    WildSpawnZoneCreateDTO,
    WildSpawnZoneListDTO,
    WildSpawnZoneReadDTO,
)

ZONE_DEFAULTS: dict[str, Any] = {
    "map_id": uuid.uuid4(),
    "name": "Test Zone",
    "x": 5,
    "y": 5,
    "width": 3,
    "height": 3,
    "encounter_chance": 50,
    "min_level": 1,
    "max_level": 10,
    "is_active": True,
}


def build_zone_create_dto(**overrides: Any) -> WildSpawnZoneCreateDTO:
    defaults = {**ZONE_DEFAULTS}
    defaults.update(overrides)
    return WildSpawnZoneCreateDTO(**defaults)


def build_zone_read_dto(**overrides: Any) -> WildSpawnZoneReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **ZONE_DEFAULTS,
        "species": [],
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return WildSpawnZoneReadDTO(**defaults)


def build_zone_list_dto(**overrides: Any) -> WildSpawnZoneListDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **ZONE_DEFAULTS,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return WildSpawnZoneListDTO(**defaults)


def build_species_read_dto(**overrides: Any) -> WildSpawnSpeciesReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "spawn_zone_id": uuid.uuid4(),
        "species_id": uuid.uuid4(),
        "weight": 100,
        "min_level_override": None,
        "max_level_override": None,
        "spawn_time_periods": [],
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return WildSpawnSpeciesReadDTO(**defaults)


def build_add_species_dto(**overrides: Any) -> AddSpeciesToZoneDTO:
    defaults: dict[str, Any] = {
        "species_id": uuid.uuid4(),
        "weight": 100,
    }
    defaults.update(overrides)
    return AddSpeciesToZoneDTO(**defaults)


def build_creature_instance_read_dto(**overrides: Any) -> WildCreatureInstanceReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "species_id": uuid.uuid4(),
        "level": 5,
        "current_hp": 50,
        "max_hp": 50,
        "attack": 30,
        "defense": 25,
        "special_attack": 35,
        "special_defense": 28,
        "speed": 32,
        "status": "active",
        "encounter_battle_id": None,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return WildCreatureInstanceReadDTO(**defaults)


def build_encounter_result(**overrides: Any) -> EncounterResultDTO:
    defaults: dict[str, Any] = {
        "encountered": False,
        "creature": None,
    }
    defaults.update(overrides)
    return EncounterResultDTO(**defaults)
