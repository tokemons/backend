import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.models import User
from src.modules.npcs import services
from src.modules.npcs.constants import TimePeriod
from src.modules.npcs.dto import DialogueNodeResponseDTO

dialogue_router = APIRouter(prefix="/npcs", tags=["npcs / dialogue"], route_class=AuthAwareDishkaRoute)


@dialogue_router.get("/{npc_id}/dialogue")
async def get_dialogue_root(
    npc_id: uuid.UUID,
    _user: FromDishka[User],
    session: FromDishka[AsyncSession],
    time_period: Annotated[TimePeriod | None, Query()] = None,
    player_level: Annotated[int | None, Query(ge=1)] = None,
) -> DialogueNodeResponseDTO:
    return await services.get_dialogue_root(
        session,
        npc_id,
        time_period=time_period,
        player_level=player_level,
    )


@dialogue_router.post("/{npc_id}/dialogue/{node_key}/choose", status_code=status.HTTP_200_OK)
async def choose_dialogue(
    npc_id: uuid.UUID,
    node_key: str,
    _user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> DialogueNodeResponseDTO:
    return await services.choose_dialogue(session, npc_id, node_key)
