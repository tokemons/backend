import uuid

from sqlalchemy import select

from src.core.types.repositories import BaseRepository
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

    async def get_portals_for_map(self, map_id: uuid.UUID) -> list[MapPortalReadDTO]:
        query = select(MapPortal).where(MapPortal.from_map_id == map_id)
        result = await self._session.execute(query)
        return [MapPortalReadDTO.model_validate(p) for p in result.scalars().all()]

    async def save_model(self, model: MapPortal) -> MapPortalReadDTO:
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return MapPortalReadDTO.model_validate(model)

    async def delete(self, model: MapPortal) -> None:
        await self._session.delete(model)
        await self._session.flush()
