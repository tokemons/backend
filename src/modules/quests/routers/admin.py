import uuid

from dishka import FromDishka
from fastapi import APIRouter, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.quests.dto import (
    QuestRewardCreateDTO,
    QuestRewardReadDTO,
    QuestStepCreateDTO,
    QuestStepReadDTO,
    QuestTemplateCreateDTO,
    QuestTemplateReadDTO,
    QuestTemplateUpdateDTO,
)
from src.modules.quests.services import quest_service

admin_router = APIRouter(prefix="/quests/admin", tags=["quests / admin"], route_class=AuthAwareDishkaRoute)


@admin_router.post("/templates", status_code=status.HTTP_201_CREATED)
async def create_quest_template(
    data: QuestTemplateCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> QuestTemplateReadDTO:
    require_permission(user, "quests.create")
    result = await quest_service.create_quest_template(session, data)
    await session.commit()
    return result


@admin_router.put("/templates/{quest_id}")
async def update_quest_template(
    quest_id: uuid.UUID,
    data: QuestTemplateUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> QuestTemplateReadDTO:
    require_permission(user, "quests.update")
    result = await quest_service.update_quest_template(session, quest_id, data)
    await session.commit()
    return result


@admin_router.delete("/templates/{quest_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quest_template(
    quest_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "quests.delete")
    await quest_service.delete_quest_template(session, quest_id)
    await session.commit()


@admin_router.post("/templates/{quest_id}/steps", status_code=status.HTTP_201_CREATED)
async def add_quest_step(
    quest_id: uuid.UUID,
    data: QuestStepCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> QuestStepReadDTO:
    require_permission(user, "quests.create")
    result = await quest_service.add_step(session, quest_id, data)
    await session.commit()
    return result


@admin_router.post("/templates/{quest_id}/rewards", status_code=status.HTTP_201_CREATED)
async def add_quest_reward(
    quest_id: uuid.UUID,
    data: QuestRewardCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> QuestRewardReadDTO:
    require_permission(user, "quests.create")
    result = await quest_service.add_reward(session, quest_id, data)
    await session.commit()
    return result
