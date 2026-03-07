import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.npcs import services
from src.modules.npcs.dto import (
    DialogueTreeCreateDTO,
    DialogueTreeReadDTO,
    NPCCreateDTO,
    NPCReadDTO,
    NPCUpdateDTO,
)

admin_router = APIRouter(prefix="/npcs/admin", tags=["npcs / admin"], route_class=AuthAwareDishkaRoute)


@admin_router.get("/map/{map_id}")
async def admin_list_map_npcs(
    map_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[NPCReadDTO]:
    require_permission(user, "npcs.create")
    result = await services.get_all_npcs_for_map(session, map_id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@admin_router.post("", status_code=status.HTTP_201_CREATED)
async def create_npc(
    data: NPCCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> NPCReadDTO:
    require_permission(user, "npcs.create")
    result = await services.create_npc(session, data)
    await session.commit()
    return result


@admin_router.put("/{npc_id}")
async def update_npc(
    npc_id: uuid.UUID,
    data: NPCUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> NPCReadDTO:
    require_permission(user, "npcs.update")
    result = await services.update_npc(session, npc_id, data)
    await session.commit()
    return result


@admin_router.delete("/{npc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_npc(
    npc_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "npcs.delete")
    await services.delete_npc(session, npc_id)
    await session.commit()


@admin_router.get("/{npc_id}/dialogue")
async def admin_get_dialogue_tree(
    npc_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> DialogueTreeReadDTO:
    require_permission(user, "npcs.dialogue.manage")
    return await services.get_dialogue_tree(session, npc_id)


@admin_router.post("/{npc_id}/dialogue", status_code=status.HTTP_201_CREATED)
async def upsert_dialogue_tree(
    npc_id: uuid.UUID,
    data: DialogueTreeCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> DialogueTreeReadDTO:
    require_permission(user, "npcs.dialogue.manage")
    result = await services.upsert_dialogue_tree(session, npc_id, data)
    await session.commit()
    return result
