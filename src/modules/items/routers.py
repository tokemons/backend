import uuid
from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.items import services
from src.modules.items.dto import (
    ItemTemplateCreateDTO,
    ItemTemplateReadDTO,
    ItemTemplateUpdateDTO,
)

router = APIRouter(prefix="/items", tags=["items"], route_class=AuthAwareDishkaRoute)


@router.get("")
async def list_items(
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[ItemTemplateReadDTO]:
    result = await services.get_items_paginated(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.get("/slug/{slug}")
async def get_item_by_slug(
    slug: str,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> ItemTemplateReadDTO:
    return await services.get_item_by_slug(session, slug)


@router.get("/{item_id}")
async def get_item_by_id(
    item_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> ItemTemplateReadDTO:
    return await services.get_item_by_id(session, item_id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_item(
    data: ItemTemplateCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> ItemTemplateReadDTO:
    require_permission(user, "items.create")
    result = await services.create_item(session, data)
    await session.commit()
    return result


@router.patch("/{item_id}")
async def update_item(
    item_id: uuid.UUID,
    data: ItemTemplateUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> ItemTemplateReadDTO:
    require_permission(user, "items.update")
    result = await services.update_item(session, item_id, data)
    await session.commit()
    return result


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    item_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "items.delete")
    await services.delete_item(session, item_id)
    await session.commit()
