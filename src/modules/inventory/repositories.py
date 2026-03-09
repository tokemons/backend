from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.inventory.dto import PlayerInventoryCreateDTO, PlayerInventoryReadDTO
from src.modules.inventory.models import PlayerInventory

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.sql.base import ExecutableOption


class PlayerInventoryRepository(
    BaseRepository[PlayerInventory, PlayerInventoryCreateDTO, PlayerInventoryReadDTO],
):
    _model = PlayerInventory
    _create_dto = PlayerInventoryCreateDTO
    _read_dto = PlayerInventoryReadDTO
    _default_order_by = (PlayerInventory.created_at,)

    @staticmethod
    def _eager_options() -> tuple[ExecutableOption, ...]:
        return (selectinload(PlayerInventory.item_template),)

    async def save(self, data: PlayerInventory | PlayerInventoryCreateDTO) -> PlayerInventoryReadDTO:
        if not isinstance(data, self._model):
            create_dto = self._create_dto.model_validate(data)
            data = self._model(**create_dto.model_dump())

        self._session.add(data)
        await self._session.flush()

        query = select(PlayerInventory).where(PlayerInventory.id == data.id).options(*self._eager_options())
        result = await self._session.execute(query)
        instance = result.scalar_one()
        return self._read_dto.model_validate(instance)

    async def get_by_character_paginated(
        self,
        character_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[PlayerInventoryReadDTO]:
        count_query = (
            select(func.count()).select_from(PlayerInventory).where(PlayerInventory.character_id == character_id)
        )
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(PlayerInventory)
            .where(PlayerInventory.character_id == character_id)
            .options(*self._eager_options())
            .order_by(PlayerInventory.created_at)
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [self._read_dto.model_validate(row) for row in result.scalars().all()]
        return PaginatedResult(items=items, total=total)

    async def get_by_character_and_item(
        self,
        character_id: uuid.UUID,
        item_template_id: uuid.UUID,
    ) -> PlayerInventory | None:
        query = (
            select(PlayerInventory)
            .where(
                PlayerInventory.character_id == character_id,
                PlayerInventory.item_template_id == item_template_id,
            )
            .options(*self._eager_options())
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()
