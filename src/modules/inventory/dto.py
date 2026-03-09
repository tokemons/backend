import uuid
from datetime import datetime

from pydantic import Field

from src.core.types.dto import BaseDTO
from src.modules.items.constants import EffectType
from src.modules.items.dto import ItemTemplateReadDTO


class PlayerInventoryCreateDTO(BaseDTO):
    character_id: uuid.UUID
    item_template_id: uuid.UUID
    quantity: int = Field(default=1, ge=1)


class PlayerInventoryReadDTO(BaseDTO):
    id: uuid.UUID
    character_id: uuid.UUID
    item_template_id: uuid.UUID
    quantity: int
    item_template: ItemTemplateReadDTO
    created_at: datetime
    updated_at: datetime


class UseItemRequestDTO(BaseDTO):
    item_template_id: uuid.UUID
    target_creature_id: uuid.UUID


class ConsumeItemResult(BaseDTO):
    item_template_id: uuid.UUID
    effect_type: EffectType
    effect_value: int
    remaining_quantity: int


class UseItemResponseDTO(BaseDTO):
    item_template_id: uuid.UUID
    remaining_quantity: int
    effect_type: EffectType
    effect_value: int
    target_creature_id: uuid.UUID
    message: str
