import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.quests.constants import QuestStatus, QuestType
from src.modules.quests.services.quest_service import (
    _check_can_accept,
    _check_cooldown,
    _check_prerequisites,
    abandon_quest,
    accept_quest,
    complete_quest,
)

_PATCH_TEMPLATE_REPO = "src.modules.quests.services.quest_service.QuestTemplateRepository"
_PATCH_PQ_REPO = "src.modules.quests.services.quest_service.PlayerQuestRepository"
_PATCH_PQS_REPO = "src.modules.quests.services.quest_service.PlayerQuestStepRepository"


def _make_template(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": "test-quest",
        "name": "Test Quest",
        "description": "A test quest",
        "short_description": "Test",
        "quest_type": QuestType.ONE_TIME,
        "prerequisites": None,
        "branch_info": None,
        "chain_order": 0,
        "quest_giver_npc_id": None,
        "turn_in_npc_id": None,
        "auto_start_trigger": None,
        "repeat_cooldown_minutes": None,
        "max_completions": None,
        "is_hidden": False,
        "sort_order": 0,
        "is_active": True,
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
        "steps": [],
        "rewards": [],
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_player_quest(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "character_id": uuid.uuid4(),
        "quest_id": uuid.uuid4(),
        "status": QuestStatus.IN_PROGRESS,
        "selected_branch_id": None,
        "started_at": datetime.now(UTC),
        "completed_at": None,
        "completion_count": 0,
        "last_completed_at": None,
        "steps": [],
        "quest_template": _make_template(),
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_quest_step(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "quest_id": uuid.uuid4(),
        "step_order": 0,
        "description": "Kill 5 creatures",
        "hint": None,
        "trigger_event_type": "creature_defeat",
        "trigger_conditions": {},
        "required_count": 5,
        "is_optional": False,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_player_quest_step(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "player_quest_id": uuid.uuid4(),
        "quest_step_id": uuid.uuid4(),
        "current_count": 0,
        "is_completed": False,
        "completed_at": None,
        "quest_step": _make_quest_step(),
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# ── Pure helper tests ───────────────────────────────────


class TestCheckPrerequisites:
    def test_no_prerequisites(self) -> None:
        ok, reason = _check_prerequisites(None, set(), 1)
        assert ok is True
        assert "No prerequisites" in reason

    def test_level_too_low(self) -> None:
        prereqs = {"min_level": 10}
        ok, reason = _check_prerequisites(prereqs, set(), 5)
        assert ok is False
        assert "level 10" in reason

    def test_level_met(self) -> None:
        prereqs = {"min_level": 10}
        ok, _reason = _check_prerequisites(prereqs, set(), 15)
        assert ok is True

    def test_missing_quest(self) -> None:
        prereqs = {"required_quests": ["quest-a", "quest-b"]}
        ok, reason = _check_prerequisites(prereqs, {"quest-a"}, 1)
        assert ok is False
        assert "quest-b" in reason

    def test_all_quests_completed(self) -> None:
        prereqs = {"required_quests": ["quest-a", "quest-b"]}
        ok, _reason = _check_prerequisites(prereqs, {"quest-a", "quest-b"}, 1)
        assert ok is True


class TestCheckCooldown:
    def test_no_cooldown(self) -> None:
        ok, _reason = _check_cooldown(None, None)
        assert ok is True

    def test_on_cooldown(self) -> None:
        last = datetime.now(UTC) - timedelta(minutes=5)
        ok, reason = _check_cooldown(last, 60)
        assert ok is False
        assert "cooldown" in reason

    def test_cooldown_expired(self) -> None:
        last = datetime.now(UTC) - timedelta(minutes=120)
        ok, _reason = _check_cooldown(last, 60)
        assert ok is True


class TestCheckCanAccept:
    def test_inactive_quest(self) -> None:
        template = _make_template(is_active=False)
        ok, reason = _check_can_accept(template, None, set(), 1)
        assert ok is False
        assert "not active" in reason

    def test_one_time_available(self) -> None:
        template = _make_template(quest_type=QuestType.ONE_TIME)
        ok, _reason = _check_can_accept(template, None, set(), 1)
        assert ok is True

    def test_one_time_already_in_progress(self) -> None:
        template = _make_template(quest_type=QuestType.ONE_TIME)
        pq = _make_player_quest(status=QuestStatus.IN_PROGRESS)
        ok, reason = _check_can_accept(template, pq, set(), 1)
        assert ok is False
        assert "already in progress" in reason

    def test_one_time_already_completed(self) -> None:
        template = _make_template(quest_type=QuestType.ONE_TIME)
        pq = _make_player_quest(status=QuestStatus.COMPLETED)
        ok, reason = _check_can_accept(template, pq, set(), 1)
        assert ok is False
        assert "already completed" in reason

    def test_repeatable_available(self) -> None:
        template = _make_template(quest_type=QuestType.REPEATABLE)
        ok, _reason = _check_can_accept(template, None, set(), 1)
        assert ok is True

    def test_repeatable_max_completions_reached(self) -> None:
        template = _make_template(quest_type=QuestType.REPEATABLE, max_completions=3)
        pq = _make_player_quest(status=QuestStatus.COMPLETED, completion_count=3)
        ok, reason = _check_can_accept(template, pq, set(), 1)
        assert ok is False
        assert "Maximum completions" in reason

    def test_repeatable_on_cooldown(self) -> None:
        template = _make_template(quest_type=QuestType.REPEATABLE, repeat_cooldown_minutes=60)
        pq = _make_player_quest(
            status=QuestStatus.COMPLETED,
            completion_count=1,
            last_completed_at=datetime.now(UTC) - timedelta(minutes=5),
        )
        ok, reason = _check_can_accept(template, pq, set(), 1)
        assert ok is False
        assert "cooldown" in reason

    def test_prerequisites_not_met(self) -> None:
        template = _make_template(prerequisites={"required_quests": ["prereq-quest"]})
        ok, reason = _check_can_accept(template, None, set(), 1)
        assert ok is False
        assert "prereq-quest" in reason


# ── Async service tests ─────────────────────────────────


class TestAcceptQuest:
    async def test_accept_new_quest(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        step = _make_quest_step(quest_id=quest_id)
        template = _make_template(id=quest_id, steps=[step])

        template_repo = AsyncMock()
        template_repo.get_with_steps_and_rewards.return_value = template

        pq_with_steps = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            quest_template=template,
            steps=[_make_player_quest_step(quest_step=step)],
        )

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.side_effect = [None, MagicMock(id=uuid.uuid4())]
        pq_repo.get_with_steps.return_value = pq_with_steps
        pq_repo.save.return_value = MagicMock()

        pqs_repo = AsyncMock()
        pqs_repo.save.return_value = MagicMock()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_PQS_REPO, return_value=pqs_repo),
        ):
            result = await accept_quest(session, char_id, quest_id)

        assert result.quest_id == quest_id
        pq_repo.save.assert_awaited_once()
        pqs_repo.save.assert_awaited_once()

    async def test_accept_quest_not_found(self) -> None:
        session = AsyncMock()
        template_repo = AsyncMock()
        template_repo.get_with_steps_and_rewards.return_value = None

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            pytest.raises(NotFoundError, match="Quest template not found"),
        ):
            await accept_quest(session, uuid.uuid4(), uuid.uuid4())

    async def test_accept_quest_validation_fails(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        template = _make_template(id=quest_id, is_active=False)
        template_repo = AsyncMock()
        template_repo.get_with_steps_and_rewards.return_value = template

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.return_value = None

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            pytest.raises(AppValidationError, match="not active"),
        ):
            await accept_quest(session, char_id, quest_id)


class TestAbandonQuest:
    async def test_abandon_one_time_deletes(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        pq = _make_player_quest(status=QuestStatus.IN_PROGRESS)
        pq_repo = AsyncMock()
        pq_repo.get_by_character_and_quest.return_value = pq

        template = _make_template(quest_type=QuestType.ONE_TIME)
        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = template

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
        ):
            await abandon_quest(session, char_id, quest_id)

        pq_repo.delete.assert_awaited_once_with(pq)

    async def test_abandon_repeatable_resets_status(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        pq = _make_player_quest(status=QuestStatus.IN_PROGRESS)
        pq_repo = AsyncMock()
        pq_repo.get_by_character_and_quest.return_value = pq

        template = _make_template(quest_type=QuestType.REPEATABLE)
        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = template

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
        ):
            await abandon_quest(session, char_id, quest_id)

        assert pq.status == QuestStatus.AVAILABLE

    async def test_abandon_not_in_progress_fails(self) -> None:
        session = AsyncMock()
        pq = _make_player_quest(status=QuestStatus.COMPLETED)
        pq_repo = AsyncMock()
        pq_repo.get_by_character_and_quest.return_value = pq

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            pytest.raises(AppValidationError, match="Can only abandon"),
        ):
            await abandon_quest(session, uuid.uuid4(), uuid.uuid4())


