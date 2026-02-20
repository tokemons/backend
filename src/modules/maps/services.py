import uuid

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.types.repositories import PaginatedResult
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
from src.modules.maps.models import Map
from src.modules.maps.repositories import MapPortalRepository, MapRepository


class MapService:
    def __init__(self, map_repo: MapRepository) -> None:
        self._map_repo = map_repo

    async def create(self, data: MapCreateDTO) -> MapReadDTO:
        existing = await self._map_repo.get_by_slug(data.slug)
        if existing is not None:
            msg = f"Map with slug '{data.slug}' already exists"
            raise ConflictError(msg)

        self._validate_spawn_position(data.width, data.height, data.default_spawn_x, data.default_spawn_y)
        return await self._map_repo.save(data)

    async def get_by_id(self, map_id: uuid.UUID) -> MapReadDTO:
        model = await self._map_repo.get_by_id(map_id)
        if model is None:
            msg = "Map not found"
            raise NotFoundError(msg)
        return MapReadDTO.model_validate(model)

    async def get_by_slug(self, slug: str) -> MapReadDTO:
        model = await self._map_repo.get_by_slug(slug)
        if model is None:
            msg = f"Map with slug '{slug}' not found"
            raise NotFoundError(msg)
        return MapReadDTO.model_validate(model)

    async def get_paginated(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[MapReadDTO]:
        return await self._map_repo.get_paginated(limit=limit, offset=offset)

    async def update(self, map_id: uuid.UUID, data: MapUpdateDTO) -> MapReadDTO:
        model = await self._map_repo.get_by_id(map_id)
        if model is None:
            msg = "Map not found"
            raise NotFoundError(msg)

        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(model, field, value)

        # Validate spawn after update
        width = update_data.get("width", model.width)
        height = update_data.get("height", model.height)
        spawn_x = update_data.get("default_spawn_x", model.default_spawn_x)
        spawn_y = update_data.get("default_spawn_y", model.default_spawn_y)
        self._validate_spawn_position(width, height, spawn_x, spawn_y)

        return await self._map_repo.save(model)

    async def delete(self, map_id: uuid.UUID) -> None:
        model = await self._map_repo.get_by_id(map_id)
        if model is None:
            msg = "Map not found"
            raise NotFoundError(msg)
        await self._map_repo.delete(model)

    @staticmethod
    def validate_position(width: int, height: int, x: int, y: int) -> bool:
        return 0 <= x < width and 0 <= y < height

    @staticmethod
    def _validate_spawn_position(width: int, height: int, x: int, y: int) -> None:
        if not (0 <= x < width and 0 <= y < height):
            msg = f"Spawn position ({x}, {y}) is out of map bounds ({width}x{height})"
            raise ValidationError(msg)


class MapPortalService:
    def __init__(
        self,
        portal_repo: MapPortalRepository,
        map_repo: MapRepository,
    ) -> None:
        self._portal_repo = portal_repo
        self._map_repo = map_repo

    async def create(self, from_map_id: uuid.UUID, data: MapPortalCreateDTO) -> MapPortalReadDTO:
        from_map = await self._map_repo.get_by_id(from_map_id)
        if from_map is None:
            msg = "Source map not found"
            raise NotFoundError(msg)

        to_map = await self._map_repo.get_by_id(data.to_map_id)
        if to_map is None:
            msg = "Target map not found"
            raise NotFoundError(msg)

        # Validate portal source area within source map
        self._validate_portal_source(from_map, data)
        # Validate portal destination within target map
        self._validate_portal_dest(to_map, data)

        # Build the model with from_map_id
        portal_model_data = data.model_dump()
        portal_model_data["from_map_id"] = from_map_id
        from src.modules.maps.models import MapPortal

        portal = MapPortal(**portal_model_data)
        return await self._portal_repo.save_model(portal)

    async def get_by_id(self, map_id: uuid.UUID, portal_id: uuid.UUID) -> MapPortalReadDTO:
        portal = await self._portal_repo.get_by_id(portal_id)
        if portal is None or portal.from_map_id != map_id:
            msg = "Portal not found"
            raise NotFoundError(msg)
        return MapPortalReadDTO.model_validate(portal)

    async def get_portals_for_map(self, map_id: uuid.UUID) -> list[MapPortalReadDTO]:
        return await self._portal_repo.get_portals_for_map(map_id)

    async def update(
        self,
        map_id: uuid.UUID,
        portal_id: uuid.UUID,
        data: MapPortalUpdateDTO,
    ) -> MapPortalReadDTO:
        portal = await self._portal_repo.get_by_id(portal_id)
        if portal is None or portal.from_map_id != map_id:
            msg = "Portal not found"
            raise NotFoundError(msg)

        update_data = data.model_dump(exclude_unset=True)

        # If to_map_id changes, validate new target
        to_map_id = update_data.get("to_map_id", portal.to_map_id)
        to_map = await self._map_repo.get_by_id(to_map_id)
        if to_map is None:
            msg = "Target map not found"
            raise NotFoundError(msg)

        for field, value in update_data.items():
            setattr(portal, field, value)

        # Validate source area
        from_map = await self._map_repo.get_by_id(map_id)
        if from_map is None:
            msg = "Source map not found"
            raise NotFoundError(msg)

        source_dto = MapPortalCreateDTO(
            from_x=portal.from_x,
            from_y=portal.from_y,
            width=portal.width,
            height=portal.height,
            to_map_id=portal.to_map_id,
            to_x=portal.to_x,
            to_y=portal.to_y,
        )
        self._validate_portal_source(from_map, source_dto)
        self._validate_portal_dest(to_map, source_dto)

        return await self._portal_repo.save_model(portal)

    async def delete(self, map_id: uuid.UUID, portal_id: uuid.UUID) -> None:
        portal = await self._portal_repo.get_by_id(portal_id)
        if portal is None or portal.from_map_id != map_id:
            msg = "Portal not found"
            raise NotFoundError(msg)
        await self._portal_repo.delete(portal)

    @staticmethod
    def _validate_portal_source(from_map: Map, data: MapPortalCreateDTO) -> None:
        width = from_map.width
        height = from_map.height
        if not (0 <= data.from_x < width and 0 <= data.from_y < height):
            msg = f"Portal source origin ({data.from_x}, {data.from_y}) is out of map bounds"
            raise ValidationError(msg)
        if not (data.from_x + data.width <= width and data.from_y + data.height <= height):
            msg = "Portal source area extends beyond map bounds"
            raise ValidationError(msg)

    @staticmethod
    def _validate_portal_dest(to_map: Map, data: MapPortalCreateDTO) -> None:
        width = to_map.width
        height = to_map.height
        if not (0 <= data.to_x < width and 0 <= data.to_y < height):
            msg = f"Portal destination ({data.to_x}, {data.to_y}) is out of target map bounds"
            raise ValidationError(msg)


class MapCollisionService:
    def __init__(self, map_repo: MapRepository) -> None:
        self._map_repo = map_repo

    async def get_collision(self, map_id: uuid.UUID) -> list[list[int]] | None:
        model = await self._map_repo.get_by_id(map_id)
        if model is None:
            msg = "Map not found"
            raise NotFoundError(msg)
        return model.collision_data

    async def replace_collision(self, map_id: uuid.UUID, data: list[list[int]]) -> None:
        model = await self._map_repo.get_by_id(map_id)
        if model is None:
            msg = "Map not found"
            raise NotFoundError(msg)

        self._validate_dimensions(model.width, model.height, data)
        model.collision_data = data
        await self._map_repo.flush_model(model)

    async def update_tiles(
        self,
        map_id: uuid.UUID,
        tiles: list[CollisionTileUpdateDTO],
    ) -> None:
        model = await self._map_repo.get_by_id(map_id)
        if model is None:
            msg = "Map not found"
            raise NotFoundError(msg)

        collision = model.collision_data
        if collision is None:
            msg = "Collision data not initialized. Use PUT to set initial data."
            raise ValidationError(msg)

        for tile in tiles:
            if not MapService.validate_position(model.width, model.height, tile.x, tile.y):
                msg = f"Tile position ({tile.x}, {tile.y}) is out of map bounds"
                raise ValidationError(msg)
            collision[tile.y][tile.x] = tile.value

        # Force JSONB update detection
        model.collision_data = [row[:] for row in collision]
        await self._map_repo.flush_model(model)

    async def region_fill(
        self,
        map_id: uuid.UUID,
        region: CollisionRegionFillDTO,
    ) -> None:
        model = await self._map_repo.get_by_id(map_id)
        if model is None:
            msg = "Map not found"
            raise NotFoundError(msg)

        collision = model.collision_data
        if collision is None:
            msg = "Collision data not initialized. Use PUT to set initial data."
            raise ValidationError(msg)

        self._validate_region_in_bounds(model.width, model.height, region)

        for y in range(region.y, region.y + region.height):
            for x in range(region.x, region.x + region.width):
                collision[y][x] = region.value

        model.collision_data = [row[:] for row in collision]
        await self._map_repo.flush_model(model)

    @staticmethod
    def _validate_dimensions(width: int, height: int, data: list[list[int]]) -> None:
        if len(data) != height:
            msg = f"Collision data must have {height} rows, got {len(data)}"
            raise ValidationError(msg)
        for i, row in enumerate(data):
            if len(row) != width:
                msg = f"Row {i} must have {width} columns, got {len(row)}"
                raise ValidationError(msg)

    @staticmethod
    def _validate_region_in_bounds(
        width: int,
        height: int,
        region: CollisionRegionFillDTO,
    ) -> None:
        if region.x + region.width > width or region.y + region.height > height:
            msg = "Fill region extends beyond map bounds"
            raise ValidationError(msg)
