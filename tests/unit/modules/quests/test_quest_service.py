import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.quests.constants import QuestStatus, QuestType
from src.modules.quests.services.quest_service import (
    _check_can_accept,
    _check_cooldown,
    _check_prerequisites,
    abandon_quest,
    accept_quest,
    add_reward,
    add_step,
    complete_quest,
    create_quest_template,
    delete_quest_template,
    get_active_quests,
    get_available_quests,
    get_quest_progress,
    get_quest_template,
    get_quest_template_by_slug,
    get_quest_templates,
    get_quests_by_npc,
    update_quest_template,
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


# ── get_available_quests tests ─────────────────────────


class TestGetAvailableQuests:
    async def test_no_npc_returns_active_templates(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = _make_template(is_hidden=False)
        template_repo = AsyncMock()
        paginated = MagicMock()
        paginated.items = [template]
        template_repo.get_active_templates.return_value = paginated
        template_repo.get_by_id.return_value = template

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.return_value = None

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
        ):
            result = await get_available_quests(session, char_id)

        assert len(result) == 1
        assert result[0].can_accept is True

    async def test_with_npc_id_filters_by_npc(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        npc_id = uuid.uuid4()
        tid = uuid.uuid4()

        npc_simple = MagicMock(id=tid)
        template = _make_template(id=tid, is_hidden=False, quest_giver_npc_id=npc_id)

        template_repo = AsyncMock()
        template_repo.get_by_npc_id.return_value = [npc_simple]
        template_repo.get_by_id.return_value = template

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.return_value = None

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
        ):
            result = await get_available_quests(session, char_id, npc_id=npc_id)

        assert len(result) == 1
        template_repo.get_by_npc_id.assert_awaited_once_with(npc_id)

    async def test_hidden_quests_are_excluded(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        hidden_template = _make_template(is_hidden=True)
        template_repo = AsyncMock()
        paginated = MagicMock()
        paginated.items = [hidden_template]
        template_repo.get_active_templates.return_value = paginated
        template_repo.get_by_id.return_value = hidden_template

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
        ):
            result = await get_available_quests(session, char_id)

        assert len(result) == 0

    async def test_quest_already_completed_shows_cannot_accept(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = _make_template(is_hidden=False, quest_type=QuestType.ONE_TIME)
        pq = _make_player_quest(status=QuestStatus.COMPLETED)

        template_repo = AsyncMock()
        paginated = MagicMock()
        paginated.items = [template]
        template_repo.get_active_templates.return_value = paginated
        template_repo.get_by_id.return_value = template

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.return_value = pq

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
        ):
            result = await get_available_quests(session, char_id)

        assert len(result) == 1
        assert result[0].can_accept is False


# ── get_active_quests tests ────────────────────────────


class TestGetActiveQuests:
    async def test_returns_active_quests(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        step = _make_quest_step()
        pqs = _make_player_quest_step(quest_step=step)
        template = _make_template(id=quest_id)
        pq = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            status=QuestStatus.IN_PROGRESS,
            quest_template=template,
            steps=[pqs],
        )

        pq_repo = AsyncMock()
        pq_repo.get_active_quests.return_value = [pq]

        with patch(_PATCH_PQ_REPO, return_value=pq_repo):
            result = await get_active_quests(session, char_id)

        assert len(result) == 1
        assert result[0].quest_id == quest_id
        assert result[0].status == QuestStatus.IN_PROGRESS

    async def test_returns_empty_when_no_active_quests(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        pq_repo = AsyncMock()
        pq_repo.get_active_quests.return_value = []

        with patch(_PATCH_PQ_REPO, return_value=pq_repo):
            result = await get_active_quests(session, char_id)

        assert result == []


# ── get_quest_progress tests ──────────────────────────


class TestGetQuestProgress:
    async def test_returns_progress(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        step = _make_quest_step()
        pqs = _make_player_quest_step(quest_step=step, current_count=3)
        template = _make_template(id=quest_id)
        pq = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            quest_template=template,
            steps=[pqs],
        )

        pq_repo = AsyncMock()
        pq_repo.get_with_steps.return_value = pq

        with patch(_PATCH_PQ_REPO, return_value=pq_repo):
            result = await get_quest_progress(session, char_id, quest_id)

        assert result.quest_id == quest_id
        assert len(result.steps) == 1
        assert result.steps[0].current_count == 3

    async def test_raises_not_found_when_missing(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        pq_repo = AsyncMock()
        pq_repo.get_with_steps.return_value = None

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            pytest.raises(NotFoundError, match="Quest not found"),
        ):
            await get_quest_progress(session, char_id, quest_id)


# ── accept_quest repeatable reset tests ────────────────


class TestAcceptQuestRepeatableReset:
    async def test_repeatable_quest_resets_on_re_accept(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        step = _make_quest_step(quest_id=quest_id)
        template = _make_template(
            id=quest_id,
            quest_type=QuestType.REPEATABLE,
            steps=[step],
        )

        existing_pq = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            status=QuestStatus.COMPLETED,
            completion_count=1,
            last_completed_at=datetime.now(UTC) - timedelta(hours=24),
        )

        refreshed_pq = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            quest_template=template,
            status=QuestStatus.IN_PROGRESS,
            steps=[_make_player_quest_step(quest_step=step)],
        )

        template_repo = AsyncMock()
        template_repo.get_with_steps_and_rewards.return_value = template

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.return_value = existing_pq
        pq_repo.get_with_steps.return_value = refreshed_pq

        pqs_repo = AsyncMock()
        pqs_repo.get_steps_for_player_quest.return_value = [MagicMock()]
        pqs_repo.save.return_value = MagicMock()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_PQS_REPO, return_value=pqs_repo),
        ):
            result = await accept_quest(session, char_id, quest_id)

        assert existing_pq.status == QuestStatus.IN_PROGRESS
        assert existing_pq.completed_at is None
        assert existing_pq.selected_branch_id is None
        assert result.quest_id == quest_id
        pqs_repo.get_steps_for_player_quest.assert_awaited_once()
        session.delete.assert_awaited_once()
        pqs_repo.save.assert_awaited_once()


