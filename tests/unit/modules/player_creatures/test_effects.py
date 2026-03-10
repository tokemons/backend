import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.player_creatures import services
from src.modules.player_creatures.models import PlayerCreature

_PATCH_CREATURE_REPO = "src.modules.player_creatures.services.PlayerCreatureRepository"
_NOW = datetime.now(tz=UTC)


def _make_creature(**kwargs: object) -> PlayerCreature:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "owner_character_id": uuid.uuid4(),
        "species_id": uuid.uuid4(),
        "nickname": None,
        "gender": None,
        "is_shiny": False,
        "happiness": 70,
        "nature": "hardy",
        "level": 5,
        "experience": 0,
        "held_item_id": None,
        "ability_id": None,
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
        "current_hp": 20,
        "max_hp": 20,
        "attack": 12,
        "defense": 12,
        "special_attack": 14,
        "special_defense": 14,
        "speed": 12,
        "created_at": _NOW,
        "updated_at": _NOW,
    }
    defaults.update(kwargs)
    return PlayerCreature(**defaults)


class TestApplyItemEffect:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.creature_repo = AsyncMock()

    async def test_heal_hp(self) -> None:
        creature = _make_creature(current_hp=10, max_hp=20)
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo):
            msg = await services.apply_item_effect(self.session, creature.id, character_id, "heal_hp", 15)

        assert creature.current_hp == 20
        assert "Healed 10 HP" in msg

    async def test_heal_hp_capped_at_max(self) -> None:
        creature = _make_creature(current_hp=18, max_hp=20)
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo):
            msg = await services.apply_item_effect(self.session, creature.id, character_id, "heal_hp", 50)

        assert creature.current_hp == 20
        assert "Healed 2 HP" in msg

    async def test_heal_hp_full_hp_raises(self) -> None:
        creature = _make_creature(current_hp=20, max_hp=20)
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with (
            patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo),
            pytest.raises(AppValidationError, match="already at full HP"),
        ):
            await services.apply_item_effect(self.session, creature.id, character_id, "heal_hp", 20)

    async def test_revive(self) -> None:
        creature = _make_creature(current_hp=0, max_hp=20)
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo):
            msg = await services.apply_item_effect(self.session, creature.id, character_id, "revive", 10)

        assert creature.current_hp == 10
        assert "Revived" in msg

    async def test_revive_non_fainted_raises(self) -> None:
        creature = _make_creature(current_hp=5, max_hp=20)
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with (
            patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo),
            pytest.raises(AppValidationError, match="not fainted"),
        ):
            await services.apply_item_effect(self.session, creature.id, character_id, "revive", 10)

    async def test_boost_exp(self) -> None:
        creature = _make_creature(experience=100)
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo):
            msg = await services.apply_item_effect(self.session, creature.id, character_id, "boost_exp", 50)

        assert creature.experience == 150
        assert "Gained 50 experience" in msg

    async def test_unsupported_effect(self) -> None:
        creature = _make_creature()
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with (
            patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo),
            pytest.raises(AppValidationError, match="not yet supported"),
        ):
            await services.apply_item_effect(self.session, creature.id, character_id, "unknown_effect", 10)

    async def test_revive_capped_at_max_hp(self) -> None:
        creature = _make_creature(current_hp=0, max_hp=20)
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo):
            msg = await services.apply_item_effect(self.session, creature.id, character_id, "revive", 999)

        assert creature.current_hp == 20
        assert "Revived" in msg

    async def test_heal_exact_to_max(self) -> None:
        creature = _make_creature(current_hp=15, max_hp=20)
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo):
            msg = await services.apply_item_effect(self.session, creature.id, character_id, "heal_hp", 5)

        assert creature.current_hp == 20
        assert "Healed 5 HP" in msg

    async def test_boost_exp_from_zero(self) -> None:
        creature = _make_creature(experience=0)
        character_id = creature.owner_character_id
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo):
            msg = await services.apply_item_effect(self.session, creature.id, character_id, "boost_exp", 100)

        assert creature.experience == 100
        assert "Gained 100 experience" in msg

    async def test_creature_not_found(self) -> None:
        self.creature_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_CREATURE_REPO, return_value=self.creature_repo),
            pytest.raises(NotFoundError, match="Creature not found"),
        ):
            await services.apply_item_effect(self.session, uuid.uuid4(), uuid.uuid4(), "heal_hp", 20)
