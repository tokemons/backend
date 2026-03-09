from typing import TYPE_CHECKING

from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.repositories import apply_update
from src.modules.maps.repositories import MapRepository
from src.modules.wild_encounters.dto import WildSpawnZoneCreateDTO, WildSpawnZoneReadDTO, WildSpawnZoneUpdateDTO
from src.modules.wild_encounters.repositories import WildSpawnZoneRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.types.repositories import PaginatedResult
    from src.modules.wild_encounters.dto import WildSpawnZoneListDTO


async def create_spawn_zone(
    session: "AsyncSession",
    data: WildSpawnZoneCreateDTO,
) -> WildSpawnZoneReadDTO:
    if data.max_level < data.min_level:
        msg = "max_level must be >= min_level"
        raise AppValidationError(msg)

    map_repo = MapRepository(session)
    game_map = await map_repo.get_by_id(data.map_id)
    if game_map is None:
        msg = "Map not found"
        raise NotFoundError(msg)

    if not (0 <= data.x < game_map.width and 0 <= data.y < game_map.height):
        msg = f"Spawn zone position ({data.x}, {data.y}) is out of map bounds ({game_map.width}x{game_map.height})"
        raise AppValidationError(msg)

    if data.x + data.width > game_map.width or data.y + data.height > game_map.height:
        msg = "Spawn zone extends beyond map bounds"
        raise AppValidationError(msg)

    zone_repo = WildSpawnZoneRepository(session)
    return await zone_repo.save(data)


async def get_spawn_zone(
    session: "AsyncSession",
    zone_id: "uuid.UUID",
) -> WildSpawnZoneReadDTO:
    zone_repo = WildSpawnZoneRepository(session)
    instance = await zone_repo.get_by_id_with_species(zone_id)
    if instance is None:
        msg = "Spawn zone not found"
        raise NotFoundError(msg)
    return WildSpawnZoneReadDTO.model_validate(instance)


async def list_spawn_zones(
    session: "AsyncSession",
    map_id: "uuid.UUID",
    limit: int = 20,
    offset: int = 0,
) -> "PaginatedResult[WildSpawnZoneListDTO]":
    zone_repo = WildSpawnZoneRepository(session)
    return await zone_repo.get_zones_for_map_paginated(map_id, limit, offset)


async def update_spawn_zone(
    session: "AsyncSession",
    zone_id: "uuid.UUID",
    data: WildSpawnZoneUpdateDTO,
) -> WildSpawnZoneReadDTO:
    zone_repo = WildSpawnZoneRepository(session)
    instance = await zone_repo.get_by_id_with_species(zone_id)
    if instance is None:
        msg = "Spawn zone not found"
        raise NotFoundError(msg)

    update_data = data.model_dump(exclude_unset=True)

    new_min = update_data.get("min_level", instance.min_level)
    new_max = update_data.get("max_level", instance.max_level)
    if new_max < new_min:
        msg = "max_level must be >= min_level"
        raise AppValidationError(msg)

    new_x = update_data.get("x", instance.x)
    new_y = update_data.get("y", instance.y)
    new_width = update_data.get("width", instance.width)
    new_height = update_data.get("height", instance.height)

    map_repo = MapRepository(session)
    game_map = await map_repo.get_by_id(instance.map_id)
    if game_map is not None:
        if not (0 <= new_x < game_map.width and 0 <= new_y < game_map.height):
            msg = f"Spawn zone position ({new_x}, {new_y}) is out of map bounds"
            raise AppValidationError(msg)
        if new_x + new_width > game_map.width or new_y + new_height > game_map.height:
            msg = "Spawn zone extends beyond map bounds"
            raise AppValidationError(msg)

    apply_update(instance, data)
    return await zone_repo.save(instance)


async def delete_spawn_zone(
    session: "AsyncSession",
    zone_id: "uuid.UUID",
) -> None:
    zone_repo = WildSpawnZoneRepository(session)
    instance = await zone_repo.get_by_id_or_raise(zone_id, "Spawn zone not found")
    await zone_repo.delete(instance)