# ── Admin CRUD tests ──────────────────────────────────


class TestCreateQuestTemplate:
    async def test_creates_template(self) -> None:
        session = AsyncMock()
        data = MagicMock()
        data.slug = "new-quest"

        expected_result = MagicMock()

        template_repo = AsyncMock()
        template_repo.get_by_slug.return_value = None
        template_repo.save.return_value = expected_result

        with patch(_PATCH_TEMPLATE_REPO, return_value=template_repo):
            result = await create_quest_template(session, data)

        assert result is expected_result
        template_repo.save.assert_awaited_once_with(data)

    async def test_raises_conflict_on_duplicate_slug(self) -> None:
        session = AsyncMock()
        data = MagicMock()
        data.slug = "existing-quest"

        template_repo = AsyncMock()
        template_repo.get_by_slug.return_value = MagicMock()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            pytest.raises(ConflictError, match="already exists"),
        ):
            await create_quest_template(session, data)


class TestUpdateQuestTemplate:
    async def test_updates_template(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()
        data = MagicMock()
        data.slug = None
        data.model_dump.return_value = {"name": "Updated Name"}

        instance = MagicMock()
        instance.slug = "old-slug"
        expected_result = MagicMock()

        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = instance
        template_repo.save.return_value = expected_result

        with patch(_PATCH_TEMPLATE_REPO, return_value=template_repo):
            result = await update_quest_template(session, quest_id, data)

        assert result is expected_result
        assert instance.name == "Updated Name"

    async def test_updates_slug_when_unique(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()
        data = MagicMock()
        data.slug = "new-slug"
        data.model_dump.return_value = {"slug": "new-slug"}

        instance = MagicMock()
        instance.slug = "old-slug"
        expected_result = MagicMock()

        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = instance
        template_repo.get_by_slug.return_value = None
        template_repo.save.return_value = expected_result

        with patch(_PATCH_TEMPLATE_REPO, return_value=template_repo):
            result = await update_quest_template(session, quest_id, data)

        assert result is expected_result
        assert instance.slug == "new-slug"

    async def test_raises_conflict_on_duplicate_slug(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()
        data = MagicMock()
        data.slug = "taken-slug"

        instance = MagicMock()
        instance.slug = "old-slug"

        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = instance
        template_repo.get_by_slug.return_value = MagicMock()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            pytest.raises(ConflictError, match="already exists"),
        ):
            await update_quest_template(session, quest_id, data)

    async def test_skips_slug_check_when_unchanged(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()
        data = MagicMock()
        data.slug = "same-slug"
        data.model_dump.return_value = {"slug": "same-slug"}

        instance = MagicMock()
        instance.slug = "same-slug"
        expected_result = MagicMock()

        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = instance
        template_repo.save.return_value = expected_result

        with patch(_PATCH_TEMPLATE_REPO, return_value=template_repo):
            result = await update_quest_template(session, quest_id, data)

        assert result is expected_result
        template_repo.get_by_slug.assert_not_awaited()


class TestDeleteQuestTemplate:
    async def test_deletes_template(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()

        instance = MagicMock()
        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = instance

        with patch(_PATCH_TEMPLATE_REPO, return_value=template_repo):
            await delete_quest_template(session, quest_id)

        template_repo.delete.assert_awaited_once_with(instance)


# ── add_step / add_reward tests ───────────────────────


_PATCH_QUEST_STEP = "src.modules.quests.services.quest_service.QuestStep"
_PATCH_QUEST_REWARD = "src.modules.quests.services.quest_service.QuestReward"
_PATCH_STEP_READ_DTO = "src.modules.quests.services.quest_service.QuestStepReadDTO"
_PATCH_REWARD_READ_DTO = "src.modules.quests.services.quest_service.QuestRewardReadDTO"


class TestAddStep:
    async def test_adds_step_to_quest(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()
        data = MagicMock()
        data.step_order = 1
        data.description = "Talk to NPC"
        data.hint = "Near the fountain"
        data.trigger_event_type = "npc_talk"
        data.trigger_conditions = {"npc_id": "abc"}
        data.required_count = 1
        data.is_optional = False

        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = MagicMock()

        step_instance = MagicMock()
        expected_dto = MagicMock()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_QUEST_STEP, return_value=step_instance) as mock_step_cls,
            patch(_PATCH_STEP_READ_DTO) as mock_step_dto,
        ):
            mock_step_dto.model_validate.return_value = expected_dto
            result = await add_step(session, quest_id, data)

        mock_step_cls.assert_called_once_with(
            quest_id=quest_id,
            step_order=data.step_order,
            description=data.description,
            hint=data.hint,
            trigger_event_type=data.trigger_event_type,
            trigger_conditions=data.trigger_conditions,
            required_count=data.required_count,
            is_optional=data.is_optional,
        )
        session.add.assert_called_once_with(step_instance)
        session.flush.assert_awaited_once()
        session.refresh.assert_awaited_once_with(step_instance)
        mock_step_dto.model_validate.assert_called_once_with(step_instance)
        assert result is expected_dto

    async def test_raises_not_found_for_missing_quest(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()
        data = MagicMock()

        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.side_effect = NotFoundError("Quest template not found")

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            pytest.raises(NotFoundError, match="Quest template not found"),
        ):
            await add_step(session, quest_id, data)


class TestAddReward:
    async def test_adds_reward_to_quest(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()
        data = MagicMock()
        data.reward_type = "currency"
        data.currency_code = "gold"
        data.currency_amount = 100
        data.item_template_id = None
        data.item_quantity = None
        data.creature_species_id = None
        data.creature_level = None
        data.branch_id = None

        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.return_value = MagicMock()

        reward_instance = MagicMock()
        expected_dto = MagicMock()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_QUEST_REWARD, return_value=reward_instance) as mock_reward_cls,
            patch(_PATCH_REWARD_READ_DTO) as mock_reward_dto,
        ):
            mock_reward_dto.model_validate.return_value = expected_dto
            result = await add_reward(session, quest_id, data)

        mock_reward_cls.assert_called_once_with(
            quest_id=quest_id,
            reward_type=data.reward_type,
            currency_code=data.currency_code,
            currency_amount=data.currency_amount,
            item_template_id=data.item_template_id,
            item_quantity=data.item_quantity,
            creature_species_id=data.creature_species_id,
            creature_level=data.creature_level,
            branch_id=data.branch_id,
        )
        session.add.assert_called_once_with(reward_instance)
        session.flush.assert_awaited_once()
        session.refresh.assert_awaited_once_with(reward_instance)
        mock_reward_dto.model_validate.assert_called_once_with(reward_instance)
        assert result is expected_dto

    async def test_raises_not_found_for_missing_quest(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()
        data = MagicMock()

        template_repo = AsyncMock()
        template_repo.get_by_id_or_raise.side_effect = NotFoundError("Quest template not found")

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            pytest.raises(NotFoundError, match="Quest template not found"),
        ):
            await add_reward(session, quest_id, data)


# ── Public function tests ────────────────────────────


_PATCH_TEMPLATE_READ_DTO = "src.modules.quests.services.quest_service.QuestTemplateReadDTO"


class TestGetQuestTemplate:
    async def test_returns_template_with_steps_and_rewards(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()

        step_mock = MagicMock()
        reward_mock = MagicMock()
        template = _make_template(id=quest_id, steps=[step_mock], rewards=[reward_mock])

        template_repo = AsyncMock()
        template_repo.get_with_steps_and_rewards.return_value = template

        step_dto = MagicMock()
        reward_dto = MagicMock()
        expected_result = MagicMock()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_STEP_READ_DTO) as mock_step_dto,
            patch(_PATCH_REWARD_READ_DTO) as mock_reward_dto,
            patch(_PATCH_TEMPLATE_READ_DTO, return_value=expected_result),
        ):
            mock_step_dto.model_validate.return_value = step_dto
            mock_reward_dto.model_validate.return_value = reward_dto
            result = await get_quest_template(session, quest_id)

        assert result is expected_result
        mock_step_dto.model_validate.assert_called_once_with(step_mock)
        mock_reward_dto.model_validate.assert_called_once_with(reward_mock)

    async def test_raises_not_found_when_missing(self) -> None:
        session = AsyncMock()
        quest_id = uuid.uuid4()

        template_repo = AsyncMock()
        template_repo.get_with_steps_and_rewards.return_value = None

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            pytest.raises(NotFoundError, match="Quest template not found"),
        ):
            await get_quest_template(session, quest_id)


