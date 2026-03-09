from typing import TYPE_CHECKING

from sqlalchemy import and_, func, select
from sqlalchemy.orm import selectinload

from src.core.exceptions import NotFoundError
from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.wild_encounters.dto import (
    WildCreatureInstanceCreateDTO,
    WildCreatureInstanceReadDTO,
    WildSpawnSpeciesReadDTO,
    WildSpawnZoneCreateDTO,
    WildSpawnZoneListDTO,
    WildSpawnZoneReadDTO,
)
from src.modules.wild_encounters.models import WildCreatureInstance, WildSpawnSpecies, WildSpawnZone

if TYPE_CHECKING:
    import uuid
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.modules.wild_encounters.dto import AddSpeciesToZoneDTO


class WildSpawnZoneRepository(
    BaseRepository[WildSpawnZone, WildSpawnZoneCreateDTO, WildSpawnZoneReadDTO],
):
    _model = WildSpawnZone
    _create_dto = WildSpawnZoneCreateDTO
    _read_dto = WildSpawnZoneReadDTO
    _default_order_by = (WildSpawnZone.created_at,)

    async def get_by_id_with_species(self, zone_id: "uuid.UUID") -> WildSpawnZone | None:
        query = select(WildSpawnZone).where(WildSpawnZone.id == zone_id).options(selectinload(WildSpawnZone.species))
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_zones_for_map_paginated(
        self,
        map_id: "uuid.UUID",
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[WildSpawnZoneListDTO]:
        count_query = select(func.count()).select_from(WildSpawnZone).where(WildSpawnZone.map_id == map_id)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(WildSpawnZone)
            .where(WildSpawnZone.map_id == map_id)
            .order_by(WildSpawnZone.created_at)
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [WildSpawnZoneListDTO.model_validate(row) for row in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def get_active_zones_at_position(
        self,
        map_id: "uuid.UUID",
        x: int,
        y: int,
    ) -> "Sequence[WildSpawnZone]":
        query = (
            select(WildSpawnZone)
            .where(
                and_(
                    WildSpawnZone.map_id == map_id,
                    WildSpawnZone.is_active.is_(True),
                    WildSpawnZone.x <= x,
                    x < WildSpawnZone.x + WildSpawnZone.width,
                    WildSpawnZone.y <= y,
                    y < WildSpawnZone.y + WildSpawnZone.height,
                ),
            )
            .options(selectinload(WildSpawnZone.species))
        )
        result = await self._session.execute(query)
        return result.scalars().all()


class WildSpawnSpeciesRepository:
    def __init__(self, session: "AsyncSession") -> None:
        self._session = session

    async def get_by_id(self, entry_id: "uuid.UUID") -> WildSpawnSpecies | None:
        query = select(WildSpawnSpecies).where(WildSpawnSpecies.id == entry_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_id_or_raise(self, entry_id: "uuid.UUID", msg: str = "Species entry not found") -> WildSpawnSpecies:

        instance = await self.get_by_id(entry_id)
        if instance is None:
            raise NotFoundError(msg)
        return instance

    async def get_by_zone_and_species(
        self,
        zone_id: "uuid.UUID",
        species_id: "uuid.UUID",
    ) -> WildSpawnSpecies | None:
        query = select(WildSpawnSpecies).where(
            WildSpawnSpecies.spawn_zone_id == zone_id,
            WildSpawnSpecies.species_id == species_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def save(self, data: "WildSpawnSpecies | AddSpeciesToZoneDTO") -> WildSpawnSpeciesReadDTO:
        if not isinstance(data, WildSpawnSpecies):
            data = WildSpawnSpecies(**data.model_dump())
        self._session.add(data)
        await self._session.flush()
        await self._session.refresh(data)
        return WildSpawnSpeciesReadDTO.model_validate(data)

    async def delete(self, instance: WildSpawnSpecies) -> None:
        await self._session.delete(instance)
        await self._session.flush()


class WildCreatureInstanceRepository(
    BaseRepository[WildCreatureInstance, WildCreatureInstanceCreateDTO, WildCreatureInstanceReadDTO],
):
    _model = WildCreatureInstance
    _create_dto = WildCreatureInstanceCreateDTO
    _read_dto = WildCreatureInstanceReadDTO
    _default_order_by = (WildCreatureInstance.created_at,)
