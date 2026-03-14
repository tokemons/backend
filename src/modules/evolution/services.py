from typing import TYPE_CHECKING

from src.core.constants import get_current_time_period
from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.creature_species.repositories import CreatureSpeciesRepository
from src.modules.evolution.constants import EvolutionTriggerType
from src.modules.evolution.dto import EvolutionOptionDTO, EvolutionResultDTO
from src.modules.evolution.repositories import EvolutionTriggerRepository
from src.modules.inventory.services import remove_from_inventory
from src.modules.items.repositories import ItemTemplateRepository
from src.modules.player_creatures.dto import PlayerCreatureReadDTO
from src.modules.player_creatures.repositories import PlayerCreatureRepository
from src.modules.player_creatures.services import calculate_all_stats

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.modules.evolution.models import EvolutionTrigger
    from src.modules.player_creatures.models import PlayerCreature


# ── Pure helpers ─────────────────────────────────────────


def _check_level_trigger(level: int, trigger_value: int) -> tuple[bool, str]:
    if level >= trigger_value:
        return True, f"Level {level} >= {trigger_value}"
    return False, f"Requires level {trigger_value} (current: {level})"


def _check_item_trigger(trigger_item_slug: str, provided_item_slug: str | None) -> tuple[bool, str]:
    if provided_item_slug == trigger_item_slug:
        return True, f"Item '{trigger_item_slug}' provided"
    return False, f"Requires item '{trigger_item_slug}'"


def _check_trade_trigger() -> tuple[bool, str]:
    return False, "Requires trading"


def _check_happiness_trigger(happiness: int, trigger_value: int) -> tuple[bool, str]:
    if happiness >= trigger_value:
        return True, f"Happiness {happiness} >= {trigger_value}"
    return False, f"Requires happiness {trigger_value} (current: {happiness})"


def _check_time_of_day_trigger(
    happiness: int,
    trigger_value: int,
    required_period: str,
) -> tuple[bool, str]:
    if happiness < trigger_value:
        return False, f"Requires happiness {trigger_value} (current: {happiness})"
    current_period = get_current_time_period()
    if current_period.value != required_period:
        return False, f"Requires time period '{required_period}' (current: '{current_period.value}')"
    return True, f"Happiness {happiness} >= {trigger_value} during {required_period}"


def _check_trigger_eligibility(
    creature: "PlayerCreature",
    trigger: "EvolutionTrigger",
    item_slug: str | None,
) -> tuple[bool, str]:
    match trigger.trigger_type:
        case EvolutionTriggerType.LEVEL:
            return _check_level_trigger(creature.level, trigger.trigger_value or 0)
        case EvolutionTriggerType.ITEM:
            return _check_item_trigger(trigger.trigger_item_slug or "", item_slug)
        case EvolutionTriggerType.TRADE:
            return _check_trade_trigger()
        case EvolutionTriggerType.HAPPINESS:
            return _check_happiness_trigger(creature.happiness, trigger.trigger_value or 0)
        case EvolutionTriggerType.TIME_OF_DAY:
            return _check_time_of_day_trigger(
                creature.happiness,
                trigger.trigger_value or 0,
                trigger.time_period.value if trigger.time_period else "",
            )


# ── Service functions ────────────────────────────────────


async def get_evolution_options(
    session: "AsyncSession",
    creature_id: "uuid.UUID",
    character_id: "uuid.UUID",
) -> list[EvolutionOptionDTO]:
    creature_repo = PlayerCreatureRepository(session)
    creature = await creature_repo.get_by_id_and_owner(creature_id, character_id)
    if creature is None:
        msg = "Creature not found"
        raise NotFoundError(msg)

    trigger_repo = EvolutionTriggerRepository(session)
    triggers = await trigger_repo.get_triggers_for_species(creature.species_id)

    if not triggers:
        return []

    species_repo = CreatureSpeciesRepository(session)
    options: list[EvolutionOptionDTO] = []
    for trigger in triggers:
        target_species = await species_repo.get_by_id(trigger.to_species_id)
        target_name = target_species.name if target_species else "Unknown"
        is_eligible, reason = _check_trigger_eligibility(creature, trigger, None)
        options.append(
            EvolutionOptionDTO(
                to_species_id=trigger.to_species_id,
                to_species_name=target_name,
                trigger_type=trigger.trigger_type,
                trigger_value=trigger.trigger_value,
                trigger_item_slug=trigger.trigger_item_slug,
                time_period=trigger.time_period,
                is_eligible=is_eligible,
                reason=reason,
            ),
        )

    return options


async def evolve(
    session: "AsyncSession",
    creature_id: "uuid.UUID",
    character_id: "uuid.UUID",
    to_species_id: "uuid.UUID",
    item_slug: str | None = None,
) -> EvolutionResultDTO:
    creature_repo = PlayerCreatureRepository(session)
    creature = await creature_repo.get_by_id_and_owner(creature_id, character_id)
    if creature is None:
        msg = "Creature not found"
        raise NotFoundError(msg)

    trigger_repo = EvolutionTriggerRepository(session)
    trigger = await trigger_repo.get_trigger(creature.species_id, to_species_id)
    if trigger is None:
        msg = "No evolution path exists"
        raise NotFoundError(msg)

    is_eligible, reason = _check_trigger_eligibility(creature, trigger, item_slug)
    if not is_eligible:
        raise AppValidationError(reason)

    # Consume item if item trigger
    if trigger.trigger_type == EvolutionTriggerType.ITEM:
        item_repo = ItemTemplateRepository(session)
        item_template = await item_repo.get_by_slug(trigger.trigger_item_slug or "")
        if item_template is None:
            msg = f"Item '{trigger.trigger_item_slug}' not found"
            raise NotFoundError(msg)
        await remove_from_inventory(session, character_id, item_template.id)

    # Save old state
    species_repo = CreatureSpeciesRepository(session)
    old_species = await species_repo.get_by_id_or_raise(creature.species_id, "Current species not found")
    old_max_hp = creature.max_hp
    old_current_hp = creature.current_hp

    # Load new species and update
    new_species = await species_repo.get_by_id_or_raise(to_species_id, "Target species not found")
    creature.species_id = to_species_id

    # Recalculate stats
    ivs = {
        "iv_hp": creature.iv_hp,
        "iv_attack": creature.iv_attack,
        "iv_defense": creature.iv_defense,
        "iv_special_attack": creature.iv_special_attack,
        "iv_special_defense": creature.iv_special_defense,
        "iv_speed": creature.iv_speed,
    }
    evs = {
        "ev_hp": creature.ev_hp,
        "ev_attack": creature.ev_attack,
        "ev_defense": creature.ev_defense,
        "ev_special_attack": creature.ev_special_attack,
        "ev_special_defense": creature.ev_special_defense,
        "ev_speed": creature.ev_speed,
    }
    stats = calculate_all_stats(new_species, creature.level, creature.nature, ivs, evs)

    # HP preservation
    new_max_hp = stats["max_hp"]
    new_current_hp = max(1, round(old_current_hp / old_max_hp * new_max_hp))

    # Apply stats
    creature.max_hp = new_max_hp
    creature.current_hp = new_current_hp
    creature.attack = stats["attack"]
    creature.defense = stats["defense"]
    creature.special_attack = stats["special_attack"]
    creature.special_defense = stats["special_defense"]
    creature.speed = stats["speed"]

    await session.flush()
    await session.refresh(creature)

    return EvolutionResultDTO(
        creature=PlayerCreatureReadDTO.model_validate(creature),
        from_species_name=old_species.name,
        to_species_name=new_species.name,
    )
