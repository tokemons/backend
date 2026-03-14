from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.quests.dto import (
    PlayerQuestCreateDTO,
    PlayerQuestSimpleDTO,
    PlayerQuestStepCreateDTO,
    PlayerQuestStepSimpleDTO,
    QuestRewardCreateDTO,
    QuestRewardReadDTO,
    QuestStepCreateDTO,
    QuestStepReadDTO,
    QuestTemplateCreateDTO,
    QuestTemplateReadDTO,
    QuestTemplateSimpleDTO,
)
from src.modules.quests.models import PlayerQuest, PlayerQuestStep, QuestReward, QuestStep, QuestTemplate

if TYPE_CHECKING:
    import uuid

    from src.modules.quests.constants import QuestStatus


class QuestTemplateRepository(BaseRepository[QuestTemplate, QuestTemplateCreateDTO, QuestTemplateReadDTO]):
    _model = QuestTemplate
    _create_dto = QuestTemplateCreateDTO
    _read_dto = QuestTemplateReadDTO
    _default_order_by = (QuestTemplate.sort_order, QuestTemplate.created_at)

    async def get_by_slug(self, slug: str) -> QuestTemplate | None:
        query = select(QuestTemplate).where(QuestTemplate.slug == slug)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_active_templates(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[QuestTemplateSimpleDTO]:
        base_filter = (QuestTemplate.is_active.is_(True),)

        count_query = select(func.count()).select_from(QuestTemplate).where(*base_filter)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(QuestTemplate)
            .where(*base_filter)
            .order_by(QuestTemplate.sort_order, QuestTemplate.created_at)
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [QuestTemplateSimpleDTO.model_validate(t) for t in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def get_by_npc_id(self, npc_id: "uuid.UUID") -> list[QuestTemplateSimpleDTO]:
        query = (
            select(QuestTemplate)
            .where(
                QuestTemplate.quest_giver_npc_id == npc_id,
                QuestTemplate.is_active.is_(True),
            )
            .order_by(QuestTemplate.sort_order)
        )
        result = await self._session.execute(query)
        return [QuestTemplateSimpleDTO.model_validate(t) for t in result.scalars().all()]

    async def get_with_steps_and_rewards(self, quest_id: "uuid.UUID") -> QuestTemplate | None:
        query = (
            select(QuestTemplate)
            .where(QuestTemplate.id == quest_id)
            .options(
                selectinload(QuestTemplate.steps),
                selectinload(QuestTemplate.rewards),
            )
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_active_with_auto_start(self) -> list[QuestTemplate]:
        query = (
            select(QuestTemplate)
            .where(
                QuestTemplate.is_active.is_(True),
                QuestTemplate.auto_start_trigger.isnot(None),
            )
            .options(selectinload(QuestTemplate.steps))
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())


class QuestStepRepository(BaseRepository[QuestStep, QuestStepCreateDTO, QuestStepReadDTO]):
    _model = QuestStep
    _create_dto = QuestStepCreateDTO
    _read_dto = QuestStepReadDTO
    _default_order_by = (QuestStep.step_order,)

    async def get_steps_for_quest(self, quest_id: "uuid.UUID") -> list[QuestStep]:
        query = select(QuestStep).where(QuestStep.quest_id == quest_id).order_by(QuestStep.step_order)
        result = await self._session.execute(query)
        return list(result.scalars().all())


class QuestRewardRepository(BaseRepository[QuestReward, QuestRewardCreateDTO, QuestRewardReadDTO]):
    _model = QuestReward
    _create_dto = QuestRewardCreateDTO
    _read_dto = QuestRewardReadDTO

    async def get_rewards_for_quest(self, quest_id: "uuid.UUID") -> list[QuestReward]:
        query = select(QuestReward).where(QuestReward.quest_id == quest_id)
        result = await self._session.execute(query)
        return list(result.scalars().all())


class PlayerQuestRepository(BaseRepository[PlayerQuest, PlayerQuestCreateDTO, PlayerQuestSimpleDTO]):
    _model = PlayerQuest
    _create_dto = PlayerQuestCreateDTO
    _read_dto = PlayerQuestSimpleDTO

    async def get_by_character_and_quest(
        self,
        character_id: "uuid.UUID",
        quest_id: "uuid.UUID",
    ) -> PlayerQuest | None:
        query = select(PlayerQuest).where(
            PlayerQuest.character_id == character_id,
            PlayerQuest.quest_id == quest_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_active_quests(self, character_id: "uuid.UUID") -> list[PlayerQuest]:
        query = (
            select(PlayerQuest)
            .where(
                PlayerQuest.character_id == character_id,
                PlayerQuest.status == "in_progress",
            )
            .options(
                selectinload(PlayerQuest.quest_template),
                selectinload(PlayerQuest.steps).selectinload(PlayerQuestStep.quest_step),
            )
            .order_by(PlayerQuest.started_at.desc())
            .execution_options(populate_existing=True)
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_in_progress_by_trigger(
        self,
        character_id: "uuid.UUID",
        trigger_types: list[str],
    ) -> list[tuple[PlayerQuest, PlayerQuestStep, QuestStep]]:
        query = (
            select(PlayerQuest, PlayerQuestStep, QuestStep)
            .join(PlayerQuestStep, PlayerQuestStep.player_quest_id == PlayerQuest.id)
            .join(QuestStep, QuestStep.id == PlayerQuestStep.quest_step_id)
            .where(
                PlayerQuest.character_id == character_id,
                PlayerQuest.status == "in_progress",
                QuestStep.trigger_event_type.in_(trigger_types),
                PlayerQuestStep.is_completed.is_(False),
            )
        )
        result = await self._session.execute(query)
        return list(result.tuples().all())

    async def get_completed_quest_slugs(self, character_id: "uuid.UUID") -> set[str]:
        query = (
            select(QuestTemplate.slug)
            .join(PlayerQuest, PlayerQuest.quest_id == QuestTemplate.id)
            .where(
                PlayerQuest.character_id == character_id,
                PlayerQuest.status == "completed",
            )
        )
        result = await self._session.execute(query)
        return set(result.scalars().all())

    async def get_with_steps(
        self,
        character_id: "uuid.UUID",
        quest_id: "uuid.UUID",
    ) -> PlayerQuest | None:
        query = (
            select(PlayerQuest)
            .where(
                PlayerQuest.character_id == character_id,
                PlayerQuest.quest_id == quest_id,
            )
            .options(
                selectinload(PlayerQuest.quest_template),
                selectinload(PlayerQuest.steps).selectinload(PlayerQuestStep.quest_step),
            )
            .execution_options(populate_existing=True)
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_character_and_status(
        self,
        character_id: "uuid.UUID",
        status: "QuestStatus",
    ) -> list[PlayerQuest]:
        query = select(PlayerQuest).where(
            PlayerQuest.character_id == character_id,
            PlayerQuest.status == status,
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())


class PlayerQuestStepRepository(
    BaseRepository[PlayerQuestStep, PlayerQuestStepCreateDTO, PlayerQuestStepSimpleDTO],
):
    _model = PlayerQuestStep
    _create_dto = PlayerQuestStepCreateDTO
    _read_dto = PlayerQuestStepSimpleDTO

    async def get_steps_for_player_quest(self, player_quest_id: "uuid.UUID") -> list[PlayerQuestStep]:
        query = (
            select(PlayerQuestStep)
            .where(PlayerQuestStep.player_quest_id == player_quest_id)
            .options(selectinload(PlayerQuestStep.quest_step))
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_by_quest_and_step(
        self,
        player_quest_id: "uuid.UUID",
        quest_step_id: "uuid.UUID",
    ) -> PlayerQuestStep | None:
        query = select(PlayerQuestStep).where(
            PlayerQuestStep.player_quest_id == player_quest_id,
            PlayerQuestStep.quest_step_id == quest_step_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()
