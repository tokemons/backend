import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.constants import TimePeriod
from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.evolution.constants import EvolutionTriggerType
from src.modules.evolution.services import (
    _check_happiness_trigger,
    _check_item_trigger,
    _check_level_trigger,
    _check_time_of_day_trigger,
    _check_trade_trigger,
    _check_trigger_eligibility,
    evolve,
    get_evolution_options,
)

_PATCH_CREATURE_REPO = "src.modules.evolution.services.PlayerCreatureRepository"
_PATCH_TRIGGER_REPO = "src.modules.evolution.services.EvolutionTriggerRepository"
_PATCH_SPECIES_REPO = "src.modules.evolution.services.CreatureSpeciesRepository"
_PATCH_ITEM_REPO = "src.modules.evolution.services.ItemTemplateRepository"
_PATCH_REMOVE_INV = "src.modules.evolution.services.remove_from_inventory"
_PATCH_CALC_STATS = "src.modules.evolution.services.calculate_all_stats"
_PATCH_TIME_PERIOD = "src.modules.evolution.services.get_current_time_period"


def _make_creature(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "owner_character_id": uuid.uuid4(),
        "species_id": uuid.uuid4(),
        "level": 16,
        "happiness": 220,
        "nature": "hardy",
        "iv_hp": 15,
        "iv_attack": 15,
        "iv_defense": 15,
        "iv_special_attack": 15,
        "iv_special_defense": 15,
        "iv_speed": 15,
        "ev_hp": 0,
        "ev_attack": 0,
        "ev_defense": 0,
        "ev_special_attack": 0,
        "ev_special_defense": 0,
        "ev_speed": 0,
        "current_hp": 40,
        "max_hp": 50,
        "attack": 30,
        "defense": 30,
        "special_attack": 35,
        "special_defense": 35,
        "speed": 30,
        "experience": 0,
        "nickname": None,
        "gender": None,
        "is_shiny": False,
        "held_item_id": None,
        "ability_id": None,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_trigger(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "from_species_id": uuid.uuid4(),
        "to_species_id": uuid.uuid4(),
        "trigger_type": EvolutionTriggerType.LEVEL,
        "trigger_value": 16,
        "trigger_item_slug": None,
        "time_period": None,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_species(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "name": "Bulbasaur",
        "slug": "bulbasaur",
        "base_hp": 45,
        "base_attack": 49,
        "base_defense": 49,
        "base_special_attack": 65,
        "base_special_defense": 65,
        "base_speed": 45,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# ── Pure function tests ──────────────────────────────────


class TestCheckLevelTrigger:
    def test_eligible(self) -> None:
        eligible, reason = _check_level_trigger(16, 16)
        assert eligible is True
        assert "16" in reason

    def test_not_eligible(self) -> None:
        eligible, reason = _check_level_trigger(15, 16)
        assert eligible is False
        assert "16" in reason


class TestCheckItemTrigger:
    def test_eligible(self) -> None:
        eligible, reason = _check_item_trigger("fire-stone", "fire-stone")
        assert eligible is True
        assert "fire-stone" in reason

    def test_not_eligible(self) -> None:
        eligible, reason = _check_item_trigger("fire-stone", None)
        assert eligible is False
        assert "fire-stone" in reason


class TestCheckTradeTrigger:
    def test_always_false(self) -> None:
        eligible, reason = _check_trade_trigger()
        assert eligible is False
        assert "trading" in reason.lower()


class TestCheckHappinessTrigger:
    def test_eligible(self) -> None:
        eligible, _reason = _check_happiness_trigger(220, 200)
        assert eligible is True

    def test_not_eligible(self) -> None:
        eligible, reason = _check_happiness_trigger(150, 200)
        assert eligible is False
        assert "200" in reason


class TestCheckTimeOfDayTrigger:
    def test_eligible(self) -> None:
        with patch(_PATCH_TIME_PERIOD, return_value=TimePeriod.NIGHT):
            eligible, _reason = _check_time_of_day_trigger(220, 200, "night")
        assert eligible is True

    def test_wrong_time(self) -> None:
        with patch(_PATCH_TIME_PERIOD, return_value=TimePeriod.DAY):
            eligible, reason = _check_time_of_day_trigger(220, 200, "night")
        assert eligible is False
        assert "night" in reason

    def test_low_happiness(self) -> None:
        eligible, reason = _check_time_of_day_trigger(100, 200, "night")
        assert eligible is False
        assert "200" in reason


# ── Service tests ────────────────────────────────────────


class TestGetEvolutionOptions:
    async def test_returns_list(self) -> None:
        session = AsyncMock()
        creature = _make_creature()
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = creature

        to_species_id = uuid.uuid4()
        trigger = _make_trigger(
            from_species_id=creature.species_id,
            to_species_id=to_species_id,
        )
        trigger_repo = AsyncMock()
        trigger_repo.get_triggers_for_species.return_value = [trigger]

        target = _make_species(id=to_species_id, name="Ivysaur")
        species_repo = AsyncMock()
        species_repo.get_by_id.return_value = target

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_TRIGGER_REPO, return_value=trigger_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
        ):
            result = await get_evolution_options(session, creature.id, creature.owner_character_id)

        assert len(result) == 1
        assert result[0].to_species_id == to_species_id
        assert result[0].to_species_name == "Ivysaur"

    async def test_creature_not_found(self) -> None:
        session = AsyncMock()
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            pytest.raises(NotFoundError, match="Creature not found"),
        ):
            await get_evolution_options(session, uuid.uuid4(), uuid.uuid4())

    async def test_no_triggers_returns_empty(self) -> None:
        session = AsyncMock()
        creature = _make_creature()
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = creature

        trigger_repo = AsyncMock()
        trigger_repo.get_triggers_for_species.return_value = []

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_TRIGGER_REPO, return_value=trigger_repo),
        ):
            result = await get_evolution_options(session, creature.id, creature.owner_character_id)

        assert result == []


