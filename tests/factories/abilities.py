import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.creature_species.dto import AbilityCreateDTO, AbilityReadDTO

OVERGROW_DEFAULTS: dict[str, Any] = {
    "slug": "overgrow",
    "name": "Overgrow",
    "description": "Powers up Grass-type moves when the Tokemon's HP is low.",
    "effect_type": "low_hp_type_boost",
    "effect_value": 50,
    "effect_metadata": None,
    "is_hidden": False,
}


def build_ability_create_dto(**overrides: Any) -> AbilityCreateDTO:
    defaults = {**OVERGROW_DEFAULTS}
    defaults.update(overrides)
    return AbilityCreateDTO(**defaults)


def build_ability_read_dto(**overrides: Any) -> AbilityReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **OVERGROW_DEFAULTS,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return AbilityReadDTO(**defaults)
