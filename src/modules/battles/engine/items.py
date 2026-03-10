from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.modules.battles.engine.state import CreatureBattleState, TurnEvent

LEFTOVERS_HEAL_FRACTION = 0.0625  # 6.25% max HP
LIFE_ORB_RECOIL_FRACTION = 0.10  # 10% of damage dealt
LIFE_ORB_DAMAGE_BOOST = 1.3
CHOICE_BAND_BOOST = 1.5
CHOICE_SPECS_BOOST = 1.5
CHOICE_SCARF_SPEED_BOOST = 1.5


def get_held_item_damage_modifier(attacker: CreatureBattleState, move_category: str) -> float:
    if attacker.held_item_slug is None:
        return 1.0

    if attacker.held_item_slug == "choice-band" and move_category == "physical":
        return CHOICE_BAND_BOOST
    if attacker.held_item_slug == "choice-specs" and move_category == "special":
        return CHOICE_SPECS_BOOST
    if attacker.held_item_slug == "life-orb":
        return LIFE_ORB_DAMAGE_BOOST

    return 1.0


def get_held_item_speed_modifier(creature: CreatureBattleState) -> float:
    if creature.held_item_slug == "choice-scarf":
        return CHOICE_SCARF_SPEED_BOOST
    return 1.0


def process_held_item_end_of_turn(creature: CreatureBattleState) -> list[TurnEvent]:
    """End-of-turn held item effects (e.g., Leftovers heal)."""
    from src.modules.battles.engine.state import TurnEvent

    events: list[TurnEvent] = []

    if creature.is_fainted or creature.held_item_slug is None:
        return events

    if creature.held_item_slug == "leftovers" and creature.current_hp < creature.max_hp:
        heal = max(1, int(creature.max_hp * LEFTOVERS_HEAL_FRACTION))
        creature.current_hp = min(creature.max_hp, creature.current_hp + heal)
        events.append(
            TurnEvent(
                event_type="heal",
                target_creature_id=creature.creature_id,
                data={"source": "leftovers", "heal": heal, "remaining_hp": creature.current_hp},
            )
        )

    return events


def process_life_orb_recoil(attacker: CreatureBattleState, dealt_damage: int) -> list[TurnEvent]:
    """Life Orb: 10% of damage dealt as recoil."""
    from src.modules.battles.engine.state import TurnEvent

    events: list[TurnEvent] = []

    if attacker.held_item_slug != "life-orb" or attacker.is_fainted:
        return events

    recoil = max(1, int(dealt_damage * LIFE_ORB_RECOIL_FRACTION))
    attacker.current_hp = max(0, attacker.current_hp - recoil)
    events.append(
        TurnEvent(
            event_type="recoil",
            source_creature_id=attacker.creature_id,
            target_creature_id=attacker.creature_id,
            data={"source": "life-orb", "damage": recoil, "remaining_hp": attacker.current_hp},
        )
    )

    if attacker.current_hp == 0:
        attacker.is_fainted = True
        events.append(
            TurnEvent(
                event_type="faint",
                target_creature_id=attacker.creature_id,
                data={"cause": "life-orb"},
            )
        )

    return events


def check_focus_sash(creature: CreatureBattleState, damage: int) -> tuple[int, list[TurnEvent]]:
    """Focus Sash: survive OHKO from full HP with 1 HP. Returns adjusted damage and events."""
    from src.modules.battles.engine.state import TurnEvent

    events: list[TurnEvent] = []

    if (
        creature.held_item_slug == "focus-sash"
        and not creature.focus_sash_used
        and creature.current_hp == creature.max_hp
        and damage >= creature.current_hp
    ):
        creature.focus_sash_used = True
        adjusted_damage = creature.current_hp - 1
        events.append(
            TurnEvent(
                event_type="focus_sash",
                target_creature_id=creature.creature_id,
                data={"original_damage": damage, "adjusted_damage": adjusted_damage},
            )
        )
        return adjusted_damage, events

    return damage, events
