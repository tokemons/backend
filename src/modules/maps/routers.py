import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import CurrentUser, DBSession, OptionalUser, require_permission
from src.modules.maps.constants import MAX_EDITOR_PORTALS
from src.modules.maps.dto import (
    CollisionRegionFillDTO,
    CollisionReplaceDTO,
    CollisionTileBatchDTO,
    MapCreateDTO,
    MapEditorDTO,
    MapPortalCreateDTO,
    MapPortalReadDTO,
    MapPortalUpdateDTO,
    MapReadDTO,
    MapUpdateDTO,
)
from src.modules.maps.factories import (
    create_map_collision_service,
    create_map_portal_service,
    create_map_service,
)

router = APIRouter(prefix="/maps", tags=["maps"])


# ── Map CRUD ──────────────────────────────────────────────


@router.get("")
async def list_maps(
    _user: OptionalUser,
    session: DBSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[MapReadDTO]:
    service = create_map_service(session)
    result = await service.get_paginated(limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{map_id}")
async def get_map_by_id(
    map_id: uuid.UUID,
    _user: OptionalUser,
    session: DBSession,
) -> MapReadDTO:
    service = create_map_service(session)
    return await service.get_by_id(map_id)


@router.get("/slug/{slug}")
async def get_map_by_slug(
    slug: str,
    _user: OptionalUser,
    session: DBSession,
) -> MapReadDTO:
    service = create_map_service(session)
    return await service.get_by_slug(slug)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_map(
    data: MapCreateDTO,
    user: CurrentUser,
    session: DBSession,
) -> MapReadDTO:
    require_permission(user, "maps.create")
    service = create_map_service(session)
    result = await service.create(data)
    await session.commit()
    return result


@router.patch("/{map_id}")
async def update_map(
    map_id: uuid.UUID,
    data: MapUpdateDTO,
    user: CurrentUser,
    session: DBSession,
) -> MapReadDTO:
    require_permission(user, "maps.update")
    service = create_map_service(session)
    result = await service.update(map_id, data)
    await session.commit()
    return result


@router.delete("/{map_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_map(
    map_id: uuid.UUID,
    user: CurrentUser,
    session: DBSession,
) -> None:
    require_permission(user, "maps.delete")
    service = create_map_service(session)
    await service.delete(map_id)
    await session.commit()


# ── Portal CRUD ───────────────────────────────────────────


@router.get("/{map_id}/portals")
async def list_portals(
    map_id: uuid.UUID,
    _user: OptionalUser,
    session: DBSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[MapPortalReadDTO]:
    service = create_map_portal_service(session)
    result = await service.get_portals_for_map(map_id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{map_id}/portals/{portal_id}")
async def get_portal(
    map_id: uuid.UUID,
    portal_id: uuid.UUID,
    _user: OptionalUser,
    session: DBSession,
) -> MapPortalReadDTO:
    service = create_map_portal_service(session)
    return await service.get_by_id(map_id, portal_id)


@router.post("/{map_id}/portals", status_code=status.HTTP_201_CREATED)
async def create_portal(
    map_id: uuid.UUID,
    data: MapPortalCreateDTO,
    user: CurrentUser,
    session: DBSession,
) -> MapPortalReadDTO:
    require_permission(user, "maps.portals.create")
    service = create_map_portal_service(session)
    result = await service.create(map_id, data)
    await session.commit()
    return result


@router.patch("/{map_id}/portals/{portal_id}")
async def update_portal(
    map_id: uuid.UUID,
    portal_id: uuid.UUID,
    data: MapPortalUpdateDTO,
    user: CurrentUser,
    session: DBSession,
) -> MapPortalReadDTO:
    require_permission(user, "maps.portals.update")
    service = create_map_portal_service(session)
    result = await service.update(map_id, portal_id, data)
    await session.commit()
    return result


@router.delete("/{map_id}/portals/{portal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_portal(
    map_id: uuid.UUID,
    portal_id: uuid.UUID,
    user: CurrentUser,
    session: DBSession,
) -> None:
    require_permission(user, "maps.portals.delete")
    service = create_map_portal_service(session)
    await service.delete(map_id, portal_id)
    await session.commit()


# ── Collision ─────────────────────────────────────────────


@router.get("/{map_id}/collision")
async def get_collision(
    map_id: uuid.UUID,
    _user: OptionalUser,
    session: DBSession,
) -> list[list[int]] | None:
    service = create_map_collision_service(session)
    return await service.get_collision(map_id)


@router.put("/{map_id}/collision", status_code=status.HTTP_204_NO_CONTENT)
async def replace_collision(
    map_id: uuid.UUID,
    data: CollisionReplaceDTO,
    user: CurrentUser,
    session: DBSession,
) -> None:
    require_permission(user, "maps.collision.update")
    service = create_map_collision_service(session)
    await service.replace_collision(map_id, data.data)
    await session.commit()


@router.patch("/{map_id}/collision/tiles", status_code=status.HTTP_204_NO_CONTENT)
async def update_collision_tiles(
    map_id: uuid.UUID,
    data: CollisionTileBatchDTO,
    user: CurrentUser,
    session: DBSession,
) -> None:
    require_permission(user, "maps.collision.update")
    service = create_map_collision_service(session)
    await service.update_tiles(map_id, data.tiles)
    await session.commit()


@router.post("/{map_id}/collision/fill", status_code=status.HTTP_204_NO_CONTENT)
async def region_fill(
    map_id: uuid.UUID,
    data: CollisionRegionFillDTO,
    user: CurrentUser,
    session: DBSession,
) -> None:
    require_permission(user, "maps.collision.update")
    service = create_map_collision_service(session)
    await service.region_fill(map_id, data)
    await session.commit()


# ── Editor ────────────────────────────────────────────────


@router.get("/{map_id}/editor")
async def get_editor_data(
    map_id: uuid.UUID,
    user: CurrentUser,
    session: DBSession,
) -> MapEditorDTO:
    require_permission(user, "maps.editor")
    map_service = create_map_service(session)
    portal_service = create_map_portal_service(session)

    map_data = await map_service.get_by_id(map_id)
    portals_result = await portal_service.get_portals_for_map(map_id, limit=MAX_EDITOR_PORTALS, offset=0)

    return MapEditorDTO(map=map_data, portals=list(portals_result.items))
