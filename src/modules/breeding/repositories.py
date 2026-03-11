from typing import TYPE_CHECKING

from sqlalchemy import func, select

from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.breeding.dto import BreedingRequestCreateDTO, BreedingRequestReadDTO, EggCreateDTO, EggReadDTO
from src.modules.breeding.models import BreedingRequest, Egg

if TYPE_CHECKING:
    import uuid

    from src.modules.breeding.constants import BreedingRequestStatus


class EggRepository(BaseRepository[Egg, EggCreateDTO, EggReadDTO]):
    _model = Egg
    _create_dto = EggCreateDTO
    _read_dto = EggReadDTO
    _default_order_by = (Egg.created_at,)

    async def save(self, data: Egg | EggCreateDTO) -> EggReadDTO:
        if not isinstance(data, self._model):
            create_dto = self._create_dto.model_validate(data)
            data = self._model(**create_dto.model_dump())

        elif not self.is_modified(data):
            return self.to_read_dto(data)

        self._session.add(data)
        await self._session.flush()
        await self._session.refresh(data)

        return self.to_read_dto(data)

    @staticmethod
    def to_read_dto(egg: Egg) -> EggReadDTO:
        progress = (egg.current_steps / egg.required_steps * 100) if egg.required_steps > 0 else 0.0
        return EggReadDTO(
            id=egg.id,
            owner_character_id=egg.owner_character_id,
            mother_id=egg.mother_id,
            father_id=egg.father_id,
            species_id=egg.species_id,
            current_steps=egg.current_steps,
            required_steps=egg.required_steps,
            inherited_moves=egg.inherited_moves,
            created_at=egg.created_at,
            hatched_at=egg.hatched_at,
            hatched_creature_id=egg.hatched_creature_id,
            progress_percent=round(min(progress, 100.0), 2),
        )

    async def get_unhatched_by_owner(
        self,
        character_id: "uuid.UUID",
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[EggReadDTO]:
        base_filter = (
            Egg.owner_character_id == character_id,
            Egg.hatched_at.is_(None),
        )

        count_query = select(func.count()).select_from(Egg).where(*base_filter)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = select(Egg).where(*base_filter).order_by(Egg.created_at).limit(limit).offset(offset)
        result = await self._session.execute(query)
        items = [self.to_read_dto(e) for e in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def get_by_id_and_owner(
        self,
        egg_id: "uuid.UUID",
        character_id: "uuid.UUID",
    ) -> Egg | None:
        query = select(Egg).where(
            Egg.id == egg_id,
            Egg.owner_character_id == character_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()


class BreedingRequestRepository(
    BaseRepository[BreedingRequest, BreedingRequestCreateDTO, BreedingRequestReadDTO],
):
    _model = BreedingRequest
    _create_dto = BreedingRequestCreateDTO
    _read_dto = BreedingRequestReadDTO
    _default_order_by = (BreedingRequest.created_at,)

    async def get_by_id_and_owner(
        self,
        request_id: "uuid.UUID",
        character_id: "uuid.UUID",
    ) -> BreedingRequest | None:
        query = select(BreedingRequest).where(
            BreedingRequest.id == request_id,
            BreedingRequest.character_id == character_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_character(
        self,
        character_id: "uuid.UUID",
        status_filter: "BreedingRequestStatus | None" = None,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[BreedingRequestReadDTO]:
        filters = [BreedingRequest.character_id == character_id]
        if status_filter is not None:
            filters.append(BreedingRequest.status == status_filter)

        count_query = select(func.count()).select_from(BreedingRequest).where(*filters)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(BreedingRequest)
            .where(*filters)
            .order_by(BreedingRequest.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [BreedingRequestReadDTO.model_validate(r) for r in result.scalars().all()]

        return PaginatedResult(items=items, total=total)
