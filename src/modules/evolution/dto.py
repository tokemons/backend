import uuid
from datetime import datetime

from src.core.constants import TimePeriod
from src.core.types.dto import BaseDTO
from src.modules.evolution.constants import EvolutionTriggerType
from src.modules.player_creatures.dto import PlayerCreatureReadDTO


class EvolutionTriggerCreateDTO(BaseDTO):
    from_species_id: uuid.UUID
    to_species_id: uuid.UUID
    trigger_type: EvolutionTriggerType
    trigger_value: int | None = None
    trigger_item_slug: str | None = None
    time_period: TimePeriod | None = None


class EvolutionTriggerReadDTO(BaseDTO):
    id: uuid.UUID
    from_species_id: uuid.UUID
    to_species_id: uuid.UUID
    trigger_type: EvolutionTriggerType
    trigger_value: int | None
    trigger_item_slug: str | None
    time_period: TimePeriod | None
    created_at: datetime
    updated_at: datetime


class EvolutionOptionDTO(BaseDTO):
    to_species_id: uuid.UUID
    to_species_name: str
    trigger_type: EvolutionTriggerType
    trigger_value: int | None
    trigger_item_slug: str | None
    time_period: TimePeriod | None
    is_eligible: bool
    reason: str


class EvolveRequestDTO(BaseDTO):
    to_species_id: uuid.UUID
    item_slug: str | None = None


class EvolutionResultDTO(BaseDTO):
    creature: PlayerCreatureReadDTO
    from_species_name: str
    to_species_name: str
