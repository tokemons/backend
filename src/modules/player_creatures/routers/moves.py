import uuid

from dishka import FromDishka
from fastapi import APIRouter, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.player_creatures import services
from src.modules.player_creatures.dto import CreatureMoveReadDTO, CreatureUnlockedMoveReadDTO, LearnMoveDTO

moves_router = APIRouter(prefix="/player-creatures", tags=["creature-moves"], route_class=AuthAwareDishkaRoute)


@moves_router.get("/{creature_id}/moves")
async def get_creature_moves(
    creature_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[CreatureMoveReadDTO]:
    character = await get_character_for_user(session, user)
    return await services.get_creature_moves(session, creature_id, character.id)


@moves_router.get("/{creature_id}/moves/available")
async def get_available_moves(
    creature_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[CreatureUnlockedMoveReadDTO]:
    character = await get_character_for_user(session, user)
    return await services.get_available_moves(session, creature_id, character.id)


@moves_router.post("/{creature_id}/moves/learn", status_code=status.HTTP_201_CREATED)
async def learn_move(
    creature_id: uuid.UUID,
    data: LearnMoveDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> CreatureMoveReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.learn_move(session, creature_id, character.id, data)
    await session.commit()
    return result


@moves_router.delete("/{creature_id}/moves/{slot}", status_code=status.HTTP_204_NO_CONTENT)
async def forget_move(
    creature_id: uuid.UUID,
    slot: int,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    character = await get_character_for_user(session, user)
    await services.forget_move(session, creature_id, character.id, slot)
    await session.commit()


@moves_router.post("/{creature_id}/moves/restore-pp")
async def restore_pp(
    creature_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[CreatureMoveReadDTO]:
    character = await get_character_for_user(session, user)
    result = await services.restore_pp(session, creature_id, character.id)
    await session.commit()
    return result
