import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.characters.dto import (
    PlayerCharacterCreateDTO,
    PlayerCharacterReadDTO,
)

CHARACTER_DEFAULTS: dict[str, Any] = {
    "display_name": "TestHero",
}


def build_character_create_dto(**overrides: Any) -> PlayerCharacterCreateDTO:
    defaults = {**CHARACTER_DEFAULTS}
    defaults.update(overrides)
    return PlayerCharacterCreateDTO(**defaults)


def build_character_read_dto(**overrides: Any) -> PlayerCharacterReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "user_id": "a" * 64,
        "display_name": "TestHero",
        "current_map_id": None,
        "x": 0,
        "y": 0,
        "direction": "down",
        "last_active_at": None,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return PlayerCharacterReadDTO(**defaults)


def build_character_payload(**overrides: Any) -> dict[str, Any]:
    defaults = {**CHARACTER_DEFAULTS}
    defaults.update(overrides)
    return defaults
