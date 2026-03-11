import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.quests.dto import QuestTemplateReadDTO, QuestTemplateSimpleDTO
from src.modules.quests.services import quest_service

public_router = APIRouter(prefix="/quests", tags=["quests"], route_class=AuthAwareDishkaRoute)


@public_router.get("/templates")
async def get_quest_templates(
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[QuestTemplateSimpleDTO]:
    result = await quest_service.get_quest_templates(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@public_router.get("/templates/{quest_id}")
async def get_quest_template(
    quest_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> QuestTemplateReadDTO:
    return await quest_service.get_quest_template(session, quest_id)


@public_router.get("/templates/slug/{slug}")
async def get_quest_template_by_slug(
    slug: str,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> QuestTemplateReadDTO:
    return await quest_service.get_quest_template_by_slug(session, slug)


@public_router.get("/npc/{npc_id}")
async def get_quests_by_npc(
    npc_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> list[QuestTemplateSimpleDTO]:
    return await quest_service.get_quests_by_npc(session, npc_id)
