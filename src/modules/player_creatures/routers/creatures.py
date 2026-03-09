import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.player_creatures import services
from src.modules.player_creatures.dto import (
    PlayerCreatureGrantDTO,
    PlayerCreatureReadDTO,
    PlayerCreatureUpdateDTO,
)

creatures_router = APIRouter(prefix="/player-creatures", tags=["player-creatures"], route_class=AuthAwareDishkaRoute)


@creatures_router.get("/mine")
async def get_my_creatures(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[PlayerCreatureReadDTO]:
    character = await get_character_for_user(session, user)
    result = await services.get_my_creatures(session, character.id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@creatures_router.get("/{creature_id}")
async def get_creature(
    creature_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCreatureReadDTO:
    character = await get_character_for_user(session, user)
    return await services.get_creature_by_id(session, creature_id, character.id)


@creatures_router.patch("/{creature_id}")
async def update_creature(
    creature_id: uuid.UUID,
    data: PlayerCreatureUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCreatureReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.update_creature(session, creature_id, character.id, data)
    await session.commit()
    return result


@creatures_router.post("/grant", status_code=status.HTTP_201_CREATED)
async def grant_creature(
    data: PlayerCreatureGrantDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCreatureReadDTO:
    require_permission(user, "player_creatures.grant")
    result = await services.grant_creature(session, data)
    await session.commit()
    return result
