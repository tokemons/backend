import uuid

from dishka import FromDishka
from fastapi import APIRouter, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.creature_species import services
from src.modules.creature_species.dto import (
    SpeciesLearnsetCreateDTO,
    SpeciesLearnsetDetailedReadDTO,
    SpeciesLearnsetReadDTO,
)

learnset_router = APIRouter(
    prefix="/creatures/species",
    tags=["species-learnset"],
    route_class=AuthAwareDishkaRoute,
)


@learnset_router.get("/{species_id}/learnset")
async def get_species_learnset(
    species_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> list[SpeciesLearnsetDetailedReadDTO]:
    return await services.get_species_learnset(session, species_id)


@learnset_router.post("/{species_id}/learnset", status_code=status.HTTP_201_CREATED)
async def add_learnset_entry(
    species_id: uuid.UUID,
    data: SpeciesLearnsetCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> SpeciesLearnsetReadDTO:
    require_permission(user, "species.update")
    result = await services.add_learnset_entry(session, species_id, data)
    await session.commit()
    return result


@learnset_router.post("/{species_id}/learnset/batch", status_code=status.HTTP_201_CREATED)
async def batch_add_learnset(
    species_id: uuid.UUID,
    data: list[SpeciesLearnsetCreateDTO],
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[SpeciesLearnsetReadDTO]:
    require_permission(user, "species.update")
    result = await services.batch_add_learnset(session, species_id, data)
    await session.commit()
    return result


@learnset_router.delete(
    "/{species_id}/learnset/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_learnset_entry(
    species_id: uuid.UUID,
    entry_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "species.update")
    await services.remove_learnset_entry(session, species_id, entry_id)
    await session.commit()
