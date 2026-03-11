import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from src.modules.quests.constants import QuestStatus
from src.modules.quests.repositories import PlayerQuestRepository, QuestTemplateRepository
from src.modules.quests.services.quest_reward_service import grant_rewards
from src.modules.quests.services.quest_service import _check_can_accept, accept_quest, complete_quest

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


# ── Pure helpers ───────────────────────────────────────


def _conditions_match(
    step_conditions: dict[str, Any],
    event_conditions: dict[str, Any],
) -> bool:
    """BR-012: Empty conditions match any event; otherwise all keys must match."""
    if not step_conditions:
        return True

    for key, expected in step_conditions.items():
        actual = event_conditions.get(key)
        if actual is None:
            return False
        # Coerce both to string for comparison (UUID, int, etc.)
        if str(actual) != str(expected):
            return False

    return True


# ── Event processing ───────────────────────────────────


async def process_event(
    session: "AsyncSession",
    trigger_types: list[str],
    character_id: "uuid.UUID",
    conditions: dict[str, Any],
) -> None:
    """Hot path: process game event, update matching quest steps."""
    pq_repo = PlayerQuestRepository(session)
    rows = await pq_repo.get_in_progress_by_trigger(character_id, trigger_types)

    affected_quest_ids: set["uuid.UUID"] = set()

    for _player_quest, player_step, quest_step in rows:
        if not _conditions_match(quest_step.trigger_conditions, conditions):
            continue

        player_step.current_count += 1
        if player_step.current_count >= quest_step.required_count:
            player_step.is_completed = True
            player_step.completed_at = datetime.now(UTC)

        affected_quest_ids.add(_player_quest.id)

    await session.flush()

    # Auto-complete quests where turn_in_npc_id is null (BR-006)
    await _try_auto_complete(session, pq_repo, affected_quest_ids, character_id)


async def _try_auto_complete(
    session: "AsyncSession",
    pq_repo: PlayerQuestRepository,
    quest_ids: set["uuid.UUID"],
    character_id: "uuid.UUID",
) -> None:
    template_repo = QuestTemplateRepository(session)

    for quest_id in quest_ids:
        pq = await pq_repo.get_by_id(quest_id)
        if pq is None or pq.status != QuestStatus.IN_PROGRESS:
            continue

        template = await template_repo.get_by_id(pq.quest_id)
        if template is None or template.turn_in_npc_id is not None:
            continue

        pq_with_steps = await pq_repo.get_with_steps(character_id, pq.quest_id)
        if pq_with_steps is None:
            continue

        all_required_done = all(ps.is_completed or ps.quest_step.is_optional for ps in pq_with_steps.steps)
        if not all_required_done:
            continue

        try:
            completed_pq = await complete_quest(session, character_id, pq.quest_id)
            await grant_rewards(session, completed_pq, character_id)
        except Exception:
            logger.exception("Failed to auto-complete quest %s", pq.quest_id)


async def check_auto_start_quests(
    session: "AsyncSession",
    trigger_types: list[str],
    character_id: "uuid.UUID",
    conditions: dict[str, Any],
) -> None:
    """BR-013: Auto-start quests whose auto_start_trigger matches the event."""
    template_repo = QuestTemplateRepository(session)
    pq_repo = PlayerQuestRepository(session)

    templates = await template_repo.get_active_with_auto_start()
    completed_slugs = await pq_repo.get_completed_quest_slugs(character_id)

    for template in templates:
        trigger = template.auto_start_trigger
        if trigger is None:
            continue

        event_type = trigger.get("event_type")
        if event_type not in trigger_types:
            continue

        # Check trigger conditions match
        trigger_conditions = {k: v for k, v in trigger.items() if k != "event_type"}
        if not _conditions_match(trigger_conditions, conditions):
            continue

        # Check if already accepted
        existing = await pq_repo.get_by_character_and_quest(character_id, template.id)
        if existing is not None and existing.status in (QuestStatus.IN_PROGRESS, QuestStatus.COMPLETED):
            continue

        can_accept, _reason = _check_can_accept(template, existing, completed_slugs, level=1)
        if not can_accept:
            continue

        try:
            await accept_quest(session, character_id, template.id)
        except Exception:
            logger.exception("Failed to auto-start quest %s", template.slug)
