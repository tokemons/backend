from typing import TYPE_CHECKING

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.inventory.dto import ConsumeItemResult, PlayerInventoryCreateDTO, PlayerInventoryReadDTO
from src.modules.inventory.repositories import PlayerInventoryRepository
from src.modules.items.constants import EffectType, ItemType
from src.modules.items.repositories import ItemTemplateRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.types.repositories import PaginatedResult


# ── Public (routers) ─────────────────────────────────────


async def get_inventory_paginated(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    limit: int = 20,
    offset: int = 0,
) -> "PaginatedResult[PlayerInventoryReadDTO]":
    repo = PlayerInventoryRepository(session)
    return await repo.get_by_character_paginated(character_id, limit, offset)


async def get_inventory_item(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    item_template_id: "uuid.UUID",
) -> PlayerInventoryReadDTO:
    repo = PlayerInventoryRepository(session)
    instance = await repo.get_by_character_and_item(character_id, item_template_id)
    if instance is None:
        msg = "Item not found in inventory"
        raise NotFoundError(msg)
    return PlayerInventoryReadDTO.model_validate(instance)


async def consume_item(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    item_template_id: "uuid.UUID",
) -> ConsumeItemResult:
    repo = PlayerInventoryRepository(session)
    instance = await repo.get_by_character_and_item(character_id, item_template_id)
    if instance is None:
        msg = "Item not found in inventory"
        raise NotFoundError(msg)

    item_repo = ItemTemplateRepository(session)
    item = await item_repo.get_by_id_or_raise(item_template_id, "Item template not found")

    if item.item_type != ItemType.CONSUMABLE:
        msg = "Only consumable items can be used"
        raise AppValidationError(msg)

    if item.effect_type == EffectType.NONE:
        msg = "Item has no effect"
        raise AppValidationError(msg)

    if instance.quantity > 1:
        instance.quantity -= 1
        remaining = instance.quantity
    else:
        await repo.delete(instance)
        remaining = 0

    return ConsumeItemResult(
        item_template_id=item_template_id,
        effect_type=EffectType(item.effect_type),
        effect_value=item.effect_value,
        remaining_quantity=remaining,
    )


async def remove_from_inventory(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    item_template_id: "uuid.UUID",
    quantity: int = 1,
) -> None:
    repo = PlayerInventoryRepository(session)
    instance = await repo.get_by_character_and_item(character_id, item_template_id)
    if instance is None:
        msg = "Item not found in inventory"
        raise NotFoundError(msg)

    if quantity > instance.quantity:
        msg = "Insufficient quantity"
        raise AppValidationError(msg)

    if quantity == instance.quantity:
        await repo.delete(instance)
    else:
        instance.quantity -= quantity


# ── Internal (shops, quests) ─────────────────────────────


async def add_to_inventory(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    item_template_id: "uuid.UUID",
    quantity: int = 1,
) -> PlayerInventoryReadDTO:
    item_repo = ItemTemplateRepository(session)
    item = await item_repo.get_by_id_or_raise(item_template_id, "Item template not found")

    repo = PlayerInventoryRepository(session)
    existing = await repo.get_by_character_and_item(character_id, item_template_id)

    if item.stackable:
        if existing is not None:
            new_qty = existing.quantity + quantity
            if item.max_stack is not None and new_qty > item.max_stack:
                msg = f"Exceeds max stack of {item.max_stack}"
                raise AppValidationError(msg)
            existing.quantity = new_qty
            return await repo.save(existing)
        if item.max_stack is not None and quantity > item.max_stack:
            msg = f"Exceeds max stack of {item.max_stack}"
            raise AppValidationError(msg)
    else:
        if existing is not None:
            msg = "Non-stackable item already in inventory"
            raise ConflictError(msg)
        quantity = 1

    create_dto = PlayerInventoryCreateDTO(
        character_id=character_id,
        item_template_id=item_template_id,
        quantity=quantity,
    )
    return await repo.save(create_dto)