class TestEvolve:
    async def test_success_level_trigger(self) -> None:
        session = AsyncMock()
        creature = _make_creature(level=16, max_hp=50, current_hp=40)
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = creature

        to_species_id = uuid.uuid4()
        trigger = _make_trigger(
            from_species_id=creature.species_id,
            to_species_id=to_species_id,
            trigger_type=EvolutionTriggerType.LEVEL,
            trigger_value=16,
        )
        trigger_repo = AsyncMock()
        trigger_repo.get_trigger.return_value = trigger

        old_species = _make_species(id=creature.species_id, name="Bulbasaur")
        new_species = _make_species(id=to_species_id, name="Ivysaur")
        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.side_effect = [old_species, new_species]

        new_stats = {
            "max_hp": 60,
            "current_hp": 60,
            "attack": 40,
            "defense": 40,
            "special_attack": 50,
            "special_defense": 50,
            "speed": 40,
        }

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_TRIGGER_REPO, return_value=trigger_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
            patch(_PATCH_CALC_STATS, return_value=new_stats),
        ):
            result = await evolve(session, creature.id, creature.owner_character_id, to_species_id)

        assert result.from_species_name == "Bulbasaur"
        assert result.to_species_name == "Ivysaur"
        session.flush.assert_awaited_once()

    async def test_success_item_trigger_consumes_item(self) -> None:
        session = AsyncMock()
        creature = _make_creature(level=10, max_hp=50, current_hp=50)
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = creature

        to_species_id = uuid.uuid4()
        trigger = _make_trigger(
            from_species_id=creature.species_id,
            to_species_id=to_species_id,
            trigger_type=EvolutionTriggerType.ITEM,
            trigger_item_slug="fire-stone",
        )
        trigger_repo = AsyncMock()
        trigger_repo.get_trigger.return_value = trigger

        old_species = _make_species(id=creature.species_id, name="Vulpix")
        new_species = _make_species(id=to_species_id, name="Ninetales")
        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.side_effect = [old_species, new_species]

        item_template = MagicMock()
        item_template.id = uuid.uuid4()
        item_repo = AsyncMock()
        item_repo.get_by_slug.return_value = item_template

        new_stats = {
            "max_hp": 70,
            "current_hp": 70,
            "attack": 50,
            "defense": 50,
            "special_attack": 60,
            "special_defense": 60,
            "speed": 50,
        }

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_TRIGGER_REPO, return_value=trigger_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
            patch(_PATCH_REMOVE_INV) as mock_remove,
            patch(_PATCH_CALC_STATS, return_value=new_stats),
        ):
            result = await evolve(
                session,
                creature.id,
                creature.owner_character_id,
                to_species_id,
                item_slug="fire-stone",
            )

        mock_remove.assert_awaited_once_with(session, creature.owner_character_id, item_template.id)
        assert result.to_species_name == "Ninetales"

    async def test_creature_not_found(self) -> None:
        session = AsyncMock()
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            pytest.raises(NotFoundError, match="Creature not found"),
        ):
            await evolve(session, uuid.uuid4(), uuid.uuid4(), uuid.uuid4())

    async def test_trigger_not_found(self) -> None:
        session = AsyncMock()
        creature = _make_creature()
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = creature

        trigger_repo = AsyncMock()
        trigger_repo.get_trigger.return_value = None

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_TRIGGER_REPO, return_value=trigger_repo),
            pytest.raises(NotFoundError, match="No evolution path"),
        ):
            await evolve(session, creature.id, creature.owner_character_id, uuid.uuid4())

    async def test_not_eligible_raises_validation(self) -> None:
        session = AsyncMock()
        creature = _make_creature(level=5)
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = creature

        trigger = _make_trigger(
            from_species_id=creature.species_id,
            trigger_type=EvolutionTriggerType.LEVEL,
            trigger_value=16,
        )
        trigger_repo = AsyncMock()
        trigger_repo.get_trigger.return_value = trigger

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_TRIGGER_REPO, return_value=trigger_repo),
            pytest.raises(AppValidationError, match="Requires level 16"),
        ):
            await evolve(session, creature.id, creature.owner_character_id, trigger.to_species_id)

    async def test_hp_percentage_preserved(self) -> None:
        session = AsyncMock()
        creature = _make_creature(level=16, max_hp=50, current_hp=25)  # 50% HP
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = creature

        to_species_id = uuid.uuid4()
        trigger = _make_trigger(
            from_species_id=creature.species_id,
            to_species_id=to_species_id,
            trigger_type=EvolutionTriggerType.LEVEL,
            trigger_value=16,
        )
        trigger_repo = AsyncMock()
        trigger_repo.get_trigger.return_value = trigger

        old_species = _make_species(id=creature.species_id)
        new_species = _make_species(id=to_species_id)
        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.side_effect = [old_species, new_species]

        new_stats = {
            "max_hp": 80,
            "current_hp": 80,
            "attack": 40,
            "defense": 40,
            "special_attack": 50,
            "special_defense": 50,
            "speed": 40,
        }

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_TRIGGER_REPO, return_value=trigger_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
            patch(_PATCH_CALC_STATS, return_value=new_stats),
        ):
            await evolve(session, creature.id, creature.owner_character_id, to_species_id)

        # 50% of 80 = 40
        assert creature.current_hp == 40
        assert creature.max_hp == 80

    async def test_stats_recalculated_with_new_species(self) -> None:
        session = AsyncMock()
        creature = _make_creature(level=16, max_hp=50, current_hp=50)
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = creature

        to_species_id = uuid.uuid4()
        trigger = _make_trigger(
            from_species_id=creature.species_id,
            to_species_id=to_species_id,
            trigger_type=EvolutionTriggerType.LEVEL,
            trigger_value=16,
        )
        trigger_repo = AsyncMock()
        trigger_repo.get_trigger.return_value = trigger

        old_species = _make_species(id=creature.species_id)
        new_species = _make_species(id=to_species_id, name="Ivysaur")
        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.side_effect = [old_species, new_species]

        new_stats = {
            "max_hp": 70,
            "current_hp": 70,
            "attack": 45,
            "defense": 45,
            "special_attack": 55,
            "special_defense": 55,
            "speed": 42,
        }

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_TRIGGER_REPO, return_value=trigger_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
            patch(_PATCH_CALC_STATS, return_value=new_stats) as mock_calc,
        ):
            await evolve(session, creature.id, creature.owner_character_id, to_species_id)

        mock_calc.assert_called_once_with(
            new_species,
            creature.level,
            creature.nature,
            {
                "iv_hp": creature.iv_hp,
                "iv_attack": creature.iv_attack,
                "iv_defense": creature.iv_defense,
                "iv_special_attack": creature.iv_special_attack,
                "iv_special_defense": creature.iv_special_defense,
                "iv_speed": creature.iv_speed,
            },
            {
                "ev_hp": creature.ev_hp,
                "ev_attack": creature.ev_attack,
                "ev_defense": creature.ev_defense,
                "ev_special_attack": creature.ev_special_attack,
                "ev_special_defense": creature.ev_special_defense,
                "ev_speed": creature.ev_speed,
            },
        )

        assert creature.attack == 45
        assert creature.defense == 45
        assert creature.special_attack == 55
        assert creature.special_defense == 55
        assert creature.speed == 42

    async def test_item_trigger_item_template_not_found(self) -> None:
        """Lines 155-156: evolve with item trigger raises NotFoundError when item template missing."""
        session = AsyncMock()
        creature = _make_creature(level=10, max_hp=50, current_hp=50)
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = creature

        to_species_id = uuid.uuid4()
        trigger = _make_trigger(
            from_species_id=creature.species_id,
            to_species_id=to_species_id,
            trigger_type=EvolutionTriggerType.ITEM,
            trigger_item_slug="fire-stone",
        )
        trigger_repo = AsyncMock()
        trigger_repo.get_trigger.return_value = trigger

        item_repo = AsyncMock()
        item_repo.get_by_slug.return_value = None  # item not found

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_TRIGGER_REPO, return_value=trigger_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
            pytest.raises(NotFoundError, match="fire-stone"),
        ):
            await evolve(
                session,
                creature.id,
                creature.owner_character_id,
                to_species_id,
                item_slug="fire-stone",
            )


