from typing import TYPE_CHECKING

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.types.repositories import PaginatedResult, apply_update
from src.modules.maps.dto import (
    CollisionRegionFillDTO,
    CollisionTileUpdateDTO,
    MapCreateDTO,
    MapPortalCreateDTO,
    MapPortalReadDTO,
    MapPortalUpdateDTO,
    MapReadDTO,
    MapUpdateDTO,
)
from src.modules.maps.models import Map, MapPortal
from src.modules.maps.repositories import MapPortalRepository, MapRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

# ── Shared Validators ────────────────────────────────────


def validate_position(width: int, height: int, x: int, y: int) -> bool:
    return 0 <= x < width and 0 <= y < height


def _validate_spawn_position(width: int, height: int, x: int, y: int) -> None:
    if not (0 <= x < width and 0 <= y < height):
        msg = f"Spawn position ({x}, {y}) is out of map bounds ({width}x{height})"
        raise ValidationError(msg)


def _validate_portal_source_area(
    from_map: Map,
    from_x: int,
    from_y: int,
    width: int,
    height: int,
) -> None:
    if not (0 <= from_x < from_map.width and 0 <= from_y < from_map.height):
        msg = f"Portal source origin ({from_x}, {from_y}) is out of map bounds"
        raise ValidationError(msg)
    if not (from_x + width <= from_map.width and from_y + height <= from_map.height):
        msg = "Portal source area extends beyond map bounds"
        raise ValidationError(msg)


def _validate_portal_destination(to_map: Map, to_x: int, to_y: int) -> None:
    if not (0 <= to_x < to_map.width and 0 <= to_y < to_map.height):
        msg = f"Portal destination ({to_x}, {to_y}) is out of target map bounds"
        raise ValidationError(msg)


def _validate_collision_dimensions(width: int, height: int, data: list[list[int]]) -> None:
    if len(data) != height:
        msg = f"Collision data must have {height} rows, got {len(data)}"
        raise ValidationError(msg)
    for i, row in enumerate(data):
        if len(row) != width:
            msg = f"Row {i} must have {width} columns, got {len(row)}"
            raise ValidationError(msg)


def _validate_region_in_bounds(
    width: int,
    height: int,
    region: CollisionRegionFillDTO,
) -> None:
    if region.x + region.width > width or region.y + region.height > height:
        msg = "Fill region extends beyond map bounds"
        raise ValidationError(msg)


# ── Map CRUD ─────────────────────────────────────────────


async def create_map(session: AsyncSession, data: MapCreateDTO) -> MapReadDTO:
    repo = MapRepository(session)
    existing = await repo.get_by_slug(data.slug)
    if existing is not None:
        msg = f"Map with slug '{data.slug}' already exists"
        raise ConflictError(msg)

    _validate_spawn_position(data.width, data.height, data.default_spawn_x, data.default_spawn_y)
    return await repo.save(data)


async def get_map_by_id(session: AsyncSession, map_id: uuid.UUID) -> MapReadDTO:
    repo = MapRepository(session)
    instance = await repo.get_by_id_or_raise(map_id, "Map not found")
    return MapReadDTO.model_validate(instance)


async def get_map_by_slug(session: AsyncSession, slug: str) -> MapReadDTO:
    repo = MapRepository(session)
    instance = await repo.get_by_slug(slug)
    if instance is None:
        msg = f"Map with slug '{slug}' not found"
        raise NotFoundError(msg)
    return MapReadDTO.model_validate(instance)


