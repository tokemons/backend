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
from src.modules.maps.dto import MapPortalCreateDTO, MapPortalReadDTO, MapPortalUpdateDTO

portals_router = APIRouter(prefix="/maps", tags=["maps / portals"], route_class=AuthAwareDishkaRoute)


@portals_router.get("/{map_id}/portals")
async def list_portals(
    map_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[MapPortalReadDTO]:
    result = await services.get_portals_for_map(session, map_id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@portals_router.get("/{map_id}/portals/{portal_id}")
async def get_portal(
    map_id: uuid.UUID,
    portal_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> MapPortalReadDTO:
    return await services.get_portal_by_id(session, map_id, portal_id)


@portals_router.post("/{map_id}/portals", status_code=status.HTTP_201_CREATED)
async def create_portal(
    map_id: uuid.UUID,
    data: MapPortalCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> MapPortalReadDTO:
    require_permission(user, "maps.portals.create")
    result = await services.create_portal(session, map_id, data)
    await session.commit()
    return result


@portals_router.patch("/{map_id}/portals/{portal_id}")
async def update_portal(
    map_id: uuid.UUID,
    portal_id: uuid.UUID,
    data: MapPortalUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> MapPortalReadDTO:
    require_permission(user, "maps.portals.update")
    result = await services.update_portal(session, map_id, portal_id, data)
    await session.commit()
    return result


@portals_router.delete("/{map_id}/portals/{portal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_portal(
    map_id: uuid.UUID,
    portal_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "maps.portals.delete")
    await services.delete_portal(session, map_id, portal_id)
    await session.commit()
