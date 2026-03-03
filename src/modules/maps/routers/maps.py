import uuid
from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.maps import services
from src.modules.maps.dto import MapCreateDTO, MapReadDTO, MapUpdateDTO

maps_router = APIRouter(prefix="/maps", tags=["maps"], route_class=AuthAwareDishkaRoute)


@maps_router.get("")
async def list_maps(
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[MapReadDTO]:
    result = await services.get_maps_paginated(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@maps_router.get("/{map_id}")
async def get_map_by_id(
    map_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> MapReadDTO:
    return await services.get_map_by_id(session, map_id)


@maps_router.get("/slug/{slug}")
async def get_map_by_slug(
    slug: str,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> MapReadDTO:
    return await services.get_map_by_slug(session, slug)


@maps_router.post("", status_code=status.HTTP_201_CREATED)
async def create_map(
    data: MapCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> MapReadDTO:
    require_permission(user, "maps.create")
    result = await services.create_map(session, data)
    await session.commit()
    return result


@maps_router.patch("/{map_id}")
async def update_map(
    map_id: uuid.UUID,
    data: MapUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> MapReadDTO:
    require_permission(user, "maps.update")
    result = await services.update_map(session, map_id, data)
    await session.commit()
    return result


@maps_router.delete("/{map_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_map(
    map_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "maps.delete")
    await services.delete_map(session, map_id)
    await session.commit()
