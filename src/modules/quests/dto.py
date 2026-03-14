import uuid
from datetime import datetime
from typing import Any

from pydantic import Field, model_validator

from src.core.types.dto import BaseDTO
from src.modules.quests.constants import QuestStatus, QuestType, RewardType, TriggerEventType

# ── Admin Input DTOs ───────────────────────────────────


class QuestTemplateCreateDTO(BaseDTO):
    slug: str = Field(max_length=100)
    name: str = Field(max_length=200)
    description: str = ""
    short_description: str = Field(default="", max_length=500)
    quest_type: QuestType = QuestType.ONE_TIME
    prerequisites: dict[str, Any] | None = None
    branch_info: dict[str, Any] | None = None
    chain_order: int = 0
    quest_giver_npc_id: uuid.UUID | None = None
    turn_in_npc_id: uuid.UUID | None = None
    auto_start_trigger: dict[str, Any] | None = None
    repeat_cooldown_minutes: int | None = None
    max_completions: int | None = None
    is_hidden: bool = False
    sort_order: int = 0
    is_active: bool = True


class QuestTemplateUpdateDTO(BaseDTO):
    slug: str | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, max_length=200)
    description: str | None = None
    short_description: str | None = Field(default=None, max_length=500)
    quest_type: QuestType | None = None
    prerequisites: dict[str, Any] | None = None
    branch_info: dict[str, Any] | None = None
    chain_order: int | None = None
    quest_giver_npc_id: uuid.UUID | None = None
    turn_in_npc_id: uuid.UUID | None = None
    auto_start_trigger: dict[str, Any] | None = None
    repeat_cooldown_minutes: int | None = None
    max_completions: int | None = None
    is_hidden: bool | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class QuestStepCreateDTO(BaseDTO):
    step_order: int = 0
    description: str = Field(max_length=500)
    hint: str | None = Field(default=None, max_length=500)
    trigger_event_type: TriggerEventType
    trigger_conditions: dict[str, Any] = Field(default_factory=dict)
    required_count: int = 1
    is_optional: bool = False


class QuestRewardCreateDTO(BaseDTO):
    reward_type: RewardType
    currency_code: str | None = Field(default=None, max_length=20)
    currency_amount: int | None = None
    item_template_id: uuid.UUID | None = None
    item_quantity: int | None = None
    creature_species_id: uuid.UUID | None = None
    creature_level: int | None = None
    branch_id: str | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def validate_reward_fields(self) -> "QuestRewardCreateDTO":
        if self.reward_type == RewardType.CURRENCY:
            if not self.currency_code or self.currency_amount is None:
                msg = "Currency reward requires currency_code and currency_amount"
                raise ValueError(msg)
        elif self.reward_type == RewardType.ITEM:
            if self.item_template_id is None or self.item_quantity is None:
                msg = "Item reward requires item_template_id and item_quantity"
                raise ValueError(msg)
        elif self.reward_type == RewardType.CREATURE and (
            self.creature_species_id is None or self.creature_level is None
        ):
            msg = "Creature reward requires creature_species_id and creature_level"
            raise ValueError(msg)
        return self


# ── Read DTOs ──────────────────────────────────────────


class QuestStepReadDTO(BaseDTO):
    id: uuid.UUID
    quest_id: uuid.UUID
    step_order: int
    description: str
    hint: str | None
    trigger_event_type: str
    trigger_conditions: dict[str, Any]
    required_count: int
    is_optional: bool


class QuestRewardReadDTO(BaseDTO):
    id: uuid.UUID
    quest_id: uuid.UUID
    reward_type: str
    currency_code: str | None
    currency_amount: int | None
    item_template_id: uuid.UUID | None
    item_quantity: int | None
    creature_species_id: uuid.UUID | None
    creature_level: int | None
    branch_id: str | None


class QuestTemplateReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    description: str
    short_description: str
    quest_type: str
    prerequisites: dict[str, Any] | None
    branch_info: dict[str, Any] | None
    chain_order: int
    quest_giver_npc_id: uuid.UUID | None
    turn_in_npc_id: uuid.UUID | None
    auto_start_trigger: dict[str, Any] | None
    repeat_cooldown_minutes: int | None
    max_completions: int | None
    is_hidden: bool
    sort_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    steps: list[QuestStepReadDTO] = Field(default_factory=list)
    rewards: list[QuestRewardReadDTO] = Field(default_factory=list)


class QuestTemplateSimpleDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    short_description: str
    quest_type: str
    sort_order: int


# ── Player DTOs ────────────────────────────────────────


class PlayerQuestStepReadDTO(BaseDTO):
    id: uuid.UUID
    quest_step_id: uuid.UUID
    description: str
    current_count: int
    required_count: int
    is_completed: bool


class PlayerQuestReadDTO(BaseDTO):
    id: uuid.UUID
    quest_id: uuid.UUID
    quest_name: str
    quest_slug: str
    status: str
    selected_branch_id: str | None
    started_at: datetime
    completed_at: datetime | None
    completion_count: int
    steps: list[PlayerQuestStepReadDTO] = Field(default_factory=list)


class QuestAvailabilityDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    short_description: str
    quest_type: str
    can_accept: bool
    reason: str


class GrantedRewardDTO(BaseDTO):
    reward_type: str
    description: str


class QuestCompletedDTO(BaseDTO):
    quest_id: uuid.UUID
    quest_name: str
    quest_slug: str
    rewards_granted: list[GrantedRewardDTO]


# ── Internal DTOs ──────────────────────────────────────


class PlayerQuestCreateDTO(BaseDTO):
    character_id: uuid.UUID
    quest_id: uuid.UUID
    status: str = QuestStatus.IN_PROGRESS


class PlayerQuestStepCreateDTO(BaseDTO):
    player_quest_id: uuid.UUID
    quest_step_id: uuid.UUID
    current_count: int = 0
    is_completed: bool = False


class PlayerQuestSimpleDTO(BaseDTO):
    id: uuid.UUID
    character_id: uuid.UUID
    quest_id: uuid.UUID
    status: str
    selected_branch_id: str | None
    started_at: datetime
    completed_at: datetime | None
    completion_count: int
    last_completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PlayerQuestStepSimpleDTO(BaseDTO):
    id: uuid.UUID
    player_quest_id: uuid.UUID
    quest_step_id: uuid.UUID
    current_count: int
    is_completed: bool
    completed_at: datetime | None
