from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.quests.constants import QuestStatus, QuestType
from src.modules.quests.dto import (
    PlayerQuestCreateDTO,
    PlayerQuestReadDTO,
    PlayerQuestStepCreateDTO,
    PlayerQuestStepReadDTO,
    QuestAvailabilityDTO,
    QuestRewardReadDTO,
    QuestStepReadDTO,
    QuestTemplateCreateDTO,
    QuestTemplateReadDTO,
    QuestTemplateSimpleDTO,
    QuestTemplateUpdateDTO,
)
from src.modules.quests.models import QuestReward, QuestStep
from src.modules.quests.repositories import (
    PlayerQuestRepository,
    PlayerQuestStepRepository,
    QuestTemplateRepository,
)

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.types.repositories import PaginatedResult
    from src.modules.quests.dto import QuestRewardCreateDTO, QuestStepCreateDTO
    from src.modules.quests.models import PlayerQuest, QuestTemplate


# ── Pure helpers ───────────────────────────────────────


def _check_prerequisites(
    prereqs: dict[str, Any] | None,
    completed_slugs: set[str],
    level: int,
) -> tuple[bool, str]:
    if prereqs is None:
        return True, "No prerequisites"

    required_quests: list[str] = prereqs.get("required_quests", [])
    min_level: int | None = prereqs.get("min_level")

    if min_level is not None and level < min_level:
        return False, f"Requires level {min_level}"

    missing = [q for q in required_quests if q not in completed_slugs]
    if missing:
        return False, f"Requires completed quests: {', '.join(missing)}"

    return True, "Prerequisites met"


def _check_cooldown(
    last_completed_at: datetime | None,
    cooldown_minutes: int | None,
) -> tuple[bool, str]:
    if cooldown_minutes is None or last_completed_at is None:
        return True, "No cooldown"

    cooldown_end = last_completed_at + timedelta(minutes=cooldown_minutes)
    if datetime.now(UTC) < cooldown_end:
        return False, "Quest is on cooldown"

    return True, "Cooldown expired"


def _check_one_time_accept(player_quest: "PlayerQuest | None") -> tuple[bool, str]:
    if player_quest is None:
        return True, "Available"
    if player_quest.status == QuestStatus.IN_PROGRESS:
        return False, "Quest already in progress"
    if player_quest.status == QuestStatus.COMPLETED:
        return False, "One-time quest already completed"
    return True, "Available"


def _check_repeatable_accept(
    template: "QuestTemplate",
    player_quest: "PlayerQuest | None",
) -> tuple[bool, str]:
    if player_quest is None:
        return True, "Available"

    if player_quest.status == QuestStatus.IN_PROGRESS:
        return False, "Quest already in progress"

    if player_quest.status == QuestStatus.COMPLETED:
        if template.max_completions is not None and player_quest.completion_count >= template.max_completions:
            return False, "Maximum completions reached"
        return _check_cooldown(player_quest.last_completed_at, template.repeat_cooldown_minutes)

    return True, "Available"


def _check_can_accept(
    template: "QuestTemplate",
    player_quest: "PlayerQuest | None",
    completed_slugs: set[str],
    level: int,
) -> tuple[bool, str]:
    if not template.is_active:
        return False, "Quest is not active"

    prereq_ok, prereq_reason = _check_prerequisites(template.prerequisites, completed_slugs, level)
    if not prereq_ok:
        return False, prereq_reason

    if template.quest_type == QuestType.ONE_TIME:
        return _check_one_time_accept(player_quest)

    return _check_repeatable_accept(template, player_quest)


# ── Player-facing functions ────────────────────────────


def _build_player_quest_read_dto(pq: "PlayerQuest") -> PlayerQuestReadDTO:
    steps = [
        PlayerQuestStepReadDTO(
            id=pqs.id,
            quest_step_id=pqs.quest_step_id,
            description=pqs.quest_step.description,
            current_count=pqs.current_count,
            required_count=pqs.quest_step.required_count,
            is_completed=pqs.is_completed,
        )
        for pqs in pq.steps
    ]

    return PlayerQuestReadDTO(
        id=pq.id,
        quest_id=pq.quest_id,
        quest_name=pq.quest_template.name,
        quest_slug=pq.quest_template.slug,
        status=pq.status,
        selected_branch_id=pq.selected_branch_id,
        started_at=pq.started_at,
        completed_at=pq.completed_at,
        completion_count=pq.completion_count,
        steps=steps,
    )


