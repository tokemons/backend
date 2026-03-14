import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.modules.quests.constants import QuestStatus
from src.modules.quests.repositories import (
    PlayerQuestRepository,
    PlayerQuestStepRepository,
    QuestTemplateRepository,
)
from tests.mimic.repo_helpers import make_count_result, make_scalar_result, make_scalars_result


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


def _make_quest_template_simple_mock() -> MagicMock:
    mock = MagicMock(
        id=uuid.uuid4(),
        slug="starter_quest",
        short_description="A starter quest",
        quest_type="one_time",
        sort_order=0,
    )
    mock.name = "Starter Quest"
    return mock


# ---------------------------------------------------------------------------
# QuestTemplateRepository
# ---------------------------------------------------------------------------


class TestQuestTemplateRepository:
    async def test_get_by_slug(self, mock_session: AsyncMock) -> None:
        template = MagicMock(slug="starter_quest")
        mock_session.execute.return_value = make_scalar_result(template)

        repo = QuestTemplateRepository(mock_session)
        result = await repo.get_by_slug("starter_quest")

        assert result is template
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slug_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = QuestTemplateRepository(mock_session)
        result = await repo.get_by_slug("nonexistent")

        assert result is None

    async def test_get_active_templates(self, mock_session: AsyncMock) -> None:
        template = _make_quest_template_simple_mock()
        mock_session.execute.side_effect = [
            make_count_result(1),
            make_scalars_result([template]),
        ]

        repo = QuestTemplateRepository(mock_session)
        result = await repo.get_active_templates()

        assert result.total == 1
        assert len(result.items) == 1
        assert mock_session.execute.await_count == 2

    async def test_get_active_templates_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = QuestTemplateRepository(mock_session)
        result = await repo.get_active_templates()

        assert result.total == 0
        assert result.items == []

    async def test_get_by_npc_id(self, mock_session: AsyncMock) -> None:
        template = _make_quest_template_simple_mock()
        mock_session.execute.return_value = make_scalars_result([template])

        repo = QuestTemplateRepository(mock_session)
        result = await repo.get_by_npc_id(uuid.uuid4())

        assert len(result) == 1
        mock_session.execute.assert_awaited_once()

    async def test_get_with_steps_and_rewards(self, mock_session: AsyncMock) -> None:
        template = MagicMock(id=uuid.uuid4())
        mock_session.execute.return_value = make_scalar_result(template)

        repo = QuestTemplateRepository(mock_session)
        result = await repo.get_with_steps_and_rewards(template.id)

        assert result is template
        mock_session.execute.assert_awaited_once()

    async def test_get_with_steps_and_rewards_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = QuestTemplateRepository(mock_session)
        result = await repo.get_with_steps_and_rewards(uuid.uuid4())

        assert result is None

    async def test_get_active_with_auto_start(self, mock_session: AsyncMock) -> None:
        template = MagicMock()
        mock_session.execute.return_value = make_scalars_result([template])

        repo = QuestTemplateRepository(mock_session)
        result = await repo.get_active_with_auto_start()

        assert len(result) == 1
        assert result[0] is template
        mock_session.execute.assert_awaited_once()


# ---------------------------------------------------------------------------
# PlayerQuestRepository
# ---------------------------------------------------------------------------


