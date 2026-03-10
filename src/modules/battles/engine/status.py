from __future__ import annotations

import random
from typing import TYPE_CHECKING

from src.modules.battles.constants import StatusEffect

if TYPE_CHECKING:
    from src.modules.battles.engine.state import CreatureBattleState, TurnEvent

MAX_SLEEP_TURNS = 3
PARALYSIS_SKIP_CHANCE = 0.25
FREEZE_THAW_CHANCE = 0.20
SLEEP_WAKE_CHANCE = 0.33
POISON_FRACTION = 0.125  # 12.5% max HP
BURN_FRACTION = 0.0625  # 6.25% max HP


def can_apply_status(creature: CreatureBattleState, effect: StatusEffect) -> bool:  # noqa: ARG001
    """BR-BTL-006: Only one status effect at a time."""
    if creature.status_effect is not None:
        return False
    return not creature.is_fainted


def apply_status_effect(
    creature: CreatureBattleState,
    effect: StatusEffect,
) -> TurnEvent | None:
    from src.modules.battles.engine.state import TurnEvent

    if not can_apply_status(creature, effect):
        return None

    creature.status_effect = effect
    creature.status_turns = 0

    return TurnEvent(
        event_type="status_applied",
        target_creature_id=creature.creature_id,
        data={"status": effect.value},
    )


def process_status_start_of_turn(creature: CreatureBattleState) -> tuple[bool, list[TurnEvent]]:  # noqa: PLR0911
    """Process status effects at start of turn. Returns (can_act, events)."""
    from src.modules.battles.engine.state import TurnEvent

    events: list[TurnEvent] = []

    if creature.status_effect is None:
        return True, events

    creature.status_turns += 1

    if creature.status_effect == StatusEffect.PARALYSIS:
        if random.random() < PARALYSIS_SKIP_CHANCE:
            events.append(
                TurnEvent(
                    event_type="status_prevent_action",
                    target_creature_id=creature.creature_id,
                    data={"status": StatusEffect.PARALYSIS.value},
                )
            )
            return False, events

    elif creature.status_effect == StatusEffect.SLEEP:
        if creature.status_turns > MAX_SLEEP_TURNS or random.random() < SLEEP_WAKE_CHANCE:
            events.append(
                TurnEvent(
                    event_type="status_cured",
                    target_creature_id=creature.creature_id,
                    data={"status": StatusEffect.SLEEP.value},
                )
            )
            creature.status_effect = None
            creature.status_turns = 0
            return True, events
        events.append(
            TurnEvent(
                event_type="status_prevent_action",
                target_creature_id=creature.creature_id,
                data={"status": StatusEffect.SLEEP.value},
            )
        )
        return False, events

    elif creature.status_effect == StatusEffect.FREEZE:
        if random.random() < FREEZE_THAW_CHANCE:
            events.append(
                TurnEvent(
                    event_type="status_cured",
                    target_creature_id=creature.creature_id,
                    data={"status": StatusEffect.FREEZE.value},
                )
            )
            creature.status_effect = None
            creature.status_turns = 0
            return True, events
        events.append(
            TurnEvent(
                event_type="status_prevent_action",
                target_creature_id=creature.creature_id,
                data={"status": StatusEffect.FREEZE.value},
            )
        )
        return False, events

    return True, events


def process_status_end_of_turn(creature: CreatureBattleState) -> list[TurnEvent]:
    """Process end-of-turn status damage (poison, burn)."""
    from src.modules.battles.engine.state import TurnEvent

    events: list[TurnEvent] = []

    if creature.status_effect is None or creature.is_fainted:
        return events

    if creature.status_effect == StatusEffect.POISON:
        damage = max(1, int(creature.max_hp * POISON_FRACTION))
        creature.current_hp = max(0, creature.current_hp - damage)
        events.append(
            TurnEvent(
                event_type="status_damage",
                target_creature_id=creature.creature_id,
                data={"status": StatusEffect.POISON.value, "damage": damage, "remaining_hp": creature.current_hp},
            )
        )
        if creature.current_hp == 0:
            creature.is_fainted = True
            events.append(
                TurnEvent(
                    event_type="faint",
                    target_creature_id=creature.creature_id,
                    data={"cause": "poison"},
                )
            )

    elif creature.status_effect == StatusEffect.BURN:
        damage = max(1, int(creature.max_hp * BURN_FRACTION))
        creature.current_hp = max(0, creature.current_hp - damage)
        events.append(
            TurnEvent(
                event_type="status_damage",
                target_creature_id=creature.creature_id,
                data={"status": StatusEffect.BURN.value, "damage": damage, "remaining_hp": creature.current_hp},
            )
        )
        if creature.current_hp == 0:
            creature.is_fainted = True
            events.append(
                TurnEvent(
                    event_type="faint",
                    target_creature_id=creature.creature_id,
                    data={"cause": "burn"},
                )
            )

    return events