async def get_available_quests(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    level: int = 1,
    npc_id: "uuid.UUID | None" = None,
) -> list[QuestAvailabilityDTO]:
    template_repo = QuestTemplateRepository(session)
    pq_repo = PlayerQuestRepository(session)

    completed_slugs = await pq_repo.get_completed_quest_slugs(character_id)

    if npc_id is not None:
        templates_simple = await template_repo.get_by_npc_id(npc_id)
        template_ids = [t.id for t in templates_simple]
        templates: list["QuestTemplate"] = []
        for tid in template_ids:
            t = await template_repo.get_by_id(tid)
            if t is not None:
                templates.append(t)
    else:
        paginated = await template_repo.get_active_templates(limit=100, offset=0)
        templates = []
        for simple in paginated.items:
            t = await template_repo.get_by_id(simple.id)
            if t is not None:
                templates.append(t)

    result: list[QuestAvailabilityDTO] = []
    for template in templates:
        if template.is_hidden:
            continue

        player_quest = await pq_repo.get_by_character_and_quest(character_id, template.id)
        can_accept, reason = _check_can_accept(template, player_quest, completed_slugs, level)

        result.append(
            QuestAvailabilityDTO(
                id=template.id,
                slug=template.slug,
                name=template.name,
                short_description=template.short_description,
                quest_type=template.quest_type,
                can_accept=can_accept,
                reason=reason,
            )
        )

    return result


async def get_active_quests(
    session: "AsyncSession",
    character_id: "uuid.UUID",
) -> list[PlayerQuestReadDTO]:
    pq_repo = PlayerQuestRepository(session)
    player_quests = await pq_repo.get_active_quests(character_id)
    return [_build_player_quest_read_dto(pq) for pq in player_quests]


async def get_quest_progress(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    quest_id: "uuid.UUID",
) -> PlayerQuestReadDTO:
    pq_repo = PlayerQuestRepository(session)
    pq = await pq_repo.get_with_steps(character_id, quest_id)
    if pq is None:
        msg = "Quest not found for this character"
        raise NotFoundError(msg)
    return _build_player_quest_read_dto(pq)


async def accept_quest(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    quest_id: "uuid.UUID",
    level: int = 1,
) -> PlayerQuestReadDTO:
    template_repo = QuestTemplateRepository(session)
    template = await template_repo.get_with_steps_and_rewards(quest_id)
    if template is None:
        msg = "Quest template not found"
        raise NotFoundError(msg)

    pq_repo = PlayerQuestRepository(session)
    completed_slugs = await pq_repo.get_completed_quest_slugs(character_id)
    existing_pq = await pq_repo.get_by_character_and_quest(character_id, quest_id)

    can_accept, reason = _check_can_accept(template, existing_pq, completed_slugs, level)
    if not can_accept:
        raise ValidationError(reason)

    # For repeatable quests that were previously completed, reset
    if existing_pq is not None and existing_pq.status == QuestStatus.COMPLETED:
        return await _reset_repeatable_quest(session, existing_pq, template, character_id, quest_id)

    return await _create_new_quest(session, template, character_id, quest_id)


