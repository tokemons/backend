import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.creature_species import services
from src.modules.creature_species.dto import (
    CreatureSpeciesCreateDTO,
    CreatureSpeciesReadDTO,
    CreatureSpeciesUpdateDTO,
)

species_router = APIRouter(prefix="/creatures/species", tags=["creature-species"], route_class=AuthAwareDishkaRoute)


@species_router.get("")
async def list_species(
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[CreatureSpeciesReadDTO]:
    result = await services.get_species_paginated(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@species_router.get("/{species_id}")
async def get_species_by_id(
    species_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> CreatureSpeciesReadDTO:
    return await services.get_species_by_id(session, species_id)


@species_router.get("/slug/{slug}")
async def get_species_by_slug(
    slug: str,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> CreatureSpeciesReadDTO:
    return await services.get_species_by_slug(session, slug)


@species_router.post("", status_code=status.HTTP_201_CREATED)
async def create_species(
    data: CreatureSpeciesCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> CreatureSpeciesReadDTO:
    require_permission(user, "species.create")
    result = await services.create_species(session, data)
    await session.commit()
    return result


@species_router.patch("/{species_id}")
async def update_species(
    species_id: uuid.UUID,
    data: CreatureSpeciesUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> CreatureSpeciesReadDTO:
    require_permission(user, "species.update")
    result = await services.update_species(session, species_id, data)
    await session.commit()
    return result


@species_router.delete("/{species_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_species(
    species_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "species.delete")
    await services.delete_species(session, species_id)
    await session.commit()
