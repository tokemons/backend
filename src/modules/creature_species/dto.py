import uuid
from datetime import datetime
from typing import Any

from pydantic import AliasChoices, Field, computed_field

from src.core.types.dto import BaseDTO
from src.modules.creature_species.constants import (
    AbilityEffectType,
    CreatureType,
    LearnMethod,
    MoveCategory,
    MoveEffectType,
)


class CreatureSpeciesCreateDTO(BaseDTO):
    slug: str = Field(max_length=100)
    name: str = Field(max_length=100)
    tokedex_number: int = Field(gt=0, validation_alias=AliasChoices("tokedex_number", "pokedex_number"))
    description: str | None = None

    base_hp: int = Field(gt=0)
    base_attack: int = Field(gt=0)
    base_defense: int = Field(gt=0)
    base_special_attack: int = Field(gt=0)
    base_special_defense: int = Field(gt=0)
    base_speed: int = Field(gt=0)
    base_experience_yield: int = Field(gt=0)

    ev_hp: int = Field(default=0, ge=0)
    ev_attack: int = Field(default=0, ge=0)
    ev_defense: int = Field(default=0, ge=0)
    ev_special_attack: int = Field(default=0, ge=0)
    ev_special_defense: int = Field(default=0, ge=0)
    ev_speed: int = Field(default=0, ge=0)

    primary_type: CreatureType
    secondary_type: CreatureType | None = None

    catch_rate: int = Field(default=128, ge=0, le=255)
    egg_groups: list[str] = Field(default_factory=list)
    gender_ratio: int | None = None
    hatch_steps: int = Field(default=5000, gt=0)

    sprite_front: str | None = Field(default=None, max_length=500)
    sprite_back: str | None = Field(default=None, max_length=500)
    sprite_front_shiny: str | None = Field(default=None, max_length=500)
    sprite_back_shiny: str | None = Field(default=None, max_length=500)


class CreatureSpeciesReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    tokedex_number: int
    description: str | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def pokedex_number(self) -> int:
        return self.tokedex_number

    base_hp: int
    base_attack: int
    base_defense: int
    base_special_attack: int
    base_special_defense: int
    base_speed: int
    base_experience_yield: int

    ev_hp: int
    ev_attack: int
    ev_defense: int
    ev_special_attack: int
    ev_special_defense: int
    ev_speed: int

    primary_type: str
    secondary_type: str | None

    catch_rate: int
    egg_groups: list[str]
    gender_ratio: int | None
    hatch_steps: int

    sprite_front: str | None
    sprite_back: str | None
    sprite_front_shiny: str | None
    sprite_back_shiny: str | None

    created_at: datetime
    updated_at: datetime


class CreatureSpeciesUpdateDTO(BaseDTO):
    name: str | None = Field(default=None, max_length=100)
    description: str | None = None

    base_hp: int | None = Field(default=None, gt=0)
    base_attack: int | None = Field(default=None, gt=0)
    base_defense: int | None = Field(default=None, gt=0)
    base_special_attack: int | None = Field(default=None, gt=0)
    base_special_defense: int | None = Field(default=None, gt=0)
    base_speed: int | None = Field(default=None, gt=0)
    base_experience_yield: int | None = Field(default=None, gt=0)

    ev_hp: int | None = Field(default=None, ge=0)
    ev_attack: int | None = Field(default=None, ge=0)
    ev_defense: int | None = Field(default=None, ge=0)
    ev_special_attack: int | None = Field(default=None, ge=0)
    ev_special_defense: int | None = Field(default=None, ge=0)
    ev_speed: int | None = Field(default=None, ge=0)

    primary_type: CreatureType | None = None
    secondary_type: CreatureType | None = None

    catch_rate: int | None = Field(default=None, ge=0, le=255)
    egg_groups: list[str] | None = None
    gender_ratio: int | None = None
    hatch_steps: int | None = Field(default=None, gt=0)

    sprite_front: str | None = Field(default=None, max_length=500)
    sprite_back: str | None = Field(default=None, max_length=500)
    sprite_front_shiny: str | None = Field(default=None, max_length=500)
    sprite_back_shiny: str | None = Field(default=None, max_length=500)


class AbilityCreateDTO(BaseDTO):
    slug: str = Field(max_length=100)
    name: str = Field(max_length=100)
    description: str
    effect_type: AbilityEffectType
    effect_value: int
    effect_metadata: dict[str, Any] | None = None
    is_hidden: bool = False


class AbilityReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    description: str
    effect_type: str
    effect_value: int
    effect_metadata: dict[str, Any] | None
    is_hidden: bool
    created_at: datetime
    updated_at: datetime


class AbilityUpdateDTO(BaseDTO):
    name: str | None = Field(default=None, max_length=100)
    description: str | None = None
    effect_type: AbilityEffectType | None = None
    effect_value: int | None = None
    effect_metadata: dict[str, Any] | None = None
    is_hidden: bool | None = None


class StarterInfoDTO(BaseDTO):
    species_id: uuid.UUID
    slug: str
    name: str
    primary_type: str
    secondary_type: str | None
    sprite_front: str | None
    sprite_back: str | None


# ── Move DTOs ────────────────────────────────────────────


class MoveCreateDTO(BaseDTO):
    slug: str = Field(max_length=100)
    name: str = Field(max_length=100)
    description: str
    move_type: CreatureType
    category: MoveCategory
    power: int | None = Field(default=None, gt=0)
    accuracy: int = Field(ge=1, le=100)
    pp: int = Field(ge=1)
    priority: int = Field(default=0, ge=-6, le=6)
    effect_type: MoveEffectType | None = None
    effect_chance: int | None = Field(default=None, ge=0, le=100)
    effect_metadata: dict[str, Any] | None = None


class MoveReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    description: str
    move_type: str
    category: str
    power: int | None
    accuracy: int
    pp: int
    priority: int
    effect_type: str | None
    effect_chance: int | None
    effect_metadata: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class MoveUpdateDTO(BaseDTO):
    name: str | None = Field(default=None, max_length=100)
    description: str | None = None
    move_type: CreatureType | None = None
    category: MoveCategory | None = None
    power: int | None = Field(default=None, gt=0)
    accuracy: int | None = Field(default=None, ge=1, le=100)
    pp: int | None = Field(default=None, ge=1)
    priority: int | None = Field(default=None, ge=-6, le=6)
    effect_type: MoveEffectType | None = None
    effect_chance: int | None = Field(default=None, ge=0, le=100)
    effect_metadata: dict[str, Any] | None = None


# ── Species Ability Pool DTOs ────────────────────────────


class SpeciesAbilityPoolCreateDTO(BaseDTO):
    ability_id: uuid.UUID
    slot: int = Field(ge=0, le=2)


class SpeciesAbilityPoolSaveDTO(BaseDTO):
    species_id: uuid.UUID
    ability_id: uuid.UUID
    slot: int = Field(ge=0, le=2)
    is_hidden: bool = False


class SpeciesAbilityPoolReadDTO(BaseDTO):
    id: uuid.UUID
    species_id: uuid.UUID
    ability_id: uuid.UUID
    slot: int
    is_hidden: bool


# ── Species Learnset DTOs ────────────────────────────────


class SpeciesLearnsetCreateDTO(BaseDTO):
    move_id: uuid.UUID
    learn_method: LearnMethod
    level_required: int | None = Field(default=None, ge=1)


class SpeciesLearnsetSaveDTO(BaseDTO):
    species_id: uuid.UUID
    move_id: uuid.UUID
    learn_method: LearnMethod
    level_required: int | None = None


class SpeciesLearnsetReadDTO(BaseDTO):
    id: uuid.UUID
    species_id: uuid.UUID
    move_id: uuid.UUID
    learn_method: str
    level_required: int | None


class SpeciesLearnsetDetailedReadDTO(BaseDTO):
    id: uuid.UUID
    species_id: uuid.UUID
    move: MoveReadDTO
    learn_method: str
    level_required: int | None


# ── Evolution Chain DTOs ────────────────────────────────


class EvolutionTriggerInfoDTO(BaseDTO):
    trigger_type: str
    trigger_value: int | None
    trigger_item_slug: str | None
    time_period: str | None


class EvolutionChainNodeDTO(BaseDTO):
    species_id: uuid.UUID
    name: str
    slug: str
    tokedex_number: int
    sprite_front: str | None
    is_queried: bool
    trigger: EvolutionTriggerInfoDTO | None
    evolutions: list["EvolutionChainNodeDTO"]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def pokedex_number(self) -> int:
        return self.tokedex_number


EvolutionChainNodeDTO.model_rebuild()


class EvolutionChainDTO(BaseDTO):
    root: EvolutionChainNodeDTO
