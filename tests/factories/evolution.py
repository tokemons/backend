import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.evolution.constants import EvolutionTriggerType
from src.modules.evolution.dto import EvolutionTriggerCreateDTO, EvolutionTriggerReadDTO

EVOLUTION_TRIGGER_DEFAULTS: dict[str, Any] = {
    "from_species_id": uuid.uuid4(),
    "to_species_id": uuid.uuid4(),
    "trigger_type": EvolutionTriggerType.LEVEL,
    "trigger_value": 16,
    "trigger_item_slug": None,
    "time_period": None,
}


def build_evolution_trigger_create_dto(**overrides: Any) -> EvolutionTriggerCreateDTO:
    defaults = {**EVOLUTION_TRIGGER_DEFAULTS}
    defaults.update(overrides)
    return EvolutionTriggerCreateDTO(**defaults)


def build_evolution_trigger_read_dto(**overrides: Any) -> EvolutionTriggerReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **EVOLUTION_TRIGGER_DEFAULTS,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return EvolutionTriggerReadDTO(**defaults)