async def _reset_repeatable_quest(
    session: "AsyncSession",
    existing_pq: "PlayerQuest",
    template: "QuestTemplate",
    character_id: "uuid.UUID",
    quest_id: "uuid.UUID",
) -> PlayerQuestReadDTO:
    pq_repo = PlayerQuestRepository(session)
    pqs_repo = PlayerQuestStepRepository(session)

    existing_pq.status = QuestStatus.IN_PROGRESS
    existing_pq.started_at = datetime.now(UTC)
    existing_pq.completed_at = None
    existing_pq.selected_branch_id = None
    await session.flush()

    old_steps = await pqs_repo.get_steps_for_player_quest(existing_pq.id)
    for old_step in old_steps:
        await session.delete(old_step)
    await session.flush()

    for step in template.steps:
        await pqs_repo.save(PlayerQuestStepCreateDTO(player_quest_id=existing_pq.id, quest_step_id=step.id))

    pq = await pq_repo.get_with_steps(character_id, quest_id)
    if pq is None:
        msg = "Failed to load quest after accept"
        raise NotFoundError(msg)
    return _build_player_quest_read_dto(pq)


async def _create_new_quest(
    session: "AsyncSession",
    template: "QuestTemplate",
    character_id: "uuid.UUID",
    quest_id: "uuid.UUID",
) -> PlayerQuestReadDTO:
    pq_repo = PlayerQuestRepository(session)
    pqs_repo = PlayerQuestStepRepository(session)

    await pq_repo.save(PlayerQuestCreateDTO(character_id=character_id, quest_id=quest_id))

    new_pq = await pq_repo.get_by_character_and_quest(character_id, quest_id)
    if new_pq is None:
        msg = "Failed to create quest"
        raise NotFoundError(msg)

    for step in template.steps:
        await pqs_repo.save(PlayerQuestStepCreateDTO(player_quest_id=new_pq.id, quest_step_id=step.id))

    pq = await pq_repo.get_with_steps(character_id, quest_id)
    if pq is None:
        msg = "Failed to load quest after accept"
        raise NotFoundError(msg)
    return _build_player_quest_read_dto(pq)


async def abandon_quest(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    quest_id: "uuid.UUID",
) -> None:
    pq_repo = PlayerQuestRepository(session)
    pq = await pq_repo.get_by_character_and_quest(character_id, quest_id)
    if pq is None:
        msg = "Quest not found for this character"
        raise NotFoundError(msg)

    if pq.status != QuestStatus.IN_PROGRESS:
        msg = "Can only abandon in-progress quests"
        raise ValidationError(msg)

    template_repo = QuestTemplateRepository(session)
    template = await template_repo.get_by_id_or_raise(quest_id, "Quest template not found")

    if template.quest_type == QuestType.ONE_TIME:
        await pq_repo.delete(pq)
    else:
        pq.status = QuestStatus.AVAILABLE
        await session.flush()


async def complete_quest(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    quest_id: "uuid.UUID",
    branch_choice: str | None = None,
) -> "PlayerQuest":
    pq_repo = PlayerQuestRepository(session)
    pq = await pq_repo.get_with_steps(character_id, quest_id)
    if pq is None:
        msg = "Quest not found for this character"
        raise NotFoundError(msg)

    if pq.status != QuestStatus.IN_PROGRESS:
        msg = "Quest is not in progress"
        raise ValidationError(msg)

    # Check all required steps are complete
    for pqs in pq.steps:
        if not pqs.quest_step.is_optional and not pqs.is_completed:
            msg = "Not all required steps are complete"
            raise ValidationError(msg)

    now = datetime.now(UTC)
    pq.status = QuestStatus.COMPLETED
    pq.completed_at = now
    pq.completion_count += 1
    pq.last_completed_at = now

    if branch_choice is not None:
        pq.selected_branch_id = branch_choice

    await session.flush()
    return pq


# ── Admin functions ────────────────────────────────────


async def create_quest_template(
    session: "AsyncSession",
    data: QuestTemplateCreateDTO,
) -> QuestTemplateReadDTO:
    repo = QuestTemplateRepository(session)
    existing = await repo.get_by_slug(data.slug)
    if existing is not None:
        msg = f"Quest template with slug '{data.slug}' already exists"
        raise ConflictError(msg)
    return await repo.save(data)


