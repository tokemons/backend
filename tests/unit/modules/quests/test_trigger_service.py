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

    async def test_skips_null_trigger(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = MagicMock()
        template.auto_start_trigger = None

        template_repo = AsyncMock()
        template_repo.get_active_with_auto_start.return_value = [template]

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_ACCEPT) as mock_accept,
        ):
            await check_auto_start_quests(session, ["zone_enter"], char_id, {})

        mock_accept.assert_not_awaited()

    async def test_cant_accept_skips(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = MagicMock()
        template.id = uuid.uuid4()
        template.slug = "quest-1"
        template.auto_start_trigger = {"event_type": "zone_enter"}

        template_repo = AsyncMock()
        template_repo.get_active_with_auto_start.return_value = [template]

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.return_value = None

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_CHECK_CAN_ACCEPT, return_value=(False, "Level too low")),
            patch(_PATCH_ACCEPT) as mock_accept,
        ):
            await check_auto_start_quests(session, ["zone_enter"], char_id, {})

        mock_accept.assert_not_awaited()

    async def test_accept_exception_handled(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = MagicMock()
        template.id = uuid.uuid4()
        template.slug = "quest-err"
        template.auto_start_trigger = {"event_type": "zone_enter"}

        template_repo = AsyncMock()
        template_repo.get_active_with_auto_start.return_value = [template]

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()
        pq_repo.get_by_character_and_quest.return_value = None

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_CHECK_CAN_ACCEPT, return_value=(True, "Available")),
            patch(_PATCH_ACCEPT, side_effect=RuntimeError("db fail")),
        ):
            # Should not raise — exception is caught and logged
            await check_auto_start_quests(session, ["zone_enter"], char_id, {})


# ── _try_auto_complete tests ──────────────────────────