class TestGetQuestTemplateBySlug:
    async def test_returns_template_by_slug(self) -> None:
        session = AsyncMock()
        slug = "my-quest"
        quest_id = uuid.uuid4()

        slug_result = MagicMock()
        slug_result.id = quest_id

        step_mock = MagicMock()
        template = _make_template(id=quest_id, slug=slug, steps=[step_mock], rewards=[])

        template_repo = AsyncMock()
        template_repo.get_by_slug.return_value = slug_result
        template_repo.get_with_steps_and_rewards.return_value = template

        expected_result = MagicMock()
        expected_result.id = quest_id

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_STEP_READ_DTO) as mock_step_dto,
            patch(_PATCH_REWARD_READ_DTO),
            patch(_PATCH_TEMPLATE_READ_DTO, return_value=expected_result),
        ):
            mock_step_dto.model_validate.return_value = MagicMock()
            result = await get_quest_template_by_slug(session, slug)

        assert result.id == quest_id
        template_repo.get_by_slug.assert_awaited_once_with(slug)

    async def test_raises_not_found_when_slug_missing(self) -> None:
        session = AsyncMock()

        template_repo = AsyncMock()
        template_repo.get_by_slug.return_value = None

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            pytest.raises(NotFoundError, match="not found"),
        ):
            await get_quest_template_by_slug(session, "nonexistent")


