from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from src.core.types.repositories import BaseRepository
from src.modules.creature_species.constants import LearnMethod
from src.modules.creature_species.dto import (
    AbilityCreateDTO,
    AbilityReadDTO,
    CreatureSpeciesCreateDTO,
    CreatureSpeciesReadDTO,
    MoveCreateDTO,
    MoveReadDTO,
    SpeciesAbilityPoolReadDTO,
    SpeciesAbilityPoolSaveDTO,
    SpeciesLearnsetReadDTO,
    SpeciesLearnsetSaveDTO,
)
from src.modules.creature_species.models import (
    Ability,
    CreatureSpecies,
    Move,
    SpeciesAbilityPool,
    SpeciesLearnset,
)

if TYPE_CHECKING:
    import uuid


class CreatureSpeciesRepository(
    BaseRepository[CreatureSpecies, CreatureSpeciesCreateDTO, CreatureSpeciesReadDTO],
):
    _model = CreatureSpecies
    _create_dto = CreatureSpeciesCreateDTO
    _read_dto = CreatureSpeciesReadDTO
    _default_order_by: tuple[Any, ...] = (CreatureSpecies.pokedex_number.asc(),)

    async def get_by_slug(self, slug: str) -> CreatureSpecies | None:
        query = select(CreatureSpecies).where(CreatureSpecies.slug == slug)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_pokedex_number(self, number: int) -> CreatureSpecies | None:
        query = select(CreatureSpecies).where(CreatureSpecies.pokedex_number == number)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_ids(self, ids: "set[uuid.UUID]") -> list[CreatureSpecies]:
        if not ids:
            return []
        query = select(CreatureSpecies).where(CreatureSpecies.id.in_(ids))
        result = await self._session.execute(query)
        return list(result.scalars().all())


class AbilityRepository(
    BaseRepository[Ability, AbilityCreateDTO, AbilityReadDTO],
):
    _model = Ability
    _create_dto = AbilityCreateDTO
    _read_dto = AbilityReadDTO
    _default_order_by: tuple[Any, ...] = (Ability.name.asc(),)

    async def get_by_slug(self, slug: str) -> Ability | None:
        query = select(Ability).where(Ability.slug == slug)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()


class MoveRepository(
    BaseRepository[Move, MoveCreateDTO, MoveReadDTO],
):
    _model = Move
    _create_dto = MoveCreateDTO
    _read_dto = MoveReadDTO
    _default_order_by: tuple[Any, ...] = (Move.name.asc(),)

    async def get_by_slug(self, slug: str) -> Move | None:
        query = select(Move).where(Move.slug == slug)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_ids(self, ids: "set[uuid.UUID]") -> list[Move]:
        if not ids:
            return []
        query = select(Move).where(Move.id.in_(ids))
        result = await self._session.execute(query)
        return list(result.scalars().all())


class SpeciesAbilityPoolRepository(
    BaseRepository[SpeciesAbilityPool, SpeciesAbilityPoolSaveDTO, SpeciesAbilityPoolReadDTO],
):
    _model = SpeciesAbilityPool
    _create_dto = SpeciesAbilityPoolSaveDTO
    _read_dto = SpeciesAbilityPoolReadDTO

    async def get_by_species(self, species_id: uuid.UUID) -> list[SpeciesAbilityPoolReadDTO]:
        query = (
            select(SpeciesAbilityPool)
            .where(SpeciesAbilityPool.species_id == species_id)
            .order_by(SpeciesAbilityPool.slot)
        )
        result = await self._session.execute(query)
        return [SpeciesAbilityPoolReadDTO.model_validate(r) for r in result.scalars().all()]

    async def get_by_species_and_slot(
        self,
        species_id: uuid.UUID,
        slot: int,
    ) -> SpeciesAbilityPool | None:
        query = select(SpeciesAbilityPool).where(
            SpeciesAbilityPool.species_id == species_id,
            SpeciesAbilityPool.slot == slot,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_species_and_ability(
        self,
        species_id: uuid.UUID,
        ability_id: uuid.UUID,
    ) -> SpeciesAbilityPool | None:
        query = select(SpeciesAbilityPool).where(
            SpeciesAbilityPool.species_id == species_id,
            SpeciesAbilityPool.ability_id == ability_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()


class SpeciesLearnsetRepository(
    BaseRepository[SpeciesLearnset, SpeciesLearnsetSaveDTO, SpeciesLearnsetReadDTO],
):
    _model = SpeciesLearnset
    _create_dto = SpeciesLearnsetSaveDTO
    _read_dto = SpeciesLearnsetReadDTO

    async def get_by_species(self, species_id: uuid.UUID) -> list[SpeciesLearnsetReadDTO]:
        query = select(SpeciesLearnset).where(SpeciesLearnset.species_id == species_id)
        result = await self._session.execute(query)
        return [SpeciesLearnsetReadDTO.model_validate(r) for r in result.scalars().all()]

    async def get_by_species_and_move_and_method(
        self,
        species_id: uuid.UUID,
        move_id: uuid.UUID,
        learn_method: str,
    ) -> SpeciesLearnset | None:
        query = select(SpeciesLearnset).where(
            SpeciesLearnset.species_id == species_id,
            SpeciesLearnset.move_id == move_id,
            SpeciesLearnset.learn_method == learn_method,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_species_for_level(
        self,
        species_id: uuid.UUID,
        level: int,
    ) -> list[SpeciesLearnsetReadDTO]:
        query = select(SpeciesLearnset).where(
            SpeciesLearnset.species_id == species_id,
            SpeciesLearnset.learn_method == LearnMethod.LEVEL_UP,
            SpeciesLearnset.level_required <= level,
        )
        result = await self._session.execute(query)
        return [SpeciesLearnsetReadDTO.model_validate(r) for r in result.scalars().all()]
