from typing import TYPE_CHECKING

from sqlalchemy import select

from src.core.types.repositories import BaseRepository
from src.modules.evolution.dto import EvolutionTriggerCreateDTO, EvolutionTriggerReadDTO
from src.modules.evolution.models import EvolutionTrigger

if TYPE_CHECKING:
    import uuid


class EvolutionTriggerRepository(
    BaseRepository[EvolutionTrigger, EvolutionTriggerCreateDTO, EvolutionTriggerReadDTO],
):
    _model = EvolutionTrigger
    _create_dto = EvolutionTriggerCreateDTO
    _read_dto = EvolutionTriggerReadDTO
    _default_order_by = (EvolutionTrigger.created_at,)

    async def get_triggers_for_species(self, species_id: "uuid.UUID") -> list[EvolutionTrigger]:
        query = select(EvolutionTrigger).where(EvolutionTrigger.from_species_id == species_id)
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_trigger(
        self,
        from_id: "uuid.UUID",
        to_id: "uuid.UUID",
    ) -> EvolutionTrigger | None:
        query = select(EvolutionTrigger).where(
            EvolutionTrigger.from_species_id == from_id,
            EvolutionTrigger.to_species_id == to_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_triggers_to_species(self, species_id: "uuid.UUID") -> list[EvolutionTrigger]:
        query = select(EvolutionTrigger).where(EvolutionTrigger.to_species_id == species_id)
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_triggers_by_species_ids(self, species_ids: "set[uuid.UUID]") -> list[EvolutionTrigger]:
        query = select(EvolutionTrigger).where(EvolutionTrigger.from_species_id.in_(species_ids))
        result = await self._session.execute(query)
        return list(result.scalars().all())