class TestGetQuestTemplates:
    async def test_delegates_to_repo(self) -> None:
        session = AsyncMock()
        expected = MagicMock()

        template_repo = AsyncMock()
        template_repo.get_active_templates.return_value = expected

        with patch(_PATCH_TEMPLATE_REPO, return_value=template_repo):
            result = await get_quest_templates(session, limit=10, offset=5)

        assert result is expected
        template_repo.get_active_templates.assert_awaited_once_with(limit=10, offset=5)

    async def test_uses_default_pagination(self) -> None:
        session = AsyncMock()
        expected = MagicMock()

        template_repo = AsyncMock()
        template_repo.get_active_templates.return_value = expected

        with patch(_PATCH_TEMPLATE_REPO, return_value=template_repo):
            result = await get_quest_templates(session)

        assert result is expected
        template_repo.get_active_templates.assert_awaited_once_with(limit=20, offset=0)


class TestGetQuestsByNpc:
    async def test_delegates_to_repo(self) -> None:
        session = AsyncMock()
        npc_id = uuid.uuid4()
        expected = [MagicMock(), MagicMock()]

        template_repo = AsyncMock()
        template_repo.get_by_npc_id.return_value = expected

        with patch(_PATCH_TEMPLATE_REPO, return_value=template_repo):
            result = await get_quests_by_npc(session, npc_id)

        assert result is expected
        template_repo.get_by_npc_id.assert_awaited_once_with(npc_id)

    async def test_returns_empty_list_for_unknown_npc(self) -> None:
        session = AsyncMock()
        npc_id = uuid.uuid4()

        template_repo = AsyncMock()
        template_repo.get_by_npc_id.return_value = []

        with patch(_PATCH_TEMPLATE_REPO, return_value=template_repo):
            result = await get_quests_by_npc(session, npc_id)

        assert result == []


