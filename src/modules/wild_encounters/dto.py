import uuid
from datetime import datetime

from pydantic import Field

from src.core.types.dto import BaseDTO

# ── Spawn Zone DTOs ──────────────────────────────────────


class WildSpawnZoneCreateDTO(BaseDTO):
    map_id: uuid.UUID
    name: str | None = None
    x: int
    y: int
    width: int = Field(default=1, ge=1)
    height: int = Field(default=1, ge=1)
    encounter_chance: int = Field(default=10, ge=0, le=100)
    min_level: int = Field(default=1, ge=1)
    max_level: int = Field(default=5, ge=1)
    is_active: bool = True


class WildSpawnZoneUpdateDTO(BaseDTO):
    name: str | None = None
    x: int | None = None
    y: int | None = None
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)
    encounter_chance: int | None = Field(default=None, ge=0, le=100)
    min_level: int | None = Field(default=None, ge=1)
    max_level: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


class WildSpawnSpeciesReadDTO(BaseDTO):
    id: uuid.UUID
    spawn_zone_id: uuid.UUID
    species_id: uuid.UUID
    weight: int
    min_level_override: int | None
    max_level_override: int | None
    spawn_time_periods: list[str]
    created_at: datetime
    updated_at: datetime


class WildSpawnZoneReadDTO(BaseDTO):
    id: uuid.UUID
    map_id: uuid.UUID
    name: str | None
    x: int
    y: int
    width: int
    height: int
    encounter_chance: int
    min_level: int
    max_level: int
    is_active: bool
    species: list[WildSpawnSpeciesReadDTO]
    created_at: datetime
    updated_at: datetime


class WildSpawnZoneListDTO(BaseDTO):
    id: uuid.UUID
    map_id: uuid.UUID
    name: str | None
    x: int
    y: int
    width: int
    height: int
    encounter_chance: int
    min_level: int
    max_level: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ── Spawn Species DTOs ───────────────────────────────────


class AddSpeciesToZoneDTO(BaseDTO):
    species_id: uuid.UUID
    weight: int = Field(default=100, ge=1)
    min_level_override: int | None = Field(default=None, ge=1)
    max_level_override: int | None = Field(default=None, ge=1)
    spawn_time_periods: list[str] = Field(default_factory=list)


class UpdateSpeciesEntryDTO(BaseDTO):
    weight: int | None = Field(default=None, ge=1)
    min_level_override: int | None = None
    max_level_override: int | None = None
    spawn_time_periods: list[str] | None = None


# ── Wild Creature Instance DTOs ──────────────────────────


class WildCreatureInstanceCreateDTO(BaseDTO):
    species_id: uuid.UUID
    level: int
    current_hp: int
    max_hp: int
    attack: int
    defense: int
    special_attack: int
    special_defense: int
    speed: int
    status: str = "active"


class WildCreatureInstanceReadDTO(BaseDTO):
    id: uuid.UUID
    species_id: uuid.UUID
    level: int
    current_hp: int
    max_hp: int
    attack: int
    defense: int
    special_attack: int
    special_defense: int
    speed: int
    status: str
    encounter_battle_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


# ── Encounter Result ─────────────────────────────────────


class EncounterResultDTO(BaseDTO):
    encountered: bool
    creature: WildCreatureInstanceReadDTO | None = None
