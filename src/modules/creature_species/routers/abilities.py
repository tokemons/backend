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
from src.modules.creature_species.dto import AbilityCreateDTO, AbilityReadDTO, AbilityUpdateDTO

abilities_router = APIRouter(prefix="/abilities", tags=["abilities"], route_class=AuthAwareDishkaRoute)


@abilities_router.get("")
async def list_abilities(
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[AbilityReadDTO]:
    result = await services.get_abilities_paginated(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@abilities_router.get("/{ability_id}")
async def get_ability_by_id(
    ability_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> AbilityReadDTO:
    return await services.get_ability_by_id(session, ability_id)


@abilities_router.get("/slug/{slug}")
async def get_ability_by_slug(
    slug: str,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> AbilityReadDTO:
    return await services.get_ability_by_slug(session, slug)


@abilities_router.post("", status_code=status.HTTP_201_CREATED)
async def create_ability(
    data: AbilityCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> AbilityReadDTO:
    require_permission(user, "abilities.create")
    result = await services.create_ability(session, data)
    await session.commit()
    return result


@abilities_router.patch("/{ability_id}")
async def update_ability(
    ability_id: uuid.UUID,
    data: AbilityUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> AbilityReadDTO:
    require_permission(user, "abilities.update")
    result = await services.update_ability(session, ability_id, data)
    await session.commit()
    return result


@abilities_router.delete("/{ability_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ability(
    ability_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "abilities.delete")
    await services.delete_ability(session, ability_id)
    await session.commit()
