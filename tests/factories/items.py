import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.items.dto import ItemTemplateCreateDTO, ItemTemplateReadDTO

POTION_DEFAULTS: dict[str, Any] = {
    "slug": "potion",
    "name": "Potion",
    "description": "Restores 20 HP",
    "item_type": "consumable",
    "stackable": True,
    "max_stack": 99,
    "base_buy_price": 300,
    "base_sell_price": 150,
    "effect_type": "heal_hp",
    "effect_value": 20,
    "is_tradeable": True,
}


def build_item_payload(**overrides: Any) -> dict[str, Any]:
    defaults = {**POTION_DEFAULTS}
    defaults.update(overrides)
    return defaults


def build_item_create_dto(**overrides: Any) -> ItemTemplateCreateDTO:
    defaults = {**POTION_DEFAULTS}
    defaults.update(overrides)
    return ItemTemplateCreateDTO(**defaults)


def build_item_read_dto(**overrides: Any) -> ItemTemplateReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **POTION_DEFAULTS,
        "item_metadata": None,
        "external_asset_type": None,
        "external_asset_id": None,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return ItemTemplateReadDTO(**defaults)
