import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.creature_species.dto import MoveCreateDTO, MoveReadDTO

THUNDERBOLT_DEFAULTS: dict[str, Any] = {
    "slug": "thunderbolt",
    "name": "Thunderbolt",
    "description": "A strong electric attack that may paralyze the target.",
    "move_type": "electric",
    "category": "special",
    "power": 90,
    "accuracy": 100,
    "pp": 15,
    "priority": 0,
    "effect_type": "status_inflict",
    "effect_chance": 10,
    "effect_metadata": None,
}


def build_move_create_dto(**overrides: Any) -> MoveCreateDTO:
    defaults = {**THUNDERBOLT_DEFAULTS}
    defaults.update(overrides)
    return MoveCreateDTO(**defaults)


def build_move_read_dto(**overrides: Any) -> MoveReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **THUNDERBOLT_DEFAULTS,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return MoveReadDTO(**defaults)
