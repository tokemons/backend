import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import CurrentUser, DBSession, OptionalUser, require_permission
from src.modules.items import services
from src.modules.items.dto import (
    ItemTemplateCreateDTO,
    ItemTemplateReadDTO,
    ItemTemplateUpdateDTO,
)

router = APIRouter(prefix="/items", tags=["items"])


@router.get("")
async def list_items(
    _user: OptionalUser,
    session: DBSession,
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
    _user: OptionalUser,
    session: DBSession,
) -> ItemTemplateReadDTO:
    return await services.get_item_by_slug(session, slug)


@router.get("/{item_id}")
async def get_item_by_id(
    item_id: uuid.UUID,
    _user: OptionalUser,
    session: DBSession,
) -> ItemTemplateReadDTO:
    return await services.get_item_by_id(session, item_id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_item(
    data: ItemTemplateCreateDTO,
    user: CurrentUser,
    session: DBSession,
) -> ItemTemplateReadDTO:
    require_permission(user, "items.create")
    result = await services.create_item(session, data)
    await session.commit()
    return result


@router.patch("/{item_id}")
async def update_item(
    item_id: uuid.UUID,
    data: ItemTemplateUpdateDTO,
    user: CurrentUser,
    session: DBSession,
) -> ItemTemplateReadDTO:
    require_permission(user, "items.update")
    result = await services.update_item(session, item_id, data)
    await session.commit()
    return result


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    item_id: uuid.UUID,
    user: CurrentUser,
    session: DBSession,
) -> None:
    require_permission(user, "items.delete")
    await services.delete_item(session, item_id)
    await session.commit()
