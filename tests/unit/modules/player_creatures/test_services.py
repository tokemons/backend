import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.creature_species.services import StatCalculator
from src.modules.player_creatures import services
from src.modules.player_creatures.dto import (
    PartyAddDTO,
    PartySlotUpdateDTO,
    PlayerCreatureUpdateDTO,
    StarterChoiceDTO,
)
from src.modules.player_creatures.models import PartySlot, PlayerCreature, StarterSpecies
from tests.factories.player_creatures import (
    build_creature_grant_dto,
    build_creature_read_dto,
    build_party_slot_read_dto,
)

_PATCH_CREATURE = "src.modules.player_creatures.services.PlayerCreatureRepository"
_PATCH_PARTY = "src.modules.player_creatures.services.PartySlotRepository"
_PATCH_STARTER = "src.modules.player_creatures.services.StarterSpeciesRepository"
_PATCH_SPECIES = "src.modules.player_creatures.services.CreatureSpeciesRepository"
_PATCH_CHAR = "src.modules.player_creatures.services.PlayerCharacterRepository"
_PATCH_POOL = "src.modules.player_creatures.services.SpeciesAbilityPoolRepository"
_PATCH_INIT_MOVES = "src.modules.player_creatures.services._init_starter_moves"


def _make_species(**kwargs: object) -> Any:
    """Create a mock species with base stats."""

    class FakeSpecies:
        base_hp: int = 45
        base_attack: int = 49
        base_defense: int = 49
        base_special_attack: int = 65
        base_special_defense: int = 65
        base_speed: int = 45

    s = FakeSpecies()
    for k, v in kwargs.items():
        setattr(s, k, v)
    return s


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


class TestPlayerCreatureServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.creature_repo = AsyncMock()
        self.party_repo = AsyncMock()
        self.starter_repo = AsyncMock()
        self.species_repo = AsyncMock()
        self.char_repo = AsyncMock()
        self.pool_repo = AsyncMock()
        self.pool_repo.get_by_species.return_value = []  # no ability pool by default

    # ── CRUD ─────────────────────────────────────────────

    async def test_get_my_creatures(self) -> None:
        character_id = uuid.uuid4()
        items = [build_creature_read_dto(), build_creature_read_dto()]
        paginated = PaginatedResult(items=items, total=2)
        self.creature_repo.get_by_owner.return_value = paginated

        with patch(_PATCH_CREATURE, return_value=self.creature_repo):
            result = await services.get_my_creatures(self.session, character_id, limit=20, offset=0)

        assert result.total == 2
        assert len(result.items) == 2

    async def test_get_creature_by_id(self) -> None:
        character_id = uuid.uuid4()
        creature = _make_creature(owner_character_id=character_id)
        self.creature_repo.get_by_id_and_owner.return_value = creature

        with patch(_PATCH_CREATURE, return_value=self.creature_repo):
            result = await services.get_creature_by_id(self.session, creature.id, character_id)

        assert result.id == creature.id

    async def test_get_creature_not_owned(self) -> None:
        self.creature_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            pytest.raises(NotFoundError, match="Creature not found"),
        ):
            await services.get_creature_by_id(self.session, uuid.uuid4(), uuid.uuid4())

    async def test_update_creature_nickname(self) -> None:
        character_id = uuid.uuid4()
        creature = _make_creature(owner_character_id=character_id)
        self.creature_repo.get_by_id_and_owner.return_value = creature
        expected = build_creature_read_dto(id=creature.id, nickname="Sparky")
        self.creature_repo.save.return_value = expected

        data = PlayerCreatureUpdateDTO(nickname="Sparky")
        with patch(_PATCH_CREATURE, return_value=self.creature_repo):
            result = await services.update_creature(self.session, creature.id, character_id, data)

        assert result.nickname == "Sparky"

    # ── Grant ────────────────────────────────────────────

    async def test_grant_creature(self) -> None:
        species = _make_species()
        character_id = uuid.uuid4()
        species_id = uuid.uuid4()

        self.species_repo.get_by_id.return_value = species
        self.char_repo.get_by_id.return_value = AsyncMock(id=character_id)
        expected = build_creature_read_dto(owner_character_id=character_id, species_id=species_id)
        self.creature_repo.save.return_value = expected

        data = build_creature_grant_dto(
            owner_character_id=character_id,
            species_id=species_id,
            iv_hp=10,
            iv_attack=10,
            iv_defense=10,
            iv_special_attack=10,
            iv_special_defense=10,
            iv_speed=10,
        )

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_CHAR, return_value=self.char_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
        ):
            result = await services.grant_creature(self.session, data)

        assert result.owner_character_id == character_id
        self.creature_repo.save.assert_awaited_once()

    async def test_grant_creature_random_ivs(self) -> None:
        species = _make_species()
        character_id = uuid.uuid4()
        species_id = uuid.uuid4()

        self.species_repo.get_by_id.return_value = species
        self.char_repo.get_by_id.return_value = AsyncMock(id=character_id)
        expected = build_creature_read_dto(owner_character_id=character_id, species_id=species_id)
        self.creature_repo.save.return_value = expected

        data = build_creature_grant_dto(
            owner_character_id=character_id,
            species_id=species_id,
        )

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_CHAR, return_value=self.char_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
        ):
            await services.grant_creature(self.session, data)

        # Verify save was called (IVs were generated randomly)
        self.creature_repo.save.assert_awaited_once()
        saved_dto = self.creature_repo.save.call_args[0][0]
        assert 0 <= saved_dto.iv_hp <= 31
        assert 0 <= saved_dto.iv_attack <= 31

    async def test_grant_creature_invalid_species(self) -> None:
        self.species_repo.get_by_id.return_value = None

        data = build_creature_grant_dto()

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_CHAR, return_value=self.char_repo),
            pytest.raises(NotFoundError, match="Species not found"),
        ):
            await services.grant_creature(self.session, data)

    # ── Starters ─────────────────────────────────────────

    async def test_choose_starter(self) -> None:
        character_id = uuid.uuid4()
        species_id = uuid.uuid4()
        species = _make_species()

        self.creature_repo.get_by_owner.return_value = PaginatedResult(items=[], total=0)
        self.starter_repo.get_by_species_id.return_value = StarterSpecies(
            species_id=species_id,
            display_order=0,
            is_active=True,
        )
        self.species_repo.get_by_id_or_raise.return_value = species
        expected = build_creature_read_dto(
            owner_character_id=character_id,
            species_id=species_id,
            level=5,
        )
        self.creature_repo.save.return_value = expected
        self.party_repo.save.return_value = build_party_slot_read_dto()

        data = StarterChoiceDTO(species_id=species_id)

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_STARTER, return_value=self.starter_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
            patch(_PATCH_INIT_MOVES, return_value=None) as mock_init,
        ):
            result = await services.choose_starter(self.session, character_id, data)

        assert result.level == 5
        self.party_repo.save.assert_awaited_once()
        mock_init.assert_awaited_once()

    async def test_choose_starter_already_has_creatures(self) -> None:
        character_id = uuid.uuid4()
        self.creature_repo.get_by_owner.return_value = PaginatedResult(
            items=[build_creature_read_dto()],
            total=1,
        )

        data = StarterChoiceDTO(species_id=uuid.uuid4())

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            pytest.raises(ConflictError, match="already has creatures"),
        ):
            await services.choose_starter(self.session, character_id, data)

    async def test_choose_starter_invalid_species(self) -> None:
        character_id = uuid.uuid4()
        self.creature_repo.get_by_owner.return_value = PaginatedResult(items=[], total=0)
        self.starter_repo.get_by_species_id.return_value = None

        data = StarterChoiceDTO(species_id=uuid.uuid4())

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_STARTER, return_value=self.starter_repo),
            pytest.raises(AppValidationError, match="Invalid starter"),
        ):
            await services.choose_starter(self.session, character_id, data)

    # ── Party ────────────────────────────────────────────

    async def test_add_to_party(self) -> None:
        character_id = uuid.uuid4()
        creature_id = uuid.uuid4()
        creature = _make_creature(id=creature_id, owner_character_id=character_id)

        self.creature_repo.get_by_id_and_owner.return_value = creature
        self.party_repo.count_party.return_value = 0
        self.party_repo.get_by_creature.return_value = None
        self.party_repo.get_by_slot.return_value = None
        expected = build_party_slot_read_dto(character_id=character_id, creature_id=creature_id, slot=0)
        self.party_repo.save.return_value = expected

        data = PartyAddDTO(creature_id=creature_id, slot=0)

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
        ):
            result = await services.add_to_party(self.session, character_id, data)

        assert result.creature_id == creature_id
        assert result.slot == 0

    async def test_add_to_party_full(self) -> None:
        character_id = uuid.uuid4()
        creature_id = uuid.uuid4()

        self.creature_repo.get_by_id_and_owner.return_value = _make_creature(
            id=creature_id,
            owner_character_id=character_id,
        )
        self.party_repo.count_party.return_value = 6

        data = PartyAddDTO(creature_id=creature_id, slot=0)

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
            pytest.raises(AppValidationError, match="Party is full"),
        ):
            await services.add_to_party(self.session, character_id, data)

    async def test_add_duplicate_creature(self) -> None:
        character_id = uuid.uuid4()
        creature_id = uuid.uuid4()

        self.creature_repo.get_by_id_and_owner.return_value = _make_creature(
            id=creature_id,
            owner_character_id=character_id,
        )
        self.party_repo.count_party.return_value = 1
        self.party_repo.get_by_creature.return_value = PartySlot(
            character_id=character_id,
            creature_id=creature_id,
            slot=0,
        )

        data = PartyAddDTO(creature_id=creature_id, slot=1)

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
            pytest.raises(ConflictError, match="already in party"),
        ):
            await services.add_to_party(self.session, character_id, data)

    async def test_reorder_party(self) -> None:
        character_id = uuid.uuid4()
        creature1 = uuid.uuid4()
        creature2 = uuid.uuid4()

        self.creature_repo.get_by_id_and_owner.return_value = _make_creature(owner_character_id=character_id)
        self.party_repo.delete_all_for_character.return_value = None
        self.party_repo.save.return_value = build_party_slot_read_dto()
        expected_party = [
            build_party_slot_read_dto(creature_id=creature2, slot=0),
            build_party_slot_read_dto(creature_id=creature1, slot=1),
        ]
        self.party_repo.get_party.return_value = expected_party

        slots = [
            PartySlotUpdateDTO(creature_id=creature2, slot=0),
            PartySlotUpdateDTO(creature_id=creature1, slot=1),
        ]

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
        ):
            result = await services.reorder_party(self.session, character_id, slots)

        assert len(result) == 2
        self.party_repo.delete_all_for_character.assert_awaited_once_with(character_id)

    async def test_remove_from_party(self) -> None:
        character_id = uuid.uuid4()
        slot_instance = PartySlot(character_id=character_id, creature_id=uuid.uuid4(), slot=0)
        self.party_repo.get_by_slot.return_value = slot_instance

        with patch(_PATCH_PARTY, return_value=self.party_repo):
            await services.remove_from_party(self.session, character_id, 0)

        self.party_repo.delete.assert_awaited_once_with(slot_instance)

    # ── Grant (additional) ────────────────────────────────

    async def test_grant_creature_character_not_found(self) -> None:
        species = _make_species()
        self.species_repo.get_by_id.return_value = species
        self.char_repo.get_by_id.return_value = None

        data = build_creature_grant_dto()

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_CHAR, return_value=self.char_repo),
            pytest.raises(NotFoundError, match="Character not found"),
        ):
            await services.grant_creature(self.session, data)

    # ── Party (additional) ───────────────────────────────

    async def test_reorder_party_duplicate_creatures(self) -> None:
        character_id = uuid.uuid4()
        creature_id = uuid.uuid4()

        slots = [
            PartySlotUpdateDTO(creature_id=creature_id, slot=0),
            PartySlotUpdateDTO(creature_id=creature_id, slot=1),
        ]

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
            pytest.raises(AppValidationError, match="Duplicate creatures"),
        ):
            await services.reorder_party(self.session, character_id, slots)

    async def test_reorder_party_duplicate_slots(self) -> None:
        character_id = uuid.uuid4()

        slots = [
            PartySlotUpdateDTO(creature_id=uuid.uuid4(), slot=0),
            PartySlotUpdateDTO(creature_id=uuid.uuid4(), slot=0),
        ]

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
            pytest.raises(AppValidationError, match="Duplicate slot"),
        ):
            await services.reorder_party(self.session, character_id, slots)

    async def test_add_to_party_slot_occupied(self) -> None:
        character_id = uuid.uuid4()
        creature_id = uuid.uuid4()

        self.creature_repo.get_by_id_and_owner.return_value = _make_creature(
            id=creature_id,
            owner_character_id=character_id,
        )
        self.party_repo.count_party.return_value = 1
        self.party_repo.get_by_creature.return_value = None
        self.party_repo.get_by_slot.return_value = PartySlot(
            character_id=character_id,
            creature_id=uuid.uuid4(),
            slot=0,
        )

        data = PartyAddDTO(creature_id=creature_id, slot=0)

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
            pytest.raises(ConflictError, match="Slot already occupied"),
        ):
            await services.add_to_party(self.session, character_id, data)

    async def test_add_to_party_creature_not_found(self) -> None:
        character_id = uuid.uuid4()
        self.creature_repo.get_by_id_and_owner.return_value = None

        data = PartyAddDTO(creature_id=uuid.uuid4(), slot=0)

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
            pytest.raises(NotFoundError, match="Creature not found"),
        ):
            await services.add_to_party(self.session, character_id, data)

    async def test_remove_from_party_not_found(self) -> None:
        character_id = uuid.uuid4()
        self.party_repo.get_by_slot.return_value = None

        with (
            patch(_PATCH_PARTY, return_value=self.party_repo),
            pytest.raises(NotFoundError, match="Party slot not found"),
        ):
            await services.remove_from_party(self.session, character_id, 3)

    # ── Starters (additional) ────────────────────────────

    async def test_choose_starter_inactive(self) -> None:
        character_id = uuid.uuid4()
        species_id = uuid.uuid4()
        self.creature_repo.get_by_owner.return_value = PaginatedResult(items=[], total=0)
        self.starter_repo.get_by_species_id.return_value = StarterSpecies(
            species_id=species_id,
            display_order=0,
            is_active=False,
        )

        data = StarterChoiceDTO(species_id=species_id)

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_STARTER, return_value=self.starter_repo),
            pytest.raises(AppValidationError, match="Invalid starter"),
        ):
            await services.choose_starter(self.session, character_id, data)

    # ── Hidden ability blocked ────────────────────────────

    async def test_hidden_ability_blocked_when_allow_hidden_false(self) -> None:
        """BR-ABL-006: hidden ability rejected when allow_hidden=False."""
        from src.modules.creature_species.dto import SpeciesAbilityPoolReadDTO

        species_id = uuid.uuid4()
        hidden_ability_id = uuid.uuid4()
        primary_ability_id = uuid.uuid4()

        pool_entries = [
            SpeciesAbilityPoolReadDTO(
                id=uuid.uuid4(),
                species_id=species_id,
                ability_id=primary_ability_id,
                slot=0,
                is_hidden=False,
            ),
            SpeciesAbilityPoolReadDTO(
                id=uuid.uuid4(),
                species_id=species_id,
                ability_id=hidden_ability_id,
                slot=2,
                is_hidden=True,
            ),
        ]
        self.pool_repo.get_by_species.return_value = pool_entries

        with (
            patch(_PATCH_POOL, return_value=self.pool_repo),
            pytest.raises(AppValidationError, match="Hidden ability not allowed"),
        ):
            await services._validate_ability_for_species(
                self.session,
                species_id,
                hidden_ability_id,
                allow_hidden=False,
            )

    # ── Update creature not found ────────────────────────

    async def test_update_creature_not_found(self) -> None:
        """update_creature raises NotFoundError when creature does not exist."""
        self.creature_repo.get_by_id_and_owner.return_value = None

        data = PlayerCreatureUpdateDTO(nickname="Ghost")

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            pytest.raises(NotFoundError, match="Creature not found"),
        ):
            await services.update_creature(self.session, uuid.uuid4(), uuid.uuid4(), data)

    # ── Stat Calculation ─────────────────────────────────

    def test_stat_calculation(self) -> None:
        species = _make_species(base_hp=45, base_attack=49)
        ivs = {
            "iv_hp": 0,
            "iv_attack": 0,
            "iv_defense": 0,
            "iv_special_attack": 0,
            "iv_special_defense": 0,
            "iv_speed": 0,
        }
        evs = {
            "ev_hp": 0,
            "ev_attack": 0,
            "ev_defense": 0,
            "ev_special_attack": 0,
            "ev_special_defense": 0,
            "ev_speed": 0,
        }
        stats = services.calculate_all_stats(species, level=5, nature="hardy", ivs=ivs, evs=evs)

        expected_hp = StatCalculator.calculate_max_hp(45, 0, 0, 5)
        expected_attack = StatCalculator.calculate_stat(49, 0, 0, 5, 1.0)

        assert stats["max_hp"] == expected_hp
        assert stats["current_hp"] == expected_hp
        assert stats["attack"] == expected_attack

    # ── Ability Validation (direct) ──────────────────────

    async def test_ability_not_in_pool_raises(self) -> None:
        species_id = uuid.uuid4()
        ability_id = uuid.uuid4()
        pool_ability_id = uuid.uuid4()

        from src.modules.creature_species.dto import SpeciesAbilityPoolReadDTO

        pool_entry = SpeciesAbilityPoolReadDTO(
            id=uuid.uuid4(),
            species_id=species_id,
            ability_id=pool_ability_id,
            slot=0,
            is_hidden=False,
        )
        self.pool_repo.get_by_species.return_value = [pool_entry]

        with (
            patch(_PATCH_POOL, return_value=self.pool_repo),
            pytest.raises(AppValidationError, match="not available"),
        ):
            await services._validate_ability_for_species(
                self.session,
                species_id,
                ability_id,
                allow_hidden=True,
            )

    # ── Item Effects (direct helpers) ────────────────────

    async def test_heal_restores_to_max(self) -> None:
        creature = _make_creature(current_hp=5, max_hp=30)
        msg = await services._apply_heal_hp(creature, 100)
        assert creature.current_hp == 30
        assert "Healed 25 HP" in msg

    async def test_heal_not_found(self) -> None:
        self.creature_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            pytest.raises(NotFoundError, match="Creature not found"),
        ):
            await services.apply_item_effect(
                self.session,
                uuid.uuid4(),
                uuid.uuid4(),
                "heal_hp",
                20,
            )

    async def test_revive_fainted(self) -> None:
        creature = _make_creature(current_hp=0, max_hp=40)
        msg = await services._apply_revive(creature, 15)
        assert creature.current_hp == 15
        assert "Revived" in msg

    async def test_revive_not_fainted_raises(self) -> None:
        creature = _make_creature(current_hp=10, max_hp=40)
        with pytest.raises(AppValidationError, match="not fainted"):
            await services._apply_revive(creature, 15)

    # ── grant_creature (lines 142-146: ability validation) ──

    async def test_grant_creature_with_ability_id(self) -> None:
        """Lines 142-146: grant creature with specific ability_id validates against pool."""
        from src.modules.creature_species.dto import SpeciesAbilityPoolReadDTO

        species = _make_species()
        character_id = uuid.uuid4()
        species_id = uuid.uuid4()
        ability_id = uuid.uuid4()

        # Pool has this ability
        pool_entry = SpeciesAbilityPoolReadDTO(
            id=uuid.uuid4(),
            species_id=species_id,
            ability_id=ability_id,
            slot=0,
            is_hidden=False,
        )
        self.pool_repo.get_by_species.return_value = [pool_entry]
        self.species_repo.get_by_id.return_value = species
        self.char_repo.get_by_id.return_value = AsyncMock(id=character_id)
        expected = build_creature_read_dto(
            owner_character_id=character_id,
            species_id=species_id,
            ability_id=ability_id,
        )
        self.creature_repo.save.return_value = expected

        data = build_creature_grant_dto(
            owner_character_id=character_id,
            species_id=species_id,
            ability_id=ability_id,
        )

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_CHAR, return_value=self.char_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
        ):
            result = await services.grant_creature(self.session, data)

        assert result.ability_id == ability_id

    # ── reorder_party creature not found (lines 466-468) ──

    async def test_reorder_party_creature_not_found(self) -> None:
        """Lines 464-468: creature not found during reorder raises NotFoundError."""
        character_id = uuid.uuid4()

        self.creature_repo.get_by_id_and_owner.return_value = None

        slots = [
            PartySlotUpdateDTO(creature_id=uuid.uuid4(), slot=0),
        ]

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
            pytest.raises(NotFoundError, match="Creature not found"),
        ):
            await services.reorder_party(self.session, character_id, slots)

    # ── get_party (lines 407-408) ──

    async def test_get_party(self) -> None:
        """Lines 407-408: delegates to party repo."""
        character_id = uuid.uuid4()
        expected = [build_party_slot_read_dto(), build_party_slot_read_dto()]
        self.party_repo.get_party.return_value = expected

        with patch(_PATCH_PARTY, return_value=self.party_repo):
            result = await services.get_party(self.session, character_id)

        assert len(result) == 2
        self.party_repo.get_party.assert_awaited_once_with(character_id)

    # ── _validate_ownership (lines 508-509) ──

    async def test_validate_ownership_not_found(self) -> None:
        """Lines 507-509: creature not found raises NotFoundError."""
        self.creature_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            pytest.raises(NotFoundError, match="Creature not found"),
        ):
            await services._validate_ownership(self.session, uuid.uuid4(), uuid.uuid4())

    # ── get_creature_moves (lines 517-519) ──

    async def test_get_creature_moves(self) -> None:
        """Lines 516-519: validates ownership then returns moves."""
        creature_id = uuid.uuid4()
        character_id = uuid.uuid4()

        self.creature_repo.get_by_id_and_owner.return_value = _make_creature(
            id=creature_id,
            owner_character_id=character_id,
        )

        from src.modules.player_creatures.dto import CreatureMoveReadDTO

        _PATCH_CMOVE = "src.modules.player_creatures.services.CreatureMoveRepository"
        cmove_repo = AsyncMock()
        expected_moves = [
            CreatureMoveReadDTO(
                id=uuid.uuid4(),
                creature_id=creature_id,
                move_id=uuid.uuid4(),
                slot=0,
                current_pp=10,
                max_pp=10,
            ),
        ]
        cmove_repo.get_by_creature.return_value = expected_moves

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_CMOVE, return_value=cmove_repo),
        ):
            result = await services.get_creature_moves(self.session, creature_id, character_id)

        assert len(result) == 1
        assert result[0].creature_id == creature_id

    # ── unlock_moves_for_level no entries (line 621) ──

    async def test_unlock_moves_for_level_no_entries_returns_early(self) -> None:
        """Line 620-621: no learnset entries returns early."""
        _PATCH_LEARNSET = "src.modules.player_creatures.services.SpeciesLearnsetRepository"
        _PATCH_CUNLOCK = "src.modules.player_creatures.services.CreatureUnlockedMoveRepository"

        learnset_repo = AsyncMock()
        learnset_repo.get_by_species_for_level.return_value = []

        cunlock_repo = AsyncMock()

        with (
            patch(_PATCH_LEARNSET, return_value=learnset_repo),
            patch(_PATCH_CUNLOCK, return_value=cunlock_repo),
        ):
            await services.unlock_moves_for_level(self.session, uuid.uuid4(), uuid.uuid4(), 10)

        cunlock_repo.get_unlocked_move_ids.assert_not_awaited()

    # ── apply_item_effect unsupported effect (line 681-683) ──

    async def test_apply_item_effect_unsupported_type(self) -> None:
        """Lines 681-683: unsupported effect type raises ValidationError."""
        with pytest.raises(AppValidationError, match="not yet supported"):
            await services.apply_item_effect(
                self.session,
                uuid.uuid4(),
                uuid.uuid4(),
                "unknown_effect",
                10,
            )

    # ── heal already full HP ──

    async def test_heal_already_full_raises(self) -> None:
        creature = _make_creature(current_hp=20, max_hp=20)
        with pytest.raises(AppValidationError, match="already at full HP"):
            await services._apply_heal_hp(creature, 10)

    # ── boost_exp ──

    async def test_boost_exp(self) -> None:
        creature = _make_creature(experience=100)
        msg = await services._apply_boost_exp(creature, 50)
        assert creature.experience == 150
        assert "50 experience" in msg

    # ── revive caps at max_hp ──

    async def test_revive_caps_at_max_hp(self) -> None:
        creature = _make_creature(current_hp=0, max_hp=20)
        msg = await services._apply_revive(creature, 100)
        assert creature.current_hp == 20
        assert "Revived" in msg

    # ── get_starters ──

    async def test_get_starters(self) -> None:
        """Lines 279-280: delegates to starter repo."""
        from tests.factories.player_creatures import build_starter_info_dto

        expected = [build_starter_info_dto()]
        self.starter_repo.get_active_starters.return_value = expected

        with patch(_PATCH_STARTER, return_value=self.starter_repo):
            result = await services.get_starters(self.session)

        assert len(result) == 1
        self.starter_repo.get_active_starters.assert_awaited_once()
