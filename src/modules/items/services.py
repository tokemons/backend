import uuid

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.items.dto import (
    ItemTemplateCreateDTO,
    ItemTemplateReadDTO,
    ItemTemplateUpdateDTO,
)
from src.modules.items.repositories import ItemTemplateRepository


class ItemTemplateService:
    def __init__(self, item_repo: ItemTemplateRepository) -> None:
        self._item_repo = item_repo

    @staticmethod
    def _validate_max_stack(max_stack: int | None) -> None:
        if max_stack is not None and max_stack < 1:
            msg = "max_stack must be >= 1 if set"
            raise ValidationError(msg)

    async def create(self, data: ItemTemplateCreateDTO) -> ItemTemplateReadDTO:
        self._validate_max_stack(data.max_stack)

        existing = await self._item_repo.get_by_slug(data.slug)
        if existing is not None:
            msg = f"Item with slug '{data.slug}' already exists"
            raise ConflictError(msg)

        return await self._item_repo.save(data)

    async def get_by_id(self, item_id: uuid.UUID) -> ItemTemplateReadDTO:
        instance = await self._item_repo.get_by_id(item_id)
        if instance is None:
            msg = "Item not found"
            raise NotFoundError(msg)
        return ItemTemplateReadDTO.model_validate(instance)

    async def get_by_slug(self, slug: str) -> ItemTemplateReadDTO:
        instance = await self._item_repo.get_by_slug(slug)
        if instance is None:
            msg = f"Item with slug '{slug}' not found"
            raise NotFoundError(msg)
        return ItemTemplateReadDTO.model_validate(instance)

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
        instance = await self._item_repo.get_by_id(item_id)
        if instance is None:
            msg = "Item not found"
            raise NotFoundError(msg)

        update_data = data.model_dump(exclude_unset=True)

        if "max_stack" in update_data:
            self._validate_max_stack(update_data["max_stack"])

        for field, value in update_data.items():
            setattr(instance, field, value)

        return await self._item_repo.save(instance)

    async def delete(self, item_id: uuid.UUID) -> None:
        instance = await self._item_repo.get_by_id(item_id)
        if instance is None:
            msg = "Item not found"
            raise NotFoundError(msg)
        await self._item_repo.delete(instance)
