import uuid

from sqlalchemy import func, select

from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.maps.dto import MapCreateDTO, MapPortalCreateDTO, MapPortalReadDTO, MapReadDTO
from src.modules.maps.models import Map, MapPortal


class MapRepository(
    BaseRepository[Map, MapCreateDTO, MapReadDTO],
):
    _model = Map
    _create_dto = MapCreateDTO
    _read_dto = MapReadDTO

    async def get_by_id(self, map_id: uuid.UUID) -> Map | None:
        query = select(Map).where(Map.id == map_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> Map | None:
        query = select(Map).where(Map.slug == slug)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_paginated(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[MapReadDTO]:
        count_query = select(func.count()).select_from(Map)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = select(Map).order_by(Map.created_at).limit(limit).offset(offset)
        result = await self._session.execute(query)
        items = [MapReadDTO.model_validate(m) for m in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def save_model(self, model: Map) -> MapReadDTO:
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return MapReadDTO.model_validate(model)

    async def flush_model(self, model: Map) -> None:
        from sqlalchemy.orm.attributes import flag_modified

        flag_modified(model, "collision_data")
        self._session.add(model)
        await self._session.flush()

    async def delete(self, model: Map) -> None:
        await self._session.delete(model)
        await self._session.flush()


class MapPortalRepository(
    BaseRepository[MapPortal, MapPortalCreateDTO, MapPortalReadDTO],
):
    _model = MapPortal
    _create_dto = MapPortalCreateDTO
    _read_dto = MapPortalReadDTO

    async def get_by_id(self, portal_id: uuid.UUID) -> MapPortal | None:
        query = select(MapPortal).where(MapPortal.id == portal_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_portals_for_map(
        self,
        map_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[MapPortalReadDTO]:
        count_query = select(func.count()).select_from(MapPortal).where(MapPortal.from_map_id == map_id)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(MapPortal)
            .where(MapPortal.from_map_id == map_id)
            .order_by(MapPortal.from_x, MapPortal.from_y)
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [MapPortalReadDTO.model_validate(p) for p in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def save_model(self, model: MapPortal) -> MapPortalReadDTO:
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return MapPortalReadDTO.model_validate(model)

    async def delete(self, model: MapPortal) -> None:
        await self._session.delete(model)
        await self._session.flush()