async def get_maps_paginated(
    session: AsyncSession,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[MapReadDTO]:
    repo = MapRepository(session)
    return await repo.get_paginated(limit=limit, offset=offset)


async def update_map(session: AsyncSession, map_id: uuid.UUID, data: MapUpdateDTO) -> MapReadDTO:
    repo = MapRepository(session)
    instance = await repo.get_by_id_or_raise(map_id, "Map not found")

    update_data = data.model_dump(exclude_unset=True)
    dimensions_changed = "width" in update_data or "height" in update_data

    apply_update(instance, data)

    _validate_spawn_position(instance.width, instance.height, instance.default_spawn_x, instance.default_spawn_y)

    if dimensions_changed and instance.collision_data is not None:
        instance.collision_data = None

    return await repo.save(instance)


async def delete_map(session: AsyncSession, map_id: uuid.UUID) -> None:
    repo = MapRepository(session)
    instance = await repo.get_by_id_or_raise(map_id, "Map not found")
    await repo.delete(instance)


# ── Portal CRUD ──────────────────────────────────────────


async def create_portal(session: AsyncSession, from_map_id: uuid.UUID, data: MapPortalCreateDTO) -> MapPortalReadDTO:
    map_repo = MapRepository(session)
    portal_repo = MapPortalRepository(session)

    from_map = await map_repo.get_by_id(from_map_id)
    if from_map is None:
        msg = "Source map not found"
        raise NotFoundError(msg)

    to_map = await map_repo.get_by_id(data.to_map_id)
    if to_map is None:
        msg = "Target map not found"
        raise NotFoundError(msg)

    _validate_portal_source_area(from_map, data.from_x, data.from_y, data.width, data.height)
    _validate_portal_destination(to_map, data.to_x, data.to_y)

    portal_model_data = data.model_dump()
    portal_model_data["from_map_id"] = from_map_id
    portal = MapPortal(**portal_model_data)
    return await portal_repo.save(portal)


async def get_portal_by_id(session: AsyncSession, map_id: uuid.UUID, portal_id: uuid.UUID) -> MapPortalReadDTO:
    portal_repo = MapPortalRepository(session)
    portal = await portal_repo.get_by_id(portal_id)
    if portal is None or portal.from_map_id != map_id:
        msg = "Portal not found"
        raise NotFoundError(msg)
    return MapPortalReadDTO.model_validate(portal)


async def get_portals_for_map(
    session: AsyncSession,
    map_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[MapPortalReadDTO]:
    portal_repo = MapPortalRepository(session)
    return await portal_repo.get_portals_for_map(map_id, limit=limit, offset=offset)


async def update_portal(
    session: AsyncSession,
    map_id: uuid.UUID,
    portal_id: uuid.UUID,
    data: MapPortalUpdateDTO,
) -> MapPortalReadDTO:
    map_repo = MapRepository(session)
    portal_repo = MapPortalRepository(session)

    portal = await portal_repo.get_by_id(portal_id)
    if portal is None or portal.from_map_id != map_id:
        msg = "Portal not found"
        raise NotFoundError(msg)

    update_data = data.model_dump(exclude_unset=True)

    to_map_id = update_data.get("to_map_id", portal.to_map_id)
    to_map = await map_repo.get_by_id(to_map_id)
    if to_map is None:
        msg = "Target map not found"
        raise NotFoundError(msg)

    apply_update(portal, data)

    from_map = await map_repo.get_by_id(map_id)
    if from_map is None:
        msg = "Source map not found"
        raise NotFoundError(msg)

    _validate_portal_source_area(from_map, portal.from_x, portal.from_y, portal.width, portal.height)
    _validate_portal_destination(to_map, portal.to_x, portal.to_y)

    return await portal_repo.save(portal)


async def delete_portal(session: AsyncSession, map_id: uuid.UUID, portal_id: uuid.UUID) -> None:
    portal_repo = MapPortalRepository(session)
    portal = await portal_repo.get_by_id(portal_id)
    if portal is None or portal.from_map_id != map_id:
        msg = "Portal not found"
        raise NotFoundError(msg)
    await portal_repo.delete(portal)


# ── Collision ────────────────────────────────────────────


async def get_collision(session: AsyncSession, map_id: uuid.UUID) -> list[list[int]] | None:
    repo = MapRepository(session)
    instance = await repo.get_by_id_or_raise(map_id, "Map not found")
    return instance.collision_data


async def replace_collision(session: AsyncSession, map_id: uuid.UUID, data: list[list[int]]) -> None:
    repo = MapRepository(session)
    instance = await repo.get_by_id_or_raise(map_id, "Map not found")

    _validate_collision_dimensions(instance.width, instance.height, data)
    instance.collision_data = data
    await repo.save_jsonb(instance)


async def update_tiles(
    session: AsyncSession,
    map_id: uuid.UUID,
    tiles: list[CollisionTileUpdateDTO],
) -> None:
    repo = MapRepository(session)
    instance = await repo.get_by_id_or_raise(map_id, "Map not found")

    collision = instance.collision_data
    if collision is None:
        msg = "Collision data not initialized. Use PUT to set initial data."
        raise ValidationError(msg)

    for tile in tiles:
        if not validate_position(instance.width, instance.height, tile.x, tile.y):
            msg = f"Tile position ({tile.x}, {tile.y}) is out of map bounds"
            raise ValidationError(msg)
        collision[tile.y][tile.x] = tile.value

    instance.collision_data = [row[:] for row in collision]
    await repo.save_jsonb(instance)


async def region_fill(
    session: AsyncSession,
    map_id: uuid.UUID,
    region: CollisionRegionFillDTO,
) -> None:
    repo = MapRepository(session)
    instance = await repo.get_by_id_or_raise(map_id, "Map not found")

    collision = instance.collision_data
    if collision is None:
        msg = "Collision data not initialized. Use PUT to set initial data."
        raise ValidationError(msg)

    _validate_region_in_bounds(instance.width, instance.height, region)

    for y in range(region.y, region.y + region.height):
        for x in range(region.x, region.x + region.width):
            collision[y][x] = region.value

    instance.collision_data = [row[:] for row in collision]
    await repo.save_jsonb(instance)
