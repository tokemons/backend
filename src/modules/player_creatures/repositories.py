from typing import TYPE_CHECKING

from sqlalchemy import delete, func, select, update

from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.player_creatures.constants import UnlockedMoveStatus
from src.modules.player_creatures.dto import (
    CreatureMoveReadDTO,
    CreatureUnlockedMoveReadDTO,
    PartySlotCreateDTO,
    PartySlotReadDTO,
    PlayerCreatureCreateDTO,
    PlayerCreatureReadDTO,
    StarterInfoDTO,
)
from src.modules.player_creatures.models import (
    CreatureMove,
    CreatureUnlockedMove,
    PartySlot,
    PlayerCreature,
    StarterSpecies,
)

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession


class PlayerCreatureRepository(
    BaseRepository[PlayerCreature, PlayerCreatureCreateDTO, PlayerCreatureReadDTO],
):
    _model = PlayerCreature
    _create_dto = PlayerCreatureCreateDTO
    _read_dto = PlayerCreatureReadDTO
    _default_order_by = (PlayerCreature.created_at,)

    async def get_by_owner(
        self,
        character_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[PlayerCreatureReadDTO]:
        count_query = (
            select(func.count()).select_from(PlayerCreature).where(PlayerCreature.owner_character_id == character_id)
        )
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(PlayerCreature)
            .where(PlayerCreature.owner_character_id == character_id)
            .order_by(PlayerCreature.created_at)
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [PlayerCreatureReadDTO.model_validate(c) for c in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def get_by_id_and_owner(
        self,
        creature_id: uuid.UUID,
        character_id: uuid.UUID,
    ) -> PlayerCreature | None:
        query = select(PlayerCreature).where(
            PlayerCreature.id == creature_id,
            PlayerCreature.owner_character_id == character_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()


class PartySlotRepository(
    BaseRepository[PartySlot, PartySlotCreateDTO, PartySlotReadDTO],
):
    _model = PartySlot
    _create_dto = PartySlotCreateDTO
    _read_dto = PartySlotReadDTO

    async def get_party(self, character_id: uuid.UUID) -> list[PartySlotReadDTO]:
        query = select(PartySlot).where(PartySlot.character_id == character_id).order_by(PartySlot.slot)
        result = await self._session.execute(query)
        return [PartySlotReadDTO.model_validate(s) for s in result.scalars().all()]

    async def get_by_slot(self, character_id: uuid.UUID, slot: int) -> PartySlot | None:
        query = select(PartySlot).where(
            PartySlot.character_id == character_id,
            PartySlot.slot == slot,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_creature(
        self,
        character_id: uuid.UUID,
        creature_id: uuid.UUID,
    ) -> PartySlot | None:
        query = select(PartySlot).where(
            PartySlot.character_id == character_id,
            PartySlot.creature_id == creature_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def count_party(self, character_id: uuid.UUID) -> int:
        query = select(func.count()).select_from(PartySlot).where(PartySlot.character_id == character_id)
        result = await self._session.execute(query)
        return result.scalar_one()

    async def delete_all_for_character(self, character_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(PartySlot).where(PartySlot.character_id == character_id),
        )
        await self._session.flush()


class StarterSpeciesRepository(
    BaseRepository[StarterSpecies, StarterInfoDTO, StarterInfoDTO],
):
    _model = StarterSpecies
    _create_dto = StarterInfoDTO
    _read_dto = StarterInfoDTO

    async def get_active_starters(self) -> list[StarterInfoDTO]:
        query = select(StarterSpecies).where(StarterSpecies.is_active.is_(True)).order_by(StarterSpecies.display_order)
        result = await self._session.execute(query)
        return [StarterInfoDTO.model_validate(s) for s in result.scalars().all()]

    async def get_by_species_id(self, species_id: uuid.UUID) -> StarterSpecies | None:
        query = select(StarterSpecies).where(StarterSpecies.species_id == species_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()


class CreatureMoveRepository:
    def __init__(self, session: "AsyncSession") -> None:
        self._session = session

    async def get_by_creature(self, creature_id: uuid.UUID) -> list[CreatureMoveReadDTO]:
        query = select(CreatureMove).where(CreatureMove.creature_id == creature_id).order_by(CreatureMove.slot)
        result = await self._session.execute(query)
        return [CreatureMoveReadDTO.model_validate(r) for r in result.scalars().all()]

    async def get_by_creature_and_slot(
        self,
        creature_id: uuid.UUID,
        slot: int,
    ) -> CreatureMove | None:
        query = select(CreatureMove).where(
            CreatureMove.creature_id == creature_id,
            CreatureMove.slot == slot,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_creature_and_move(
        self,
        creature_id: uuid.UUID,
        move_id: uuid.UUID,
    ) -> CreatureMove | None:
        query = select(CreatureMove).where(
            CreatureMove.creature_id == creature_id,
            CreatureMove.move_id == move_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def count_by_creature(self, creature_id: uuid.UUID) -> int:
        query = select(func.count()).select_from(CreatureMove).where(CreatureMove.creature_id == creature_id)
        result = await self._session.execute(query)
        return result.scalar_one()

    async def save(self, move: CreatureMove) -> CreatureMoveReadDTO:
        self._session.add(move)
        await self._session.flush()
        await self._session.refresh(move)
        return CreatureMoveReadDTO.model_validate(move)

    async def delete(self, move: CreatureMove) -> None:
        await self._session.delete(move)
        await self._session.flush()

    async def restore_all_pp(self, creature_id: uuid.UUID) -> None:
        await self._session.execute(
            update(CreatureMove).where(CreatureMove.creature_id == creature_id).values(current_pp=CreatureMove.max_pp),
        )
        await self._session.flush()


class CreatureUnlockedMoveRepository:
    def __init__(self, session: "AsyncSession") -> None:
        self._session = session

    async def get_available(self, creature_id: uuid.UUID) -> list[CreatureUnlockedMoveReadDTO]:
        query = select(CreatureUnlockedMove).where(
            CreatureUnlockedMove.creature_id == creature_id,
            CreatureUnlockedMove.status == UnlockedMoveStatus.UNLOCKED,
        )
        result = await self._session.execute(query)
        return [CreatureUnlockedMoveReadDTO.model_validate(r) for r in result.scalars().all()]

    async def get_unlocked_by_move(
        self,
        creature_id: uuid.UUID,
        move_id: uuid.UUID,
    ) -> CreatureUnlockedMove | None:
        query = select(CreatureUnlockedMove).where(
            CreatureUnlockedMove.creature_id == creature_id,
            CreatureUnlockedMove.move_id == move_id,
            CreatureUnlockedMove.status == UnlockedMoveStatus.UNLOCKED,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_unlocked_move_ids(self, creature_id: uuid.UUID) -> list[uuid.UUID]:
        query = select(CreatureUnlockedMove.move_id).where(
            CreatureUnlockedMove.creature_id == creature_id,
            CreatureUnlockedMove.status == UnlockedMoveStatus.UNLOCKED,
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def save(self, record: CreatureUnlockedMove) -> CreatureUnlockedMoveReadDTO:
        self._session.add(record)
        await self._session.flush()
        await self._session.refresh(record)
        return CreatureUnlockedMoveReadDTO.model_validate(record)

    async def bulk_save(self, records: list[CreatureUnlockedMove]) -> None:
        self._session.add_all(records)
        await self._session.flush()
