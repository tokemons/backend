from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.creature_species.constants import AbilityEffectType

if TYPE_CHECKING:
    from src.modules.battles.engine.state import CreatureBattleState, TurnEvent

LOW_HP_THRESHOLD = 0.33
LOW_HP_BOOST = 1.5

# Ability slug → boosted type
LOW_HP_TYPE_ABILITIES: dict[str, str] = {
    "blaze": "fire",
    "torrent": "water",
    "overgrow": "grass",
    "swarm": "bug",
}

# Ability slug → immune type
TYPE_IMMUNITY_ABILITIES: dict[str, str] = {
    "levitate": "ground",
    "volt-absorb": "electric",
    "water-absorb": "water",
    "flash-fire": "fire",
}

# Ability slug → weather that grants 2x speed
WEATHER_SPEED_ABILITIES: dict[str, str] = {
    "swift-swim": "rain",
    "chlorophyll": "sun",
    "sand-rush": "sandstorm",
    "slush-rush": "hail",
}


def apply_on_entry_ability(
    entering: CreatureBattleState,
    opponent: CreatureBattleState,
) -> list[TurnEvent]:
    """Apply on-entry abilities like Intimidate."""
    from src.modules.battles.engine.state import TurnEvent

    events: list[TurnEvent] = []

    if entering.ability_effect_type != AbilityEffectType.ON_ENTRY_STAT_CHANGE:
        return events

    # Intimidate: -1 attack to opponent
    if entering.ability_slug == "intimidate":
        old_stage = opponent.stat_stages.get("attack", 0)
        new_stage = max(-6, old_stage - 1)
        opponent.stat_stages["attack"] = new_stage
        events.append(
            TurnEvent(
                event_type="stat_change",
                source_creature_id=entering.creature_id,
                target_creature_id=opponent.creature_id,
                data={
                    "ability": "intimidate",
                    "stat": "attack",
                    "stages": -1,
                    "new_stage": new_stage,
                },
            )
        )

    return events


def check_type_immunity(defender: CreatureBattleState, move_type: str) -> bool:
    """Check if defender's ability grants immunity to the move type."""
    if defender.ability_effect_type != AbilityEffectType.TYPE_IMMUNITY:
        return False
    if defender.ability_slug is None:
        return False
    immune_type = TYPE_IMMUNITY_ABILITIES.get(defender.ability_slug)
    return immune_type == move_type


def get_low_hp_type_boost(attacker: CreatureBattleState, move_type: str) -> float:
    """Blaze/Torrent/Overgrow: 1.5x at <=33% HP."""
    if attacker.ability_effect_type != AbilityEffectType.LOW_HP_TYPE_BOOST:
        return 1.0
    if attacker.ability_slug is None:
        return 1.0

    boosted_type = LOW_HP_TYPE_ABILITIES.get(attacker.ability_slug)
    if boosted_type != move_type:
        return 1.0

    hp_ratio = attacker.current_hp / attacker.max_hp if attacker.max_hp > 0 else 1.0
    if hp_ratio <= LOW_HP_THRESHOLD:
        return LOW_HP_BOOST
    return 1.0


def get_weather_speed_multiplier(creature: CreatureBattleState, weather: str) -> float:
    """Swift Swim/Chlorophyll/etc.: 2x speed in matching weather."""
    if creature.ability_effect_type != AbilityEffectType.WEATHER_SPEED_BOOST:
        return 1.0
    if creature.ability_slug is None:
        return 1.0

    required_weather = WEATHER_SPEED_ABILITIES.get(creature.ability_slug)
    if required_weather == weather:
        return 2.0
    return 1.0
