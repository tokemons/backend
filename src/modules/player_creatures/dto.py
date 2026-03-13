import uuid
from datetime import datetime

from pydantic import Field

from src.core.types.dto import BaseDTO


class PlayerCreatureCreateDTO(BaseDTO):
    owner_character_id: uuid.UUID
    species_id: uuid.UUID
    nickname: str | None = Field(default=None, max_length=50)
    gender: str | None = None
    is_shiny: bool = False
    happiness: int = 70
    nature: str = "hardy"
    level: int = Field(default=1, ge=1)
    experience: int = Field(default=0, ge=0)
    held_item_id: uuid.UUID | None = None
    ability_id: uuid.UUID | None = None
    iv_hp: int = Field(default=0, ge=0, le=31)
    iv_attack: int = Field(default=0, ge=0, le=31)
    iv_defense: int = Field(default=0, ge=0, le=31)
    iv_special_attack: int = Field(default=0, ge=0, le=31)
    iv_special_defense: int = Field(default=0, ge=0, le=31)
    iv_speed: int = Field(default=0, ge=0, le=31)
    ev_hp: int = Field(default=0, ge=0, le=252)
    ev_attack: int = Field(default=0, ge=0, le=252)
    ev_defense: int = Field(default=0, ge=0, le=252)
    ev_special_attack: int = Field(default=0, ge=0, le=252)
    ev_special_defense: int = Field(default=0, ge=0, le=252)
    ev_speed: int = Field(default=0, ge=0, le=252)
    current_hp: int
    max_hp: int
    attack: int
    defense: int
    special_attack: int
    special_defense: int
    speed: int


class PlayerCreatureReadDTO(BaseDTO):
    id: uuid.UUID
    owner_character_id: uuid.UUID
    species_id: uuid.UUID
    nickname: str | None
    gender: str | None
    is_shiny: bool
    happiness: int
    nature: str
    level: int
    experience: int
    held_item_id: uuid.UUID | None
    ability_id: uuid.UUID | None
    iv_hp: int
    iv_attack: int
    iv_defense: int
    iv_special_attack: int
    iv_special_defense: int
    iv_speed: int
    ev_hp: int
    ev_attack: int
    ev_defense: int
    ev_special_attack: int
    ev_special_defense: int
    ev_speed: int
    current_hp: int
    max_hp: int
    attack: int
    defense: int
    special_attack: int
    special_defense: int
    speed: int
    created_at: datetime
    updated_at: datetime


class PlayerCreatureUpdateDTO(BaseDTO):
    nickname: str | None = Field(default=None, max_length=50)
    held_item_id: uuid.UUID | None = None


class PlayerCreatureGrantDTO(BaseDTO):
    owner_character_id: uuid.UUID
    species_id: uuid.UUID
    nickname: str | None = Field(default=None, max_length=50)
    gender: str | None = None
    is_shiny: bool = False
    happiness: int = 70
    nature: str = "hardy"
    level: int = Field(default=5, ge=1)
    held_item_id: uuid.UUID | None = None
    ability_id: uuid.UUID | None = None
    iv_hp: int | None = Field(default=None, ge=0, le=31)
    iv_attack: int | None = Field(default=None, ge=0, le=31)
    iv_defense: int | None = Field(default=None, ge=0, le=31)
    iv_special_attack: int | None = Field(default=None, ge=0, le=31)
    iv_special_defense: int | None = Field(default=None, ge=0, le=31)
    iv_speed: int | None = Field(default=None, ge=0, le=31)


class PartySlotReadDTO(BaseDTO):
    id: uuid.UUID
    character_id: uuid.UUID
    creature_id: uuid.UUID
    slot: int


class PartySlotUpdateDTO(BaseDTO):
    creature_id: uuid.UUID
    slot: int = Field(ge=0, le=5)


class PartyAddDTO(BaseDTO):
    creature_id: uuid.UUID
    slot: int = Field(ge=0, le=5)


class PartySlotCreateDTO(BaseDTO):
    character_id: uuid.UUID
    creature_id: uuid.UUID
    slot: int = Field(ge=0, le=5)


class StarterInfoDTO(BaseDTO):
    species_id: uuid.UUID
    display_order: int
    is_active: bool


class StarterChoiceDTO(BaseDTO):
    species_id: uuid.UUID


class LearnMoveDTO(BaseDTO):
    move_id: uuid.UUID
    slot: int = Field(ge=0, le=3)


class CreatureMoveReadDTO(BaseDTO):
    id: uuid.UUID
    creature_id: uuid.UUID
    move_id: uuid.UUID
    slot: int
    current_pp: int
    max_pp: int


class CreatureUnlockedMoveReadDTO(BaseDTO):
    id: uuid.UUID
    creature_id: uuid.UUID
    move_id: uuid.UUID
    status: str
    unlocked_at_level: int
    created_at: datetime


class EvolutionOptionDTO(BaseDTO):
    target_species_id: uuid.UUID
    target_species_name: str
    condition_type: str
    condition_met: bool


class EvolveRequestDTO(BaseDTO):
    target_species_id: uuid.UUID