class TestCompleteQuest:
    async def test_complete_quest_success(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        step = _make_quest_step(is_optional=False)
        pqs = _make_player_quest_step(quest_step=step, is_completed=True)
        pq = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            status=QuestStatus.IN_PROGRESS,
            steps=[pqs],
        )

        pq_repo = AsyncMock()
        pq_repo.get_with_steps.return_value = pq

        template = _make_template(id=quest_id, turn_in_npc_id=None)
        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = template

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
        ):
            result = await complete_quest(session, char_id, quest_id)

        assert result.status == QuestStatus.COMPLETED
        assert result.completion_count == 1
        assert result.completed_at is not None

    async def test_complete_quest_incomplete_steps(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        step = _make_quest_step(is_optional=False)
        pqs = _make_player_quest_step(quest_step=step, is_completed=False)
        pq = _make_player_quest(
            quest_id=quest_id,
            status=QuestStatus.IN_PROGRESS,
            steps=[pqs],
        )

        pq_repo = AsyncMock()
        pq_repo.get_with_steps.return_value = pq

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            pytest.raises(AppValidationError, match="Not all required steps"),
        ):
            await complete_quest(session, char_id, quest_id)

    async def test_complete_quest_with_branch_choice(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        pq = _make_player_quest(
            quest_id=quest_id,
            status=QuestStatus.IN_PROGRESS,
            steps=[],
        )

        pq_repo = AsyncMock()
        pq_repo.get_with_steps.return_value = pq

        template = _make_template(id=quest_id)
        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = template

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
        ):
            result = await complete_quest(session, char_id, quest_id, branch_choice="path_a")

        assert result.selected_branch_id == "path_a"
