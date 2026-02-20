import re
import uuid

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.items.dto import (
    ItemTemplateCreateDTO,
    ItemTemplateReadDTO,
    ItemTemplateUpdateDTO,
)
from src.modules.items.repositories import ItemTemplateRepository

SLUG_PATTERN = re.compile(r"^[a-z0-9-]+$")


class ItemTemplateService:
    def __init__(self, item_repo: ItemTemplateRepository) -> None:
        self._item_repo = item_repo

    def _validate_slug(self, slug: str) -> None:
        if not SLUG_PATTERN.match(slug):
            msg = f"Invalid slug format: '{slug}'. Must match ^[a-z0-9-]+$"
            raise ValidationError(msg)

    def _validate_prices(self, buy_price: int, sell_price: int) -> None:
        if buy_price < 0:
            msg = "base_buy_price must be non-negative"
            raise ValidationError(msg)
        if sell_price < 0:
            msg = "base_sell_price must be non-negative"
            raise ValidationError(msg)

    def _validate_max_stack(self, max_stack: int | None) -> None:
        if max_stack is not None and max_stack < 1:
            msg = "max_stack must be >= 1 if set"
            raise ValidationError(msg)

    async def create(self, data: ItemTemplateCreateDTO) -> ItemTemplateReadDTO:
        self._validate_slug(data.slug)
        self._validate_prices(data.base_buy_price, data.base_sell_price)
        self._validate_max_stack(data.max_stack)

        existing = await self._item_repo.get_by_slug(data.slug)
        if existing is not None:
            msg = f"Item with slug '{data.slug}' already exists"
            raise ConflictError(msg)

        return await self._item_repo.save(data)

    async def get_by_id(self, item_id: uuid.UUID) -> ItemTemplateReadDTO:
        model = await self._item_repo.get_by_id(item_id)
        if model is None:
            msg = "Item not found"
            raise NotFoundError(msg)
        return ItemTemplateReadDTO.model_validate(model)

    async def get_by_slug(self, slug: str) -> ItemTemplateReadDTO:
        model = await self._item_repo.get_by_slug(slug)
        if model is None:
            msg = f"Item with slug '{slug}' not found"
            raise NotFoundError(msg)
        return ItemTemplateReadDTO.model_validate(model)

    async def get_paginated(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[ItemTemplateReadDTO]:
        return await self._item_repo.get_paginated(limit=limit, offset=offset)

    async def update(
        self,
        item_id: uuid.UUID,
        data: ItemTemplateUpdateDTO,
    ) -> ItemTemplateReadDTO:
        model = await self._item_repo.get_by_id(item_id)
        if model is None:
            msg = "Item not found"
            raise NotFoundError(msg)

        update_data = data.model_dump(exclude_unset=True)

        if "base_buy_price" in update_data or "base_sell_price" in update_data:
            buy = update_data.get("base_buy_price", model.base_buy_price)
            sell = update_data.get("base_sell_price", model.base_sell_price)
            self._validate_prices(buy, sell)

        if "max_stack" in update_data:
            self._validate_max_stack(update_data["max_stack"])

        for field, value in update_data.items():
            setattr(model, field, value)

        return await self._item_repo.save(model)

    async def delete(self, item_id: uuid.UUID) -> None:
        model = await self._item_repo.get_by_id(item_id)
        if model is None:
            msg = "Item not found"
            raise NotFoundError(msg)
        await self._item_repo.delete(model)
