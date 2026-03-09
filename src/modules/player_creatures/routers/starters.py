from dishka import FromDishka
from fastapi import APIRouter, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.player_creatures import services
from src.modules.player_creatures.dto import (
    PlayerCreatureReadDTO,
    StarterChoiceDTO,
    StarterInfoDTO,
)

starters_router = APIRouter(prefix="/player-creatures", tags=["player-creatures"], route_class=AuthAwareDishkaRoute)


@starters_router.get("/starters")
async def get_starters(
    _user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[StarterInfoDTO]:
    return await services.get_starters(session)


@starters_router.post("/choose-starter", status_code=status.HTTP_201_CREATED)
async def choose_starter(
    data: StarterChoiceDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCreatureReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.choose_starter(session, character.id, data)
    await session.commit()
    return result
