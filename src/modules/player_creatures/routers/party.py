from dishka import FromDishka
from fastapi import APIRouter, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.player_creatures import services
from src.modules.player_creatures.dto import (
    PartyAddDTO,
    PartySlotReadDTO,
    PartySlotUpdateDTO,
)

party_router = APIRouter(prefix="/player-creatures/party", tags=["player-creatures"], route_class=AuthAwareDishkaRoute)


@party_router.get("")
async def get_party(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[PartySlotReadDTO]:
    character = await get_character_for_user(session, user)
    return await services.get_party(session, character.id)


@party_router.put("")
async def reorder_party(
    slots: list[PartySlotUpdateDTO],
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[PartySlotReadDTO]:
    character = await get_character_for_user(session, user)
    result = await services.reorder_party(session, character.id, slots)
    await session.commit()
    return result


@party_router.post("/add", status_code=status.HTTP_201_CREATED)
async def add_to_party(
    data: PartyAddDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PartySlotReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.add_to_party(session, character.id, data)
    await session.commit()
    return result


@party_router.delete("/{slot}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_from_party(
    slot: int,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    character = await get_character_for_user(session, user)
    await services.remove_from_party(session, character.id, slot)
    await session.commit()
