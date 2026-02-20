import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from src.core.types.dto import BaseDTO


class ItemTemplateCreateDTO(BaseDTO):
    slug: str = Field(max_length=50, pattern=r"^[a-z0-9-]+$")
    name: str = Field(max_length=100)
    description: str = ""
    item_type: str = Field(default="misc", max_length=20)
    stackable: bool = True
    max_stack: int | None = None
    base_buy_price: int = Field(default=0, ge=0)
    base_sell_price: int = Field(default=0, ge=0)
    effect_type: str = Field(default="none", max_length=30)
    effect_value: int = 0
    is_tradeable: bool = False
    item_metadata: dict[str, Any] | None = None
    external_asset_type: str | None = Field(default=None, max_length=30)
    external_asset_id: str | None = Field(default=None, max_length=100)


class ItemTemplateReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    description: str
    item_type: str
    stackable: bool
    max_stack: int | None
    base_buy_price: int
    base_sell_price: int
    effect_type: str
    effect_value: int
    is_tradeable: bool
    item_metadata: dict[str, Any] | None
    external_asset_type: str | None
    external_asset_id: str | None
    created_at: datetime
    updated_at: datetime


class ItemTemplateUpdateDTO(BaseDTO):
    name: str | None = Field(default=None, max_length=100)
    description: str | None = None
    item_type: str | None = Field(default=None, max_length=20)
    stackable: bool | None = None
    max_stack: int | None = None
    base_buy_price: int | None = Field(default=None, ge=0)
    base_sell_price: int | None = Field(default=None, ge=0)
    effect_type: str | None = Field(default=None, max_length=30)
    effect_value: int | None = None
    is_tradeable: bool | None = None
    item_metadata: dict[str, Any] | None = None
    external_asset_type: str | None = Field(default=None, max_length=30)
    external_asset_id: str | None = Field(default=None, max_length=100)
