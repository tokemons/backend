import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.wild_encounters import services
from src.modules.wild_encounters.dto import (
    WildSpawnZoneCreateDTO,
    WildSpawnZoneListDTO,
    WildSpawnZoneReadDTO,
    WildSpawnZoneUpdateDTO,
)

spawn_zones_router = APIRouter(
    prefix="/wild/spawn-zones",
    tags=["wild / spawn zones"],
    route_class=AuthAwareDishkaRoute,
)


@spawn_zones_router.post("", status_code=status.HTTP_201_CREATED)
async def create_spawn_zone(
    data: WildSpawnZoneCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> WildSpawnZoneReadDTO:
    require_permission(user, "wild.manage")
    result = await services.create_spawn_zone(session, data)
    await session.commit()
    return result


@spawn_zones_router.get("/map/{map_id}")
async def list_spawn_zones_for_map(
    map_id: uuid.UUID,
    _user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[WildSpawnZoneListDTO]:
    result = await services.list_spawn_zones(session, map_id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@spawn_zones_router.get("/{zone_id}")
async def get_spawn_zone(
    zone_id: uuid.UUID,
    _user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> WildSpawnZoneReadDTO:
    return await services.get_spawn_zone(session, zone_id)


@spawn_zones_router.patch("/{zone_id}")
async def update_spawn_zone(
    zone_id: uuid.UUID,
    data: WildSpawnZoneUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> WildSpawnZoneReadDTO:
    require_permission(user, "wild.manage")
    result = await services.update_spawn_zone(session, zone_id, data)
    await session.commit()
    return result


@spawn_zones_router.delete("/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_spawn_zone(
    zone_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "wild.manage")
    await services.delete_spawn_zone(session, zone_id)
    await session.commit()
