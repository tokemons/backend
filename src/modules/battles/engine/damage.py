from __future__ import annotations

import random
from math import floor
from typing import TYPE_CHECKING

from src.modules.battles.constants import STAT_STAGE_MULTIPLIERS, StatusEffect
from src.modules.creature_species.constants import TYPE_EFFECTIVENESS

if TYPE_CHECKING:
    from src.modules.battles.engine.state import CreatureBattleState, TurnEvent
    from src.modules.maps.constants import Weather


def get_effective_stat(
    creature: CreatureBattleState,
    stat_name: str,
    ignore_negative: bool = False,
    ignore_positive: bool = False,
) -> int:
    base = creature.base_stats.get(stat_name, 0)
    stage = creature.stat_stages.get(stat_name, 0)

    if ignore_negative and stage < 0:
        stage = 0
    if ignore_positive and stage > 0:
        stage = 0

    multiplier = STAT_STAGE_MULTIPLIERS.get(stage, 1.0)
    return max(1, floor(base * multiplier))


def calculate_type_effectiveness(move_type: str, defender_types: list[str]) -> float:
    multiplier = 1.0
    for def_type in defender_types:
        multiplier *= TYPE_EFFECTIVENESS.get((move_type, def_type), 1.0)
    return multiplier


CRIT_CHANCE = 0.04
CRIT_MULTIPLIER = 1.5
STAB_MULTIPLIER = 1.5
RANDOM_MIN = 0.85
RANDOM_MAX = 1.0


def _get_type_effectiveness_events(
    type_eff: float,
    attacker: CreatureBattleState,
    defender: CreatureBattleState,
) -> list[TurnEvent]:
    from src.modules.battles.engine.state import TurnEvent

    if type_eff > 1.0:
        return [
            TurnEvent(
                event_type="super_effective",
                source_creature_id=attacker.creature_id,
                target_creature_id=defender.creature_id,
                data={"effectiveness": type_eff},
            )
        ]
    if type_eff < 1.0:
        return [
            TurnEvent(
                event_type="not_very_effective",
                source_creature_id=attacker.creature_id,
                target_creature_id=defender.creature_id,
                data={"effectiveness": type_eff},
            )
        ]
    return []


def calculate_damage(
    attacker: CreatureBattleState,
    defender: CreatureBattleState,
    move_power: int,
    move_type: str,
    move_category: str,
    weather: Weather,
    random_factor: float | None = None,
    is_critical: bool | None = None,
) -> tuple[int, list[TurnEvent]]:
    from src.modules.battles.engine.abilities import check_type_immunity, get_low_hp_type_boost
    from src.modules.battles.engine.items import get_held_item_damage_modifier
    from src.modules.battles.engine.state import TurnEvent
    from src.modules.battles.engine.weather import get_weather_type_modifier

    events: list[TurnEvent] = []

    # Type immunity via abilities (e.g., Levitate immune to Ground)
    if check_type_immunity(defender, move_type):
        events.append(
            TurnEvent(
                event_type="immune",
                source_creature_id=attacker.creature_id,
                target_creature_id=defender.creature_id,
                data={"reason": "ability", "ability": defender.ability_slug or ""},
            )
        )
        return 0, events

    # Physical vs Special stats
    atk_stat = "attack" if move_category == "physical" else "special_attack"
    def_stat = "defense" if move_category == "physical" else "special_defense"

    # Critical hit
    if is_critical is None:
        is_critical = random.random() < CRIT_CHANCE
    if is_critical:
        attack_value = get_effective_stat(attacker, atk_stat, ignore_negative=True)
        defense_value = get_effective_stat(defender, def_stat, ignore_positive=True)
    else:
        attack_value = get_effective_stat(attacker, atk_stat)
        defense_value = get_effective_stat(defender, def_stat)

    # Burn halves physical attack
    if attacker.status_effect == StatusEffect.BURN and move_category == "physical" and not is_critical:
        attack_value = max(1, attack_value // 2)

    # Base formula
    level = attacker.level
    base_damage = floor(((2 * level / 5 + 2) * move_power * attack_value / defense_value) / 50 + 2)

    # --- Modifiers ---
    modifier = 1.0

    if move_type in attacker.types:
        modifier *= STAB_MULTIPLIER

    type_eff = calculate_type_effectiveness(move_type, defender.types)
    modifier *= type_eff

    if type_eff == 0.0:
        events.append(
            TurnEvent(
                event_type="immune",
                source_creature_id=attacker.creature_id,
                target_creature_id=defender.creature_id,
                data={"reason": "type"},
            )
        )
        return 0, events

    events.extend(_get_type_effectiveness_events(type_eff, attacker, defender))

    if is_critical:
        modifier *= CRIT_MULTIPLIER
        events.append(
            TurnEvent(
                event_type="critical_hit",
                source_creature_id=attacker.creature_id,
                target_creature_id=defender.creature_id,
            )
        )

    modifier *= get_weather_type_modifier(move_type, weather)
    modifier *= get_low_hp_type_boost(attacker, move_type)
    modifier *= get_held_item_damage_modifier(attacker, move_category)

    if random_factor is None:
        random_factor = random.uniform(RANDOM_MIN, RANDOM_MAX)
    modifier *= random_factor

    damage = max(1, floor(base_damage * modifier))
    return damage, events
