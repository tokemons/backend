import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.inventory import services
from src.modules.inventory.dto import (
    PlayerInventoryReadDTO,
    UseItemRequestDTO,
    UseItemResponseDTO,
)
from src.modules.player_creatures import services as pc_services

router = APIRouter(prefix="/inventory", tags=["inventory"], route_class=AuthAwareDishkaRoute)


@router.get("")
async def list_inventory(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[PlayerInventoryReadDTO]:
    character = await get_character_for_user(session, user)
    result = await services.get_inventory_paginated(session, character.id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{item_template_id}")
async def get_inventory_item(
    item_template_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerInventoryReadDTO:
    character = await get_character_for_user(session, user)
    return await services.get_inventory_item(session, character.id, item_template_id)


@router.post("/use")
async def use_item(
    data: UseItemRequestDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> UseItemResponseDTO:
    character = await get_character_for_user(session, user)
    result = await services.consume_item(session, character.id, data.item_template_id)
    message = await pc_services.apply_item_effect(
        session,
        data.target_creature_id,
        character.id,
        result.effect_type,
        result.effect_value,
    )
    await session.commit()
    return UseItemResponseDTO(
        item_template_id=data.item_template_id,
        remaining_quantity=result.remaining_quantity,
        effect_type=result.effect_type,
        effect_value=result.effect_value,
        target_creature_id=data.target_creature_id,
        message=message,
    )
