import uuid
from datetime import datetime

from pydantic import Field

from src.core.types.dto import BaseDTO
from src.modules.breeding.constants import BreedingRequestStatus
from src.modules.player_creatures.dto import PlayerCreatureReadDTO

# ── Input DTOs ──────────────────────────────────────────


class BreedRequestDTO(BaseDTO):
    parent1_id: uuid.UUID
    parent2_id: uuid.UUID


class OnChainBreedRequestDTO(BaseDTO):
    sire_creature_id: uuid.UUID
    dam_creature_id: uuid.UUID


class ConfirmBreedDTO(BaseDTO):
    request_id: uuid.UUID
    tx_hash: str


class CancelBreedDTO(BaseDTO):
    request_id: uuid.UUID


# ── Internal DTOs ───────────────────────────────────────


class EggCreateDTO(BaseDTO):
    owner_character_id: uuid.UUID
    mother_id: uuid.UUID | None = None
    father_id: uuid.UUID | None = None
    species_id: uuid.UUID
    current_steps: int = 0
    required_steps: int
    inherited_moves: list[str] = Field(default_factory=list)
    hatched_at: datetime | None = None
    hatched_creature_id: uuid.UUID | None = None


class BreedingRequestCreateDTO(BaseDTO):
    character_id: uuid.UUID
    sire_creature_id: uuid.UUID | None = None
    dam_creature_id: uuid.UUID | None = None
    breed_id: str | None = None
    tx_hash: str | None = None
    status: BreedingRequestStatus = BreedingRequestStatus.PENDING
    fee_paid: int
    child_creature_id: uuid.UUID | None = None
    error_message: str | None = None
    completed_at: datetime | None = None


# ── Output DTOs ─────────────────────────────────────────


class EggReadDTO(BaseDTO):
    id: uuid.UUID
    owner_character_id: uuid.UUID
    mother_id: uuid.UUID | None
    father_id: uuid.UUID | None
    species_id: uuid.UUID
    current_steps: int
    required_steps: int
    inherited_moves: list[str]
    created_at: datetime
    hatched_at: datetime | None
    hatched_creature_id: uuid.UUID | None
    progress_percent: float


class CompatibilityResultDTO(BaseDTO):
    compatible: bool
    reason: str
    offspring_species_id: uuid.UUID | None = None
    offspring_species_name: str | None = None
    fee_tokecoin: int | None = None


class HatchResultDTO(BaseDTO):
    egg: EggReadDTO
    creature: PlayerCreatureReadDTO


class BreedingRequestReadDTO(BaseDTO):
    id: uuid.UUID
    character_id: uuid.UUID
    sire_creature_id: uuid.UUID | None
    dam_creature_id: uuid.UUID | None
    breed_id: str | None
    tx_hash: str | None
    status: BreedingRequestStatus
    fee_paid: int
    child_creature_id: uuid.UUID | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class BreedingFeeRowDTO(BaseDTO):
    breed_count: int
    fee_nanoton: int
    fee_ton: str


class BreedingFeeTableDTO(BaseDTO):
    rows: list[BreedingFeeRowDTO]
