from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import NotFoundError
from src.modules.battles.services.creature_loader import (
    load_player_creature_state,
    load_wild_creature_state,
)

_PATCH_CBS = "src.modules.battles.services.creature_loader.CreatureBattleState"


def _make_scalar_result(value: object) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _build_player_creature(
    *,
    ability: MagicMock | None = None,
    held_item: MagicMock | None = None,
) -> MagicMock:
    creature = MagicMock()
    creature.id = uuid.uuid4()
    creature.species_id = uuid.uuid4()
    creature.owner_character_id = uuid.uuid4()
    creature.level = 25
    creature.current_hp = 80
    creature.max_hp = 100
    creature.attack = 55
    creature.defense = 40
    creature.special_attack = 65
    creature.special_defense = 50
    creature.speed = 70

    species = MagicMock()
    species.primary_type.value = "fire"
    species.secondary_type = MagicMock()
    species.secondary_type.value = "flying"
    creature.species = species

    creature.ability = ability
    creature.held_item = held_item
    return creature


def _build_wild_creature() -> MagicMock:
    creature = MagicMock()
    creature.id = uuid.uuid4()
    creature.species_id = uuid.uuid4()
    creature.level = 10
    creature.current_hp = 35
    creature.max_hp = 35
    creature.attack = 30
    creature.defense = 25
    creature.special_attack = 20
    creature.special_defense = 25
    creature.speed = 40

    species = MagicMock()
    species.primary_type.value = "water"
    species.secondary_type = None
    creature.creature_species = species
    return creature


class TestLoadPlayerCreatureState:
    async def test_success_with_ability_and_item(self) -> None:
        ability = MagicMock()
        ability.slug = "blaze"
        ability.effect_type = "stat_boost"
        ability.effect_metadata = {"stat": "attack", "multiplier": 1.5}

        held_item = MagicMock()
        held_item.slug = "charcoal"

        creature = _build_player_creature(ability=ability, held_item=held_item)
        session = AsyncMock()
        session.execute.return_value = _make_scalar_result(creature)

        sentinel = MagicMock()
        with patch(_PATCH_CBS, return_value=sentinel) as mock_cbs:
            result = await load_player_creature_state(session, creature.id)

        assert result is sentinel
        mock_cbs.assert_called_once_with(
            creature_id=creature.id,
            species_id=creature.species_id,
            owner_character_id=creature.owner_character_id,
            level=creature.level,
            current_hp=creature.current_hp,
            max_hp=creature.max_hp,
            base_stats={
                "attack": creature.attack,
                "defense": creature.defense,
                "special_attack": creature.special_attack,
                "special_defense": creature.special_defense,
                "speed": creature.speed,
            },
            types=["fire", "flying"],
            ability_slug="blaze",
            ability_effect_type="stat_boost",
            ability_effect_metadata={"stat": "attack", "multiplier": 1.5},
            held_item_slug="charcoal",
        )

    async def test_success_no_ability_no_item(self) -> None:
        creature = _build_player_creature(ability=None, held_item=None)
        session = AsyncMock()
        session.execute.return_value = _make_scalar_result(creature)

        sentinel = MagicMock()
        with patch(_PATCH_CBS, return_value=sentinel) as mock_cbs:
            result = await load_player_creature_state(session, creature.id)

        assert result is sentinel
        mock_cbs.assert_called_once_with(
            creature_id=creature.id,
            species_id=creature.species_id,
            owner_character_id=creature.owner_character_id,
            level=creature.level,
            current_hp=creature.current_hp,
            max_hp=creature.max_hp,
            base_stats={
                "attack": creature.attack,
                "defense": creature.defense,
                "special_attack": creature.special_attack,
                "special_defense": creature.special_defense,
                "speed": creature.speed,
            },
            types=["fire", "flying"],
            ability_slug=None,
            ability_effect_type=None,
            ability_effect_metadata=None,
            held_item_slug=None,
        )

    async def test_not_found_raises(self) -> None:
        session = AsyncMock()
        session.execute.return_value = _make_scalar_result(None)

        creature_id = uuid.uuid4()
        with pytest.raises(NotFoundError):
            await load_player_creature_state(session, creature_id)


class TestLoadWildCreatureState:
    async def test_success(self) -> None:
        creature = _build_wild_creature()
        session = AsyncMock()
        session.execute.return_value = _make_scalar_result(creature)

        sentinel = MagicMock()
        with patch(_PATCH_CBS, return_value=sentinel) as mock_cbs:
            result = await load_wild_creature_state(session, creature.id)

        assert result is sentinel
        mock_cbs.assert_called_once_with(
            creature_id=creature.id,
            species_id=creature.species_id,
            owner_character_id=uuid.UUID(int=0),
            level=creature.level,
            current_hp=creature.current_hp,
            max_hp=creature.max_hp,
            base_stats={
                "attack": creature.attack,
                "defense": creature.defense,
                "special_attack": creature.special_attack,
                "special_defense": creature.special_defense,
                "speed": creature.speed,
            },
            types=["water"],
        )

    async def test_not_found_raises(self) -> None:
        session = AsyncMock()
        session.execute.return_value = _make_scalar_result(None)

        creature_id = uuid.uuid4()
        with pytest.raises(NotFoundError):
            await load_wild_creature_state(session, creature_id)

    async def test_wild_creature_with_secondary_type(self) -> None:
        """Wild creature with secondary type includes both types."""
        creature = MagicMock()
        creature.id = uuid.uuid4()
        creature.species_id = uuid.uuid4()
        creature.level = 15
        creature.current_hp = 50
        creature.max_hp = 50
        creature.attack = 40
        creature.defense = 35
        creature.special_attack = 30
        creature.special_defense = 35
        creature.speed = 45

        species = MagicMock()
        species.primary_type.value = "water"
        species.secondary_type = MagicMock()
        species.secondary_type.value = "ice"
        creature.creature_species = species

        session = AsyncMock()
        session.execute.return_value = _make_scalar_result(creature)

        sentinel = MagicMock()
        with patch(_PATCH_CBS, return_value=sentinel) as mock_cbs:
            result = await load_wild_creature_state(session, creature.id)

        assert result is sentinel
        mock_cbs.assert_called_once_with(
            creature_id=creature.id,
            species_id=creature.species_id,
            owner_character_id=uuid.UUID(int=0),
            level=creature.level,
            current_hp=creature.current_hp,
            max_hp=creature.max_hp,
            base_stats={
                "attack": creature.attack,
                "defense": creature.defense,
                "special_attack": creature.special_attack,
                "special_defense": creature.special_defense,
                "speed": creature.speed,
            },
            types=["water", "ice"],
        )
