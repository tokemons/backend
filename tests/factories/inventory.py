import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.inventory.dto import (
    ConsumeItemResult,
    PlayerInventoryCreateDTO,
    PlayerInventoryReadDTO,
    UseItemRequestDTO,
)
from src.modules.items.constants import EffectType
from tests.factories.items import build_item_read_dto

INVENTORY_DEFAULTS: dict[str, Any] = {
    "character_id": uuid.uuid4(),
    "item_template_id": uuid.uuid4(),
    "quantity": 5,
}


def build_inventory_create_dto(**overrides: Any) -> PlayerInventoryCreateDTO:
    defaults = {**INVENTORY_DEFAULTS}
    defaults.update(overrides)
    return PlayerInventoryCreateDTO(**defaults)


def build_inventory_read_dto(**overrides: Any) -> PlayerInventoryReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **INVENTORY_DEFAULTS,
        "item_template": build_item_read_dto(),
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return PlayerInventoryReadDTO(**defaults)


def build_use_item_request(**overrides: Any) -> UseItemRequestDTO:
    defaults: dict[str, Any] = {
        "item_template_id": uuid.uuid4(),
        "target_creature_id": uuid.uuid4(),
    }
    defaults.update(overrides)
    return UseItemRequestDTO(**defaults)


def build_consume_result(**overrides: Any) -> ConsumeItemResult:
    defaults: dict[str, Any] = {
        "item_template_id": uuid.uuid4(),
        "effect_type": EffectType.HEAL_HP,
        "effect_value": 20,
        "remaining_quantity": 4,
    }
    defaults.update(overrides)
    return ConsumeItemResult(**defaults)
