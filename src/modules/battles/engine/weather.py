from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.maps.constants import Weather

if TYPE_CHECKING:
    from src.modules.battles.engine.state import BattleSession, CreatureBattleState, TurnEvent

WEATHER_DAMAGE_FRACTION = 0.0625  # 6.25% max HP
SANDSTORM_IMMUNE_TYPES = {"rock", "ground", "steel"}
HAIL_IMMUNE_TYPES = {"ice"}


def get_weather_type_modifier(move_type: str, weather: Weather) -> float:
    if weather == Weather.SUN:
        if move_type == "fire":
            return 1.5
        if move_type == "water":
            return 0.5
    elif weather == Weather.RAIN:
        if move_type == "water":
            return 1.5
        if move_type == "fire":
            return 0.5
    return 1.0


def process_weather_end_of_turn(
    creature: CreatureBattleState,
    weather: Weather,
) -> list[TurnEvent]:
    from src.modules.battles.engine.state import TurnEvent

    events: list[TurnEvent] = []

    if creature.is_fainted:
        return events

    creature_types = set(creature.types)

    should_damage = (weather == Weather.SANDSTORM and not creature_types & SANDSTORM_IMMUNE_TYPES) or (
        weather == Weather.HAIL and not creature_types & HAIL_IMMUNE_TYPES
    )

    if should_damage:
        damage = max(1, int(creature.max_hp * WEATHER_DAMAGE_FRACTION))
        creature.current_hp = max(0, creature.current_hp - damage)
        events.append(
            TurnEvent(
                event_type="weather_damage",
                target_creature_id=creature.creature_id,
                data={"weather": weather.value, "damage": damage, "remaining_hp": creature.current_hp},
            )
        )
        if creature.current_hp == 0:
            creature.is_fainted = True
            events.append(
                TurnEvent(
                    event_type="faint",
                    target_creature_id=creature.creature_id,
                    data={"cause": "weather"},
                )
            )

    return events


def tick_weather(session: BattleSession) -> list[TurnEvent]:
    from src.modules.battles.engine.state import TurnEvent

    events: list[TurnEvent] = []

    if session.weather == Weather.CLEAR or session.weather_turns_remaining <= 0:
        return events

    session.weather_turns_remaining -= 1
    if session.weather_turns_remaining == 0:
        events.append(
            TurnEvent(
                event_type="weather_cleared",
                data={"weather": session.weather.value},
            )
        )
        session.weather = Weather.CLEAR

    return events