class TestCheckTriggerEligibility:
    """Lines 73-78: _check_trigger_eligibility dispatches to happiness and time_of_day."""

    def test_happiness_trigger_eligible(self) -> None:
        creature = _make_creature(happiness=220)
        trigger = _make_trigger(
            trigger_type=EvolutionTriggerType.HAPPINESS,
            trigger_value=200,
        )
        eligible, reason = _check_trigger_eligibility(creature, trigger, None)
        assert eligible is True
        assert "220" in reason

    def test_happiness_trigger_not_eligible(self) -> None:
        creature = _make_creature(happiness=100)
        trigger = _make_trigger(
            trigger_type=EvolutionTriggerType.HAPPINESS,
            trigger_value=200,
        )
        eligible, reason = _check_trigger_eligibility(creature, trigger, None)
        assert eligible is False
        assert "200" in reason

    def test_time_of_day_trigger_eligible(self) -> None:
        creature = _make_creature(happiness=220)
        trigger = _make_trigger(
            trigger_type=EvolutionTriggerType.TIME_OF_DAY,
            trigger_value=200,
            time_period=TimePeriod.NIGHT,
        )
        with patch(_PATCH_TIME_PERIOD, return_value=TimePeriod.NIGHT):
            eligible, _reason = _check_trigger_eligibility(creature, trigger, None)
        assert eligible is True

    def test_trade_trigger_returns_false(self) -> None:
        """Line 74: TRADE trigger always returns (False, 'Requires trading')."""
        creature = _make_creature()
        trigger = _make_trigger(
            trigger_type=EvolutionTriggerType.TRADE,
        )
        eligible, reason = _check_trigger_eligibility(creature, trigger, None)
        assert eligible is False
        assert reason == "Requires trading"

    def test_time_of_day_trigger_wrong_period(self) -> None:
        creature = _make_creature(happiness=220)
        trigger = _make_trigger(
            trigger_type=EvolutionTriggerType.TIME_OF_DAY,
            trigger_value=200,
            time_period=TimePeriod.NIGHT,
        )
        with patch(_PATCH_TIME_PERIOD, return_value=TimePeriod.DAY):
            eligible, reason = _check_trigger_eligibility(creature, trigger, None)
        assert eligible is False
        assert "night" in reason
