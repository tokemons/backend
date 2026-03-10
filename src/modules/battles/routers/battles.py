import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.battles.dto import BattleListDTO, BattleReadDTO, BattleTurnReadDTO
from src.modules.battles.services import battle_service
from src.modules.characters.services import get_character_for_user

router = APIRouter(prefix="/battles", tags=["battles"], route_class=AuthAwareDishkaRoute)


@router.get("/history")
async def get_battle_history(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[BattleListDTO]:
    character = await get_character_for_user(session, user)
    result = await battle_service.get_battle_history(session, character.id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{battle_id}")
async def get_battle_details(
    battle_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> BattleReadDTO:
    character = await get_character_for_user(session, user)
    return await battle_service.get_battle_details(session, battle_id, character.id)


@router.get("/{battle_id}/turns")
async def get_battle_turns(
    battle_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[BattleTurnReadDTO]:
    character = await get_character_for_user(session, user)
    turns = await battle_service.get_battle_turns(session, battle_id, character.id)
    return list(turns)