async def update_quest_template(
    session: "AsyncSession",
    quest_id: "uuid.UUID",
    data: QuestTemplateUpdateDTO,
) -> QuestTemplateReadDTO:
    repo = QuestTemplateRepository(session)
    instance = await repo.get_by_id_or_raise(quest_id, "Quest template not found")

    if data.slug is not None and data.slug != instance.slug:
        existing = await repo.get_by_slug(data.slug)
        if existing is not None:
            msg = f"Quest template with slug '{data.slug}' already exists"
            raise ConflictError(msg)

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(instance, field, value)

    return await repo.save(instance)


async def delete_quest_template(
    session: "AsyncSession",
    quest_id: "uuid.UUID",
) -> None:
    repo = QuestTemplateRepository(session)
    instance = await repo.get_by_id_or_raise(quest_id, "Quest template not found")
    await repo.delete(instance)


async def add_step(
    session: "AsyncSession",
    quest_id: "uuid.UUID",
    data: "QuestStepCreateDTO",
) -> QuestStepReadDTO:
    template_repo = QuestTemplateRepository(session)
    await template_repo.get_by_id_or_raise(quest_id, "Quest template not found")

    step = QuestStep(
        quest_id=quest_id,
        step_order=data.step_order,
        description=data.description,
        hint=data.hint,
        trigger_event_type=data.trigger_event_type,
        trigger_conditions=data.trigger_conditions,
        required_count=data.required_count,
        is_optional=data.is_optional,
    )
    session.add(step)
    await session.flush()
    await session.refresh(step)
    return QuestStepReadDTO.model_validate(step)


async def add_reward(
    session: "AsyncSession",
    quest_id: "uuid.UUID",
    data: "QuestRewardCreateDTO",
) -> QuestRewardReadDTO:
    template_repo = QuestTemplateRepository(session)
    await template_repo.get_by_id_or_raise(quest_id, "Quest template not found")

    reward = QuestReward(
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
    session.add(reward)
    await session.flush()
    await session.refresh(reward)
    return QuestRewardReadDTO.model_validate(reward)


# ── Public functions ───────────────────────────────────


async def get_quest_template(
    session: "AsyncSession",
    quest_id: "uuid.UUID",
) -> QuestTemplateReadDTO:
    repo = QuestTemplateRepository(session)
    template = await repo.get_with_steps_and_rewards(quest_id)
    if template is None:
        msg = "Quest template not found"
        raise NotFoundError(msg)

    return QuestTemplateReadDTO(
        id=template.id,
        slug=template.slug,
        name=template.name,
        description=template.description,
        short_description=template.short_description,
        quest_type=template.quest_type,
        prerequisites=template.prerequisites,
        branch_info=template.branch_info,
        chain_order=template.chain_order,
        quest_giver_npc_id=template.quest_giver_npc_id,
        turn_in_npc_id=template.turn_in_npc_id,
        auto_start_trigger=template.auto_start_trigger,
        repeat_cooldown_minutes=template.repeat_cooldown_minutes,
        max_completions=template.max_completions,
        is_hidden=template.is_hidden,
        sort_order=template.sort_order,
        is_active=template.is_active,
        created_at=template.created_at,
        updated_at=template.updated_at,
        steps=[QuestStepReadDTO.model_validate(s) for s in template.steps],
        rewards=[QuestRewardReadDTO.model_validate(r) for r in template.rewards],
    )


async def get_quest_template_by_slug(
    session: "AsyncSession",
    slug: str,
) -> QuestTemplateReadDTO:
    repo = QuestTemplateRepository(session)
    template = await repo.get_by_slug(slug)
    if template is None:
        msg = f"Quest template with slug '{slug}' not found"
        raise NotFoundError(msg)
    return await get_quest_template(session, template.id)


async def get_quest_templates(
    session: "AsyncSession",
    limit: int = 20,
    offset: int = 0,
) -> "PaginatedResult[QuestTemplateSimpleDTO]":
    repo = QuestTemplateRepository(session)
    return await repo.get_active_templates(limit=limit, offset=offset)


async def get_quests_by_npc(
    session: "AsyncSession",
    npc_id: "uuid.UUID",
) -> list[QuestTemplateSimpleDTO]:
    repo = QuestTemplateRepository(session)
    return await repo.get_by_npc_id(npc_id)
