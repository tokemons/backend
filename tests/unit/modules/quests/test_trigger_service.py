import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from src.modules.quests.constants import QuestStatus
from src.modules.quests.services.quest_trigger_service import (
    _conditions_match,
    check_auto_start_quests,
    process_event,
)

_PATCH_PQ_REPO = "src.modules.quests.services.quest_trigger_service.PlayerQuestRepository"
_PATCH_TEMPLATE_REPO = "src.modules.quests.services.quest_trigger_service.QuestTemplateRepository"
_PATCH_COMPLETE = "src.modules.quests.services.quest_trigger_service.complete_quest"
_PATCH_GRANT = "src.modules.quests.services.quest_trigger_service.grant_rewards"
_PATCH_ACCEPT = "src.modules.quests.services.quest_trigger_service.accept_quest"
_PATCH_CHECK_CAN_ACCEPT = "src.modules.quests.services.quest_trigger_service._check_can_accept"


# ── Pure helper tests ───────────────────────────────────


class TestConditionsMatch:
    def test_empty_conditions_match_anything(self) -> None:
        assert _conditions_match({}, {"species_id": "abc"}) is True

    def test_exact_match(self) -> None:
        assert _conditions_match({"species_id": "abc"}, {"species_id": "abc"}) is True

    def test_uuid_string_coercion(self) -> None:
        uid = uuid.uuid4()
        assert _conditions_match({"species_id": str(uid)}, {"species_id": str(uid)}) is True

    def test_no_match(self) -> None:
        assert _conditions_match({"species_id": "abc"}, {"species_id": "def"}) is False

    def test_missing_key(self) -> None:
        assert _conditions_match({"map_id": "abc"}, {"species_id": "abc"}) is False

    def test_multiple_conditions_all_must_match(self) -> None:
        step_conds = {"species_id": "abc", "map_id": "xyz"}
        event_conds = {"species_id": "abc", "map_id": "xyz"}
        assert _conditions_match(step_conds, event_conds) is True

    def test_multiple_conditions_partial_mismatch(self) -> None:
        step_conds = {"species_id": "abc", "map_id": "xyz"}
        event_conds = {"species_id": "abc", "map_id": "other"}
        assert _conditions_match(step_conds, event_conds) is False


# ── Async tests ─────────────────────────────────────────


class TestProcessEvent:
    async def test_increments_matching_step(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        quest_step = MagicMock()
        quest_step.trigger_conditions = {"species_id": "abc"}
        quest_step.required_count = 3

        player_step = MagicMock()
        player_step.current_count = 1
        player_step.is_completed = False

        player_quest = MagicMock()
        player_quest.id = uuid.uuid4()
        player_quest.status = QuestStatus.IN_PROGRESS
        player_quest.quest_id = uuid.uuid4()

        pq_repo = AsyncMock()
        pq_repo.get_in_progress_by_trigger.return_value = [(player_quest, player_step, quest_step)]
        pq_repo.get_by_id.return_value = None  # No auto-complete

        with patch(_PATCH_PQ_REPO, return_value=pq_repo):
            await process_event(session, ["creature_defeat"], char_id, {"species_id": "abc"})

        assert player_step.current_count == 2
        assert player_step.is_completed is False

    async def test_completes_step_at_required_count(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        quest_step = MagicMock()
        quest_step.trigger_conditions = {}
        quest_step.required_count = 2

        player_step = MagicMock()
        player_step.current_count = 1
        player_step.is_completed = False
        player_step.completed_at = None

        player_quest = MagicMock()
        player_quest.id = uuid.uuid4()
        player_quest.status = QuestStatus.IN_PROGRESS
        player_quest.quest_id = uuid.uuid4()

        pq_repo = AsyncMock()
        pq_repo.get_in_progress_by_trigger.return_value = [(player_quest, player_step, quest_step)]
        pq_repo.get_by_id.return_value = None

        with patch(_PATCH_PQ_REPO, return_value=pq_repo):
            await process_event(session, ["creature_defeat"], char_id, {})

        assert player_step.current_count == 2
        assert player_step.is_completed is True
        assert player_step.completed_at is not None

    async def test_skips_non_matching_conditions(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        quest_step = MagicMock()
        quest_step.trigger_conditions = {"species_id": "abc"}
        quest_step.required_count = 1

        player_step = MagicMock()
        player_step.current_count = 0

        player_quest = MagicMock()
        player_quest.id = uuid.uuid4()

        pq_repo = AsyncMock()
        pq_repo.get_in_progress_by_trigger.return_value = [(player_quest, player_step, quest_step)]

        with patch(_PATCH_PQ_REPO, return_value=pq_repo):
            await process_event(session, ["creature_defeat"], char_id, {"species_id": "def"})

        assert player_step.current_count == 0


class TestCheckAutoStartQuests:
    async def test_auto_starts_matching_quest(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = MagicMock()
        template.id = uuid.uuid4()
        template.slug = "auto-quest"
        template.auto_start_trigger = {"event_type": "zone_enter", "map_id": "map-1"}
        template.is_active = True

        template_repo = AsyncMock()
        template_repo.get_active_with_auto_start.return_value = [template]

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.return_value = None

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_CHECK_CAN_ACCEPT, return_value=(True, "Available")),
            patch(_PATCH_ACCEPT) as mock_accept,
        ):
            await check_auto_start_quests(session, ["zone_enter"], char_id, {"map_id": "map-1"})

        mock_accept.assert_awaited_once_with(session, char_id, template.id)

    async def test_skips_non_matching_event_type(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = MagicMock()
        template.auto_start_trigger = {"event_type": "zone_enter"}

        template_repo = AsyncMock()
        template_repo.get_active_with_auto_start.return_value = [template]

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_ACCEPT) as mock_accept,
        ):
            await check_auto_start_quests(session, ["creature_capture"], char_id, {})

        mock_accept.assert_not_awaited()

    async def test_skips_already_in_progress(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = MagicMock()
        template.id = uuid.uuid4()
        template.auto_start_trigger = {"event_type": "zone_enter"}

        existing_pq = MagicMock()
        existing_pq.status = QuestStatus.IN_PROGRESS

        template_repo = AsyncMock()
        template_repo.get_active_with_auto_start.return_value = [template]

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.return_value = existing_pq

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_ACCEPT) as mock_accept,
        ):
            await check_auto_start_quests(session, ["zone_enter"], char_id, {})

        mock_accept.assert_not_awaited()
