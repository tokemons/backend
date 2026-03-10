from typing import TYPE_CHECKING

from sqlalchemy import func, or_, select

from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.battles.constants import BattleStatus
from src.modules.battles.dto import (
    BattleCreateDTO,
    BattleListDTO,
    BattleReadDTO,
    BattleTurnCreateDTO,
    BattleTurnReadDTO,
)
from src.modules.battles.models import Battle, BattleTurn

if TYPE_CHECKING:
    import uuid
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncSession


class BattleRepository(BaseRepository[Battle, BattleCreateDTO, BattleReadDTO]):
    _model = Battle
    _create_dto = BattleCreateDTO
    _read_dto = BattleReadDTO
    _default_order_by = (Battle.started_at.desc(),)

    async def get_active_battle(self, character_id: "uuid.UUID") -> Battle | None:
        query = select(Battle).where(
            or_(
                Battle.initiator_character_id == character_id,
                Battle.opponent_character_id == character_id,
            ),
            Battle.status == BattleStatus.ACTIVE,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_history_paginated(
        self,
        character_id: "uuid.UUID",
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[BattleListDTO]:

        base_filter = or_(
            Battle.initiator_character_id == character_id,
            Battle.opponent_character_id == character_id,
        )

        count_query = select(func.count()).select_from(Battle).where(base_filter)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = select(Battle).where(base_filter).order_by(Battle.started_at.desc()).limit(limit).offset(offset)
        result = await self._session.execute(query)
        items = [BattleListDTO.model_validate(b) for b in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def get_by_id_for_character(
        self,
        battle_id: "uuid.UUID",
        character_id: "uuid.UUID",
    ) -> Battle | None:
        query = select(Battle).where(
            Battle.id == battle_id,
            or_(
                Battle.initiator_character_id == character_id,
                Battle.opponent_character_id == character_id,
            ),
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()


class BattleTurnRepository:
    def __init__(self, session: "AsyncSession") -> None:
        self._session = session

    async def save(self, data: BattleTurnCreateDTO) -> BattleTurnReadDTO:
        turn = BattleTurn(**data.model_dump())
        self._session.add(turn)
        await self._session.flush()
        await self._session.refresh(turn)
        return BattleTurnReadDTO.model_validate(turn)

    async def get_turns_for_battle(self, battle_id: "uuid.UUID") -> "Sequence[BattleTurnReadDTO]":
        query = select(BattleTurn).where(BattleTurn.battle_id == battle_id).order_by(BattleTurn.turn_number)
        result = await self._session.execute(query)
        return [BattleTurnReadDTO.model_validate(t) for t in result.scalars().all()]