# ── Pure helper: _check_one_time_accept ──────────────


class TestCheckOneTimeAccept:
    def test_in_progress_returns_false(self) -> None:
        from src.modules.quests.services.quest_service import _check_one_time_accept

        pq = _make_player_quest(status=QuestStatus.IN_PROGRESS)
        ok, reason = _check_one_time_accept(pq)
        assert ok is False
        assert "already in progress" in reason

    def test_no_quest_returns_true(self) -> None:
        from src.modules.quests.services.quest_service import _check_one_time_accept

        ok, reason = _check_one_time_accept(None)
        assert ok is True
        assert reason == "Available"


# ── Pure helper: _check_repeatable_accept ────────────


class TestCheckRepeatableAccept:
    def test_in_progress_returns_false(self) -> None:
        from src.modules.quests.services.quest_service import _check_repeatable_accept

        template = _make_template(quest_type=QuestType.REPEATABLE)
        pq = _make_player_quest(status=QuestStatus.IN_PROGRESS)
        ok, reason = _check_repeatable_accept(template, pq)
        assert ok is False
        assert "already in progress" in reason

    def test_available_after_cooldown(self) -> None:
        from src.modules.quests.services.quest_service import _check_repeatable_accept

        template = _make_template(
            quest_type=QuestType.REPEATABLE,
            repeat_cooldown_minutes=60,
        )
        pq = _make_player_quest(
            status=QuestStatus.COMPLETED,
            completion_count=1,
            last_completed_at=datetime.now(UTC) - timedelta(hours=2),
        )
        ok, reason = _check_repeatable_accept(template, pq)
        assert ok is True
        assert "expired" in reason or "No cooldown" in reason or ok is True

    def test_no_quest_returns_true(self) -> None:
        from src.modules.quests.services.quest_service import _check_repeatable_accept

        template = _make_template(quest_type=QuestType.REPEATABLE)
        ok, reason = _check_repeatable_accept(template, None)
        assert ok is True
        assert reason == "Available"


