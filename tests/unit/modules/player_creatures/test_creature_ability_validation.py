import uuid
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.creature_species.dto import SpeciesAbilityPoolReadDTO
from src.modules.player_creatures import services
from src.modules.player_creatures.dto import StarterChoiceDTO
from src.modules.player_creatures.models import StarterSpecies
from tests.factories.player_creatures import (
    build_creature_grant_dto,
    build_creature_read_dto,
    build_party_slot_read_dto,
)

_PATCH_CREATURE = "src.modules.player_creatures.services.PlayerCreatureRepository"
_PATCH_SPECIES = "src.modules.player_creatures.services.CreatureSpeciesRepository"
_PATCH_CHAR = "src.modules.player_creatures.services.PlayerCharacterRepository"
_PATCH_POOL = "src.modules.player_creatures.services.SpeciesAbilityPoolRepository"
_PATCH_STARTER = "src.modules.player_creatures.services.StarterSpeciesRepository"
_PATCH_PARTY = "src.modules.player_creatures.services.PartySlotRepository"
_PATCH_INIT_MOVES = "src.modules.player_creatures.services._init_starter_moves"


def _make_species(**kwargs: object) -> object:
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


def _make_pool_entry(
    species_id: uuid.UUID,
    ability_id: uuid.UUID,
    slot: int,
    is_hidden: bool = False,
) -> SpeciesAbilityPoolReadDTO:
    return SpeciesAbilityPoolReadDTO(
        id=uuid.uuid4(),
        species_id=species_id,
        ability_id=ability_id,
        slot=slot,
        is_hidden=is_hidden,
    )


class TestCreatureAbilityValidation:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.creature_repo = AsyncMock()
        self.species_repo = AsyncMock()
        self.char_repo = AsyncMock()
        self.pool_repo = AsyncMock()
        self.starter_repo = AsyncMock()
        self.party_repo = AsyncMock()

    async def test_grant_creature_validates_ability_against_pool(self) -> None:
        """BR-ABL-005: ability_id must be in species pool."""
        species_id = uuid.uuid4()
        character_id = uuid.uuid4()
        ability_id = uuid.uuid4()
        wrong_ability_id = uuid.uuid4()

        species = _make_species()
        self.species_repo.get_by_id.return_value = species
        self.char_repo.get_by_id.return_value = AsyncMock(id=character_id)

        # Pool has ability_id in slot 0
        self.pool_repo.get_by_species.return_value = [
            _make_pool_entry(species_id, ability_id, slot=0),
        ]

        data = build_creature_grant_dto(
            owner_character_id=character_id,
            species_id=species_id,
            ability_id=wrong_ability_id,  # not in pool
        )

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_CHAR, return_value=self.char_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
            pytest.raises(AppValidationError, match="not available"),
        ):
            await services.grant_creature(self.session, data)

    async def test_grant_creature_auto_assigns_primary_ability(self) -> None:
        """BR-ABL-005: ability_id=None → auto-assign slot 0."""
        species_id = uuid.uuid4()
        character_id = uuid.uuid4()
        primary_ability_id = uuid.uuid4()

        species = _make_species()
        self.species_repo.get_by_id.return_value = species
        self.char_repo.get_by_id.return_value = AsyncMock(id=character_id)

        self.pool_repo.get_by_species.return_value = [
            _make_pool_entry(species_id, primary_ability_id, slot=0),
        ]

        expected = build_creature_read_dto(
            owner_character_id=character_id,
            species_id=species_id,
            ability_id=primary_ability_id,
        )
        self.creature_repo.save.return_value = expected

        data = build_creature_grant_dto(
            owner_character_id=character_id,
            species_id=species_id,
            ability_id=None,
        )

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_CHAR, return_value=self.char_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
        ):
            await services.grant_creature(self.session, data)

        # Verify save was called with the primary ability_id
        saved_dto = self.creature_repo.save.call_args[0][0]
        assert saved_dto.ability_id == primary_ability_id

    async def test_grant_creature_rejects_if_no_slot0(self) -> None:
        """BR-ABL-003: species has pool but no slot 0 → error."""
        species_id = uuid.uuid4()
        character_id = uuid.uuid4()

        species = _make_species()
        self.species_repo.get_by_id.return_value = species
        self.char_repo.get_by_id.return_value = AsyncMock(id=character_id)

        # Pool exists but no slot 0
        self.pool_repo.get_by_species.return_value = [
            _make_pool_entry(species_id, uuid.uuid4(), slot=1),
        ]

        data = build_creature_grant_dto(
            owner_character_id=character_id,
            species_id=species_id,
        )

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_CHAR, return_value=self.char_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
            pytest.raises(AppValidationError, match="no primary ability"),
        ):
            await services.grant_creature(self.session, data)

    async def test_choose_starter_rejects_hidden_ability(self) -> None:
        """BR-ABL-006: starters cannot use hidden ability."""
        character_id = uuid.uuid4()
        species_id = uuid.uuid4()
        hidden_ability_id = uuid.uuid4()
        primary_ability_id = uuid.uuid4()

        species = _make_species()
        self.creature_repo.get_by_owner.return_value = PaginatedResult(items=[], total=0)
        self.starter_repo.get_by_species_id.return_value = StarterSpecies(
            species_id=species_id,
            display_order=0,
            is_active=True,
        )
        self.species_repo.get_by_id_or_raise.return_value = species

        # Pool has primary (slot 0) and hidden (slot 2)
        self.pool_repo.get_by_species.return_value = [
            _make_pool_entry(species_id, primary_ability_id, slot=0, is_hidden=False),
            _make_pool_entry(species_id, hidden_ability_id, slot=2, is_hidden=True),
        ]

        # Starter should auto-assign, not use hidden
        expected = build_creature_read_dto(
            owner_character_id=character_id,
            species_id=species_id,
            ability_id=primary_ability_id,
        )
        self.creature_repo.save.return_value = expected
        self.party_repo.save.return_value = build_party_slot_read_dto()

        data = StarterChoiceDTO(species_id=species_id)

        with (
            patch(_PATCH_CREATURE, return_value=self.creature_repo),
            patch(_PATCH_STARTER, return_value=self.starter_repo),
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
            patch(_PATCH_PARTY, return_value=self.party_repo),
            patch(_PATCH_INIT_MOVES, return_value=None),
        ):
            await services.choose_starter(self.session, character_id, data)

        # Should get primary ability, not hidden
        saved_dto = self.creature_repo.save.call_args[0][0]
        assert saved_dto.ability_id == primary_ability_id