class TestTryAutoComplete:
    async def test_all_steps_done_completes(self) -> None:
        from src.modules.quests.services.quest_trigger_service import _try_auto_complete

        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()
        pq_id = uuid.uuid4()

        pq = MagicMock()
        pq.id = pq_id
        pq.quest_id = quest_id
        pq.status = QuestStatus.IN_PROGRESS

        template = MagicMock()
        template.turn_in_npc_id = None

        step = MagicMock()
        step.is_completed = True
        step.quest_step = MagicMock()
        step.quest_step.is_optional = False

        pq_with_steps = MagicMock()
        pq_with_steps.steps = [step]

        pq_repo = AsyncMock()
        pq_repo.get_by_id.return_value = pq
        pq_repo.get_with_steps.return_value = pq_with_steps

        with (
            patch(_PATCH_TEMPLATE_REPO) as mock_tmpl_cls,
            patch(_PATCH_COMPLETE) as mock_complete,
            patch(_PATCH_GRANT) as mock_grant,
        ):
            tmpl_repo = AsyncMock()
            tmpl_repo.get_by_id.return_value = template
            mock_tmpl_cls.return_value = tmpl_repo
            completed_pq = MagicMock()
            mock_complete.return_value = completed_pq

            await _try_auto_complete(session, pq_repo, {pq_id}, char_id)

        mock_complete.assert_awaited_once_with(session, char_id, quest_id)
        mock_grant.assert_awaited_once_with(session, completed_pq, char_id)

    async def test_turn_in_npc_skips(self) -> None:
        from src.modules.quests.services.quest_trigger_service import _try_auto_complete

        session = AsyncMock()
        char_id = uuid.uuid4()
        pq_id = uuid.uuid4()

        pq = MagicMock()
        pq.id = pq_id
        pq.quest_id = uuid.uuid4()
        pq.status = QuestStatus.IN_PROGRESS

        template = MagicMock()
        template.turn_in_npc_id = uuid.uuid4()  # has turn-in NPC

        pq_repo = AsyncMock()
        pq_repo.get_by_id.return_value = pq

        with (
            patch(_PATCH_TEMPLATE_REPO) as mock_tmpl_cls,
            patch(_PATCH_COMPLETE) as mock_complete,
            patch(_PATCH_GRANT) as mock_grant,
        ):
            tmpl_repo = AsyncMock()
            tmpl_repo.get_by_id.return_value = template
            mock_tmpl_cls.return_value = tmpl_repo

            await _try_auto_complete(session, pq_repo, {pq_id}, char_id)

        mock_complete.assert_not_awaited()
        mock_grant.assert_not_awaited()

    async def test_not_all_steps_skips(self) -> None:
        from src.modules.quests.services.quest_trigger_service import _try_auto_complete

        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()
        pq_id = uuid.uuid4()

        pq = MagicMock()
        pq.id = pq_id
        pq.quest_id = quest_id
        pq.status = QuestStatus.IN_PROGRESS

        template = MagicMock()
        template.turn_in_npc_id = None

        done_step = MagicMock()
        done_step.is_completed = True
        done_step.quest_step = MagicMock()
        done_step.quest_step.is_optional = False

        incomplete_step = MagicMock()
        incomplete_step.is_completed = False
        incomplete_step.quest_step = MagicMock()
        incomplete_step.quest_step.is_optional = False

        pq_with_steps = MagicMock()
        pq_with_steps.steps = [done_step, incomplete_step]

        pq_repo = AsyncMock()
        pq_repo.get_by_id.return_value = pq
        pq_repo.get_with_steps.return_value = pq_with_steps

        with (
            patch(_PATCH_TEMPLATE_REPO) as mock_tmpl_cls,
            patch(_PATCH_COMPLETE) as mock_complete,
            patch(_PATCH_GRANT) as mock_grant,
        ):
            tmpl_repo = AsyncMock()
            tmpl_repo.get_by_id.return_value = template
            mock_tmpl_cls.return_value = tmpl_repo

            await _try_auto_complete(session, pq_repo, {pq_id}, char_id)

        mock_complete.assert_not_awaited()
        mock_grant.assert_not_awaited()

    async def test_exception_handled(self) -> None:
        from src.modules.quests.services.quest_trigger_service import _try_auto_complete

        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()
        pq_id = uuid.uuid4()

        pq = MagicMock()
        pq.id = pq_id
        pq.quest_id = quest_id
        pq.status = QuestStatus.IN_PROGRESS

        template = MagicMock()
        template.turn_in_npc_id = None

        step = MagicMock()
        step.is_completed = True
        step.quest_step = MagicMock()
        step.quest_step.is_optional = False

        pq_with_steps = MagicMock()
        pq_with_steps.steps = [step]

        pq_repo = AsyncMock()
        pq_repo.get_by_id.return_value = pq
        pq_repo.get_with_steps.return_value = pq_with_steps

        with (
            patch(_PATCH_TEMPLATE_REPO) as mock_tmpl_cls,
            patch(_PATCH_COMPLETE, side_effect=RuntimeError("db fail")),
            patch(_PATCH_GRANT) as mock_grant,
        ):
            tmpl_repo = AsyncMock()
            tmpl_repo.get_by_id.return_value = template
            mock_tmpl_cls.return_value = tmpl_repo

            # Should not raise — exception is caught and logged
            await _try_auto_complete(session, pq_repo, {pq_id}, char_id)

        mock_grant.assert_not_awaited()

    async def test_optional_steps_ignored_for_completion(self) -> None:
        """_try_auto_complete: optional incomplete steps do not block completion."""
        from src.modules.quests.services.quest_trigger_service import _try_auto_complete

        session = AsyncMock()
        char_id = uuid.uuid4()
        quest_id = uuid.uuid4()
        pq_id = uuid.uuid4()

        pq = MagicMock()
        pq.id = pq_id
        pq.quest_id = quest_id
        pq.status = QuestStatus.IN_PROGRESS

        template = MagicMock()
        template.turn_in_npc_id = None

        required_step = MagicMock()
        required_step.is_completed = True
        required_step.quest_step = MagicMock()
        required_step.quest_step.is_optional = False

        optional_step = MagicMock()
        optional_step.is_completed = False
        optional_step.quest_step = MagicMock()
        optional_step.quest_step.is_optional = True

        pq_with_steps = MagicMock()
        pq_with_steps.steps = [required_step, optional_step]

        pq_repo = AsyncMock()
        pq_repo.get_by_id.return_value = pq
        pq_repo.get_with_steps.return_value = pq_with_steps

        with (
            patch(_PATCH_TEMPLATE_REPO) as mock_tmpl_cls,
            patch(_PATCH_COMPLETE) as mock_complete,
            patch(_PATCH_GRANT) as mock_grant,
        ):
            tmpl_repo = AsyncMock()
            tmpl_repo.get_by_id.return_value = template
            mock_tmpl_cls.return_value = tmpl_repo
            completed_pq = MagicMock()
            mock_complete.return_value = completed_pq

            await _try_auto_complete(session, pq_repo, {pq_id}, char_id)

        mock_complete.assert_awaited_once_with(session, char_id, quest_id)
        mock_grant.assert_awaited_once_with(session, completed_pq, char_id)


class TestCheckAutoStartQuestsConditionMatching:
    async def test_trigger_conditions_match(self) -> None:
        """check_auto_start_quests: trigger conditions are checked against event conditions."""
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = MagicMock()
        template.id = uuid.uuid4()
        template.slug = "area-quest"
        template.auto_start_trigger = {"event_type": "zone_enter", "map_id": "map-42"}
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
            await check_auto_start_quests(session, ["zone_enter"], char_id, {"map_id": "map-42"})

        mock_accept.assert_awaited_once_with(session, char_id, template.id)

    async def test_trigger_conditions_mismatch_skips(self) -> None:
        """check_auto_start_quests: mismatching conditions skip the quest."""
        session = AsyncMock()
        char_id = uuid.uuid4()

        template = MagicMock()
        template.id = uuid.uuid4()
        template.slug = "area-quest"
        template.auto_start_trigger = {"event_type": "zone_enter", "map_id": "map-42"}

        template_repo = AsyncMock()
        template_repo.get_active_with_auto_start.return_value = [template]

        pq_repo = AsyncMock()
        pq_repo.get_completed_quest_slugs.return_value = set()

        with (
            patch(_PATCH_TEMPLATE_REPO, return_value=template_repo),
            patch(_PATCH_PQ_REPO, return_value=pq_repo),
            patch(_PATCH_ACCEPT) as mock_accept,
        ):
            await check_auto_start_quests(session, ["zone_enter"], char_id, {"map_id": "map-99"})

        mock_accept.assert_not_awaited()