class TestPlayerQuestRepository:
    async def test_get_by_character_and_quest(self, mock_session: AsyncMock) -> None:
        quest = MagicMock()
        mock_session.execute.return_value = make_scalar_result(quest)

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_by_character_and_quest(uuid.uuid4(), uuid.uuid4())

        assert result is quest
        mock_session.execute.assert_awaited_once()

    async def test_get_by_character_and_quest_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_by_character_and_quest(uuid.uuid4(), uuid.uuid4())

        assert result is None

    async def test_get_active_quests(self, mock_session: AsyncMock) -> None:
        quest = MagicMock()
        mock_session.execute.return_value = make_scalars_result([quest])

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_active_quests(uuid.uuid4())

        assert len(result) == 1
        assert result[0] is quest
        mock_session.execute.assert_awaited_once()

    async def test_get_active_quests_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result([])

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_active_quests(uuid.uuid4())

        assert result == []

    async def test_get_in_progress_by_trigger(self, mock_session: AsyncMock) -> None:
        row = (MagicMock(), MagicMock(), MagicMock())
        result_mock = MagicMock()
        tuples_mock = MagicMock()
        tuples_mock.all.return_value = [row]
        result_mock.tuples.return_value = tuples_mock
        mock_session.execute.return_value = result_mock

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_in_progress_by_trigger(uuid.uuid4(), ["npc_talk"])

        assert len(result) == 1
        assert result[0] is row
        mock_session.execute.assert_awaited_once()

    async def test_get_completed_quest_slugs(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result(["quest_a", "quest_b"])

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_completed_quest_slugs(uuid.uuid4())

        assert result == {"quest_a", "quest_b"}
        mock_session.execute.assert_awaited_once()

    async def test_get_completed_quest_slugs_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result([])

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_completed_quest_slugs(uuid.uuid4())

        assert result == set()

    async def test_get_with_steps(self, mock_session: AsyncMock) -> None:
        quest = MagicMock()
        mock_session.execute.return_value = make_scalar_result(quest)

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_with_steps(uuid.uuid4(), uuid.uuid4())

        assert result is quest
        mock_session.execute.assert_awaited_once()

    async def test_get_with_steps_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_with_steps(uuid.uuid4(), uuid.uuid4())

        assert result is None

    async def test_get_by_character_and_status(self, mock_session: AsyncMock) -> None:
        quest = MagicMock()
        mock_session.execute.return_value = make_scalars_result([quest])

        repo = PlayerQuestRepository(mock_session)
        result = await repo.get_by_character_and_status(uuid.uuid4(), QuestStatus.COMPLETED)

        assert len(result) == 1
        assert result[0] is quest
        mock_session.execute.assert_awaited_once()


# ---------------------------------------------------------------------------
# PlayerQuestStepRepository
# ---------------------------------------------------------------------------


class TestPlayerQuestStepRepository:
    async def test_get_steps_for_player_quest(self, mock_session: AsyncMock) -> None:
        step = MagicMock()
        mock_session.execute.return_value = make_scalars_result([step])

        repo = PlayerQuestStepRepository(mock_session)
        result = await repo.get_steps_for_player_quest(uuid.uuid4())

        assert len(result) == 1
        assert result[0] is step
        mock_session.execute.assert_awaited_once()

    async def test_get_by_quest_and_step(self, mock_session: AsyncMock) -> None:
        step = MagicMock()
        mock_session.execute.return_value = make_scalar_result(step)

        repo = PlayerQuestStepRepository(mock_session)
        result = await repo.get_by_quest_and_step(uuid.uuid4(), uuid.uuid4())

        assert result is step
        mock_session.execute.assert_awaited_once()

    async def test_get_by_quest_and_step_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = PlayerQuestStepRepository(mock_session)
        result = await repo.get_by_quest_and_step(uuid.uuid4(), uuid.uuid4())

        assert result is None


# ---------------------------------------------------------------------------
# QuestStepRepository
# ---------------------------------------------------------------------------


class TestQuestStepRepository:
    async def test_get_steps_for_quest_returns_ordered_steps(self, mock_session: AsyncMock) -> None:
        step1 = MagicMock(step_order=0)
        step2 = MagicMock(step_order=1)
        step3 = MagicMock(step_order=2)
        mock_session.execute.return_value = make_scalars_result([step1, step2, step3])

        from src.modules.quests.repositories import QuestStepRepository

        repo = QuestStepRepository(mock_session)
        result = await repo.get_steps_for_quest(uuid.uuid4())

        assert len(result) == 3
        assert result[0] is step1
        assert result[1] is step2
        assert result[2] is step3
        mock_session.execute.assert_awaited_once()

    async def test_get_steps_for_quest_returns_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result([])

        from src.modules.quests.repositories import QuestStepRepository

        repo = QuestStepRepository(mock_session)
        result = await repo.get_steps_for_quest(uuid.uuid4())

        assert result == []
