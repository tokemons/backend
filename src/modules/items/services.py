from typing import TYPE_CHECKING

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.types.repositories import PaginatedResult, apply_update
from src.modules.items.dto import (
    ItemTemplateCreateDTO,
    ItemTemplateReadDTO,
    ItemTemplateUpdateDTO,
)
from src.modules.items.repositories import ItemTemplateRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession


def _validate_max_stack(max_stack: int | None) -> None:
    if max_stack is not None and max_stack < 1:
        msg = "max_stack must be >= 1 if set"
        raise ValidationError(msg)


async def create_item(session: AsyncSession, data: ItemTemplateCreateDTO) -> ItemTemplateReadDTO:
    _validate_max_stack(data.max_stack)
    repo = ItemTemplateRepository(session)
    existing = await repo.get_by_slug(data.slug)
    if existing is not None:
        msg = f"Item with slug '{data.slug}' already exists"
        raise ConflictError(msg)
    return await repo.save(data)


async def get_item_by_id(session: AsyncSession, item_id: uuid.UUID) -> ItemTemplateReadDTO:
    repo = ItemTemplateRepository(session)
    instance = await repo.get_by_id_or_raise(item_id, "Item not found")
    return ItemTemplateReadDTO.model_validate(instance)


async def get_item_by_slug(session: AsyncSession, slug: str) -> ItemTemplateReadDTO:
    repo = ItemTemplateRepository(session)
    instance = await repo.get_by_slug(slug)
    if instance is None:
        msg = f"Item with slug '{slug}' not found"
        raise NotFoundError(msg)
    return ItemTemplateReadDTO.model_validate(instance)


async def get_items_paginated(
    session: AsyncSession,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[ItemTemplateReadDTO]:
    repo = ItemTemplateRepository(session)
    return await repo.get_paginated(limit=limit, offset=offset)


async def update_item(
    session: AsyncSession,
    item_id: uuid.UUID,
    data: ItemTemplateUpdateDTO,
) -> ItemTemplateReadDTO:
    repo = ItemTemplateRepository(session)
    instance = await repo.get_by_id_or_raise(item_id, "Item not found")

    update_data = data.model_dump(exclude_unset=True)
    if "max_stack" in update_data:
        _validate_max_stack(update_data["max_stack"])

    apply_update(instance, data)
    return await repo.save(instance)


async def delete_item(session: AsyncSession, item_id: uuid.UUID) -> None:
    repo = ItemTemplateRepository(session)
    instance = await repo.get_by_id_or_raise(item_id, "Item not found")
    await repo.delete(instance)
