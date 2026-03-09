import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.player_creatures.dto import (
    PartySlotCreateDTO,
    PartySlotReadDTO,
    PlayerCreatureCreateDTO,
    PlayerCreatureGrantDTO,
    PlayerCreatureReadDTO,
    StarterInfoDTO,
)

CREATURE_DEFAULTS: dict[str, Any] = {
    "owner_character_id": uuid.uuid4(),
    "species_id": uuid.uuid4(),
    "nickname": None,
    "gender": None,
    "is_shiny": False,
    "happiness": 70,
    "nature": "hardy",
    "level": 5,
    "experience": 0,
    "held_item_id": None,
    "ability_id": None,
    "iv_hp": 15,
    "iv_attack": 15,
    "iv_defense": 15,
    "iv_special_attack": 15,
    "iv_special_defense": 15,
    "iv_speed": 15,
    "ev_hp": 0,
    "ev_attack": 0,
    "ev_defense": 0,
    "ev_special_attack": 0,
    "ev_special_defense": 0,
    "ev_speed": 0,
    "current_hp": 20,
    "max_hp": 20,
    "attack": 12,
    "defense": 12,
    "special_attack": 14,
    "special_defense": 14,
    "speed": 12,
}


def build_creature_create_dto(**overrides: Any) -> PlayerCreatureCreateDTO:
    defaults = {**CREATURE_DEFAULTS}
    defaults.update(overrides)
    return PlayerCreatureCreateDTO(**defaults)


def build_creature_read_dto(**overrides: Any) -> PlayerCreatureReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **CREATURE_DEFAULTS,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return PlayerCreatureReadDTO(**defaults)


def build_creature_grant_dto(**overrides: Any) -> PlayerCreatureGrantDTO:
    defaults: dict[str, Any] = {
        "owner_character_id": CREATURE_DEFAULTS["owner_character_id"],
        "species_id": CREATURE_DEFAULTS["species_id"],
        "nickname": None,
        "gender": None,
        "is_shiny": False,
        "happiness": 70,
        "nature": "hardy",
        "level": 5,
        "held_item_id": None,
        "ability_id": None,
    }
    defaults.update(overrides)
    return PlayerCreatureGrantDTO(**defaults)


def build_creature_payload(**overrides: Any) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "owner_character_id": str(CREATURE_DEFAULTS["owner_character_id"]),
        "species_id": str(CREATURE_DEFAULTS["species_id"]),
        "nickname": None,
        "gender": None,
        "is_shiny": False,
        "happiness": 70,
        "nature": "hardy",
        "level": 5,
    }
    defaults.update(overrides)
    for key in ("owner_character_id", "species_id", "held_item_id", "ability_id"):
        if isinstance(defaults.get(key), uuid.UUID):
            defaults[key] = str(defaults[key])
    return defaults


def build_party_slot_read_dto(**overrides: Any) -> PartySlotReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "character_id": uuid.uuid4(),
        "creature_id": uuid.uuid4(),
        "slot": 0,
    }
    defaults.update(overrides)
    return PartySlotReadDTO(**defaults)


def build_party_slot_create_dto(**overrides: Any) -> PartySlotCreateDTO:
    defaults: dict[str, Any] = {
        "character_id": uuid.uuid4(),
        "creature_id": uuid.uuid4(),
        "slot": 0,
    }
    defaults.update(overrides)
    return PartySlotCreateDTO(**defaults)


def build_starter_info_dto(**overrides: Any) -> StarterInfoDTO:
    defaults: dict[str, Any] = {
        "species_id": uuid.uuid4(),
        "display_order": 0,
        "is_active": True,
    }
    defaults.update(overrides)
    return StarterInfoDTO(**defaults)