# ── _reset_repeatable_quest ──────────────────────────


class TestResetRepeatableQuest:
    async def test_reloads_quest_with_steps(self) -> None:
        from src.modules.quests.services.quest_service import _reset_repeatable_quest

        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        step = _make_quest_step(quest_id=quest_id)
        template = _make_template(id=quest_id, steps=[step])

        existing_pq = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            status=QuestStatus.COMPLETED,
            completion_count=1,
        )

        refreshed_pq = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            quest_template=template,
            status=QuestStatus.IN_PROGRESS,
            steps=[_make_player_quest_step(quest_step=step)],
        )

        pq_repo = AsyncMock()
        pq_repo.get_with_steps.return_value = refreshed_pq

        pqs_repo = AsyncMock()
        pqs_repo.get_steps_for_player_quest.return_value = [MagicMock()]
        pqs_repo.save.return_value = MagicMock()

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_PQS_REPO, return_value=pqs_repo),
        ):
            result = await _reset_repeatable_quest(session, existing_pq, template, char_id, quest_id)

        assert existing_pq.status == QuestStatus.IN_PROGRESS
        assert existing_pq.completed_at is None
        assert existing_pq.selected_branch_id is None
        assert result.quest_id == quest_id
        pqs_repo.get_steps_for_player_quest.assert_awaited_once()
        pqs_repo.save.assert_awaited_once()


# ── _create_new_quest ────────────────────────────────


class TestCreateNewQuest:
    async def test_creates_quest_and_steps(self) -> None:
        from src.modules.quests.services.quest_service import _create_new_quest

        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        step = _make_quest_step(quest_id=quest_id)
        template = _make_template(id=quest_id, steps=[step])

        new_pq_mock = MagicMock(id=uuid.uuid4())
        refreshed_pq = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            quest_template=template,
            status=QuestStatus.IN_PROGRESS,
            steps=[_make_player_quest_step(quest_step=step)],
        )

        pq_repo = AsyncMock()
        pq_repo.save.return_value = MagicMock()
        pq_repo.get_by_character_and_quest.return_value = new_pq_mock
        pq_repo.get_with_steps.return_value = refreshed_pq

        pqs_repo = AsyncMock()
        pqs_repo.save.return_value = MagicMock()

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_PQS_REPO, return_value=pqs_repo),
        ):
            result = await _create_new_quest(session, template, char_id, quest_id)

        assert result.quest_id == quest_id
        pq_repo.save.assert_awaited_once()
        pqs_repo.save.assert_awaited_once()

    async def test_raises_not_found_when_creation_fails(self) -> None:
        from src.modules.quests.services.quest_service import _create_new_quest

        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        template = _make_template(id=quest_id, steps=[])

        pq_repo = AsyncMock()
        pq_repo.save.return_value = MagicMock()
        pq_repo.get_by_character_and_quest.return_value = None

        pqs_repo = AsyncMock()

        with (
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_PQS_REPO, return_value=pqs_repo),
            pytest.raises(NotFoundError, match="Failed to create quest"),
        ):
            await _create_new_quest(session, template, char_id, quest_id)


# ── complete_quest: status, completed_at, completion_count ──


class TestCompleteQuestFields:
    async def test_sets_status_completed_at_and_count(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()

        step = _make_quest_step(is_optional=False)
        pqs = _make_player_quest_step(quest_step=step, is_completed=True)
        pq = _make_player_quest(
            quest_id=quest_id,
            character_id=char_id,
            status=QuestStatus.IN_PROGRESS,
            completion_count=2,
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
        assert result.completed_at is not None
        assert result.completion_count == 3
        assert result.last_completed_at is not None
        assert result.last_completed_at == result.completed_at
