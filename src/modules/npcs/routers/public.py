import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.npcs import services
from src.modules.npcs.dto import NPCReadDTO

public_router = APIRouter(prefix="/npcs", tags=["npcs"], route_class=AuthAwareDishkaRoute)


@public_router.get("/map/{map_id}")
async def list_map_npcs(
    map_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[NPCReadDTO]:
    result = await services.get_active_npcs_for_map(session, map_id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@public_router.get("/{npc_id}")
async def get_npc_by_id(
    npc_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> NPCReadDTO:
    return await services.get_npc_by_id(session, npc_id)


@public_router.get("/slug/{slug}")
async def get_npc_by_slug(
    slug: str,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> NPCReadDTO:
    return await services.get_npc_by_slug(session, slug)
