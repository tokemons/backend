from __future__ import annotations

from src.modules.battles.engine.weather import (
    get_weather_type_modifier,
    process_weather_end_of_turn,
    tick_weather,
)
from src.modules.maps.constants import Weather
from tests.factories.battles import build_battle_session, build_creature_battle_state


class TestGetWeatherTypeModifier:
    def test_sun_boosts_fire(self) -> None:
        assert get_weather_type_modifier("fire", Weather.SUN) == 1.5

    def test_sun_weakens_water(self) -> None:
        assert get_weather_type_modifier("water", Weather.SUN) == 0.5

    def test_rain_boosts_water(self) -> None:
        assert get_weather_type_modifier("water", Weather.RAIN) == 1.5

    def test_rain_weakens_fire(self) -> None:
        assert get_weather_type_modifier("fire", Weather.RAIN) == 0.5

    def test_clear_no_modifier(self) -> None:
        assert get_weather_type_modifier("fire", Weather.CLEAR) == 1.0

    def test_unrelated_type_no_modifier(self) -> None:
        assert get_weather_type_modifier("grass", Weather.SUN) == 1.0


class TestProcessWeatherEndOfTurn:
    def test_sandstorm_damages_non_immune(self) -> None:
        creature = build_creature_battle_state(
            types=["fire"],
            current_hp=100,
            max_hp=100,
        )
        events = process_weather_end_of_turn(creature, Weather.SANDSTORM)
        assert creature.current_hp == 94  # 100 - 6 (6.25%)
        assert any(e.event_type == "weather_damage" for e in events)

    def test_sandstorm_no_damage_to_rock(self) -> None:
        creature = build_creature_battle_state(
            types=["rock"],
            current_hp=100,
            max_hp=100,
        )
        events = process_weather_end_of_turn(creature, Weather.SANDSTORM)
        assert creature.current_hp == 100
        assert events == []

    def test_sandstorm_no_damage_to_ground(self) -> None:
        creature = build_creature_battle_state(
            types=["ground"],
            current_hp=100,
            max_hp=100,
        )
        process_weather_end_of_turn(creature, Weather.SANDSTORM)
        assert creature.current_hp == 100

    def test_sandstorm_no_damage_to_steel(self) -> None:
        creature = build_creature_battle_state(
            types=["steel"],
            current_hp=100,
            max_hp=100,
        )
        process_weather_end_of_turn(creature, Weather.SANDSTORM)
        assert creature.current_hp == 100

    def test_hail_damages_non_ice(self) -> None:
        creature = build_creature_battle_state(
            types=["fire"],
            current_hp=100,
            max_hp=100,
        )
        events = process_weather_end_of_turn(creature, Weather.HAIL)
        assert creature.current_hp == 94
        assert any(e.event_type == "weather_damage" for e in events)

    def test_hail_no_damage_to_ice(self) -> None:
        creature = build_creature_battle_state(
            types=["ice"],
            current_hp=100,
            max_hp=100,
        )
        process_weather_end_of_turn(creature, Weather.HAIL)
        assert creature.current_hp == 100

    def test_weather_can_faint(self) -> None:
        creature = build_creature_battle_state(
            types=["fire"],
            current_hp=1,
            max_hp=100,
        )
        events = process_weather_end_of_turn(creature, Weather.SANDSTORM)
        assert creature.current_hp == 0
        assert creature.is_fainted is True
        assert any(e.event_type == "faint" for e in events)

    def test_no_damage_when_fainted(self) -> None:
        creature = build_creature_battle_state(
            types=["fire"],
            current_hp=0,
            max_hp=100,
            is_fainted=True,
        )
        events = process_weather_end_of_turn(creature, Weather.SANDSTORM)
        assert events == []

    def test_clear_no_damage(self) -> None:
        creature = build_creature_battle_state(
            types=["fire"],
            current_hp=100,
            max_hp=100,
        )
        events = process_weather_end_of_turn(creature, Weather.CLEAR)
        assert creature.current_hp == 100
        assert events == []


class TestTickWeather:
    def test_tick_decrements_turns(self) -> None:
        session = build_battle_session(weather=Weather.SANDSTORM, weather_turns_remaining=3)
        events = tick_weather(session)
        assert session.weather_turns_remaining == 2
        assert session.weather == Weather.SANDSTORM
        assert events == []

    def test_tick_clears_weather_at_zero(self) -> None:
        session = build_battle_session(weather=Weather.RAIN, weather_turns_remaining=1)
        events = tick_weather(session)
        assert session.weather_turns_remaining == 0
        assert session.weather == Weather.CLEAR
        assert any(e.event_type == "weather_cleared" for e in events)

    def test_tick_no_op_for_clear(self) -> None:
        session = build_battle_session(weather=Weather.CLEAR, weather_turns_remaining=0)
        events = tick_weather(session)
        assert events == []
