import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import DetailResponse
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.quests.dto import PlayerQuestReadDTO, QuestAvailabilityDTO, QuestCompletedDTO
from src.modules.quests.repositories import QuestTemplateRepository
from src.modules.quests.services import quest_reward_service, quest_service

player_router = APIRouter(prefix="/quests", tags=["quests"], route_class=AuthAwareDishkaRoute)


@player_router.get("/available")
async def get_available_quests(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    npc_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[QuestAvailabilityDTO]:
    character = await get_character_for_user(session, user)
    return await quest_service.get_available_quests(session, character.id, npc_id=npc_id)


@player_router.get("/active")
async def get_active_quests(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[PlayerQuestReadDTO]:
    character = await get_character_for_user(session, user)
    return await quest_service.get_active_quests(session, character.id)


@player_router.get("/{quest_id}/progress")
async def get_quest_progress(
    quest_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerQuestReadDTO:
    character = await get_character_for_user(session, user)
    return await quest_service.get_quest_progress(session, character.id, quest_id)


@player_router.post("/{quest_id}/accept")
async def accept_quest(
    quest_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerQuestReadDTO:
    character = await get_character_for_user(session, user)
    result = await quest_service.accept_quest(session, character.id, quest_id)
    await session.commit()
    return result


@player_router.post("/{quest_id}/abandon")
async def abandon_quest(
    quest_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> DetailResponse:
    character = await get_character_for_user(session, user)
    await quest_service.abandon_quest(session, character.id, quest_id)
    await session.commit()
    return DetailResponse(detail="Quest abandoned")


@player_router.post("/{quest_id}/complete")
async def complete_quest(
    quest_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    branch_choice: Annotated[str | None, Query()] = None,
) -> QuestCompletedDTO:
    character = await get_character_for_user(session, user)
    player_quest = await quest_service.complete_quest(session, character.id, quest_id, branch_choice)
    rewards = await quest_reward_service.grant_rewards(session, player_quest, character.id)
    await session.commit()

    template_repo = QuestTemplateRepository(session)
    template = await template_repo.get_by_id_or_raise(quest_id, "Quest template not found")

    return QuestCompletedDTO(
        quest_id=quest_id,
        quest_name=template.name,
        quest_slug=template.slug,
        rewards_granted=rewards,
    )
