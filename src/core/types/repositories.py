from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, inspect, select

from src.core.types.dto import BaseDTO
from src.db.base import SAModel

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncSession


def apply_update(instance: SAModel, data: BaseDTO) -> None:
    """Apply partial update from DTO to model instance."""
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(instance, field, value)


@dataclass
class PaginatedResult[RDT: BaseDTO]:
    """Result from paginated query."""

    items: Sequence[RDT]
    total: int


class BaseRepository[MT: SAModel, CDT: BaseDTO, RDT: BaseDTO]:
    _model: type[MT]
    _create_dto: type[CDT]
    _read_dto: type[RDT]
    _session: AsyncSession
    _default_order_by: tuple[Any, ...] = ()

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def is_modified(data: MT) -> bool:
        inspr = inspect(data)
        return inspr.modified or not inspr.has_identity

    async def get_all(self) -> Sequence[RDT]:
        query = select(self._model)
        result = await self._session.execute(query)
        return [self._read_dto.model_validate(instance) for instance in result.scalars().all()]

    async def get_paginated(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[RDT]:
        """Get paginated records with total count."""
        # Get total count
        count_query = select(func.count()).select_from(self._model)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        # Get paginated items
        query = select(self._model).limit(limit).offset(offset)
        if self._default_order_by:
            query = query.order_by(*self._default_order_by)
        result = await self._session.execute(query)
        items = [self._read_dto.model_validate(instance) for instance in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def save(self, data: MT | CDT) -> RDT:
        if not isinstance(data, self._model):
            create_dto = self._create_dto.model_validate(data)
            data = self._model(**create_dto.model_dump())

        elif not self.is_modified(data):
            return self._read_dto.model_validate(data)

        self._session.add(data)
        await self._session.flush()
        await self._session.refresh(data)

        return self._read_dto.model_validate(data)

    async def get_by_id(self, entity_id: object) -> MT | None:
        """Get entity by primary key. Override for custom eager loading."""

        query = select(self._model).where(self._model.id == entity_id)  # type: ignore[attr-defined]
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_id_or_raise(self, entity_id: object, msg: str = "Resource not found") -> MT:
        from src.core.exceptions import NotFoundError

        instance = await self.get_by_id(entity_id)
        if instance is None:
            raise NotFoundError(msg)
        return instance

    async def delete(self, instance: MT) -> None:
        await self._session.delete(instance)
        await self._session.flush()
