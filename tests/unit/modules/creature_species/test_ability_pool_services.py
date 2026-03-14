import uuid
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.modules.creature_species import services
from src.modules.creature_species.dto import SpeciesAbilityPoolCreateDTO, SpeciesAbilityPoolReadDTO

_PATCH_SPECIES = "src.modules.creature_species.services.CreatureSpeciesRepository"
_PATCH_ABILITY = "src.modules.creature_species.services.AbilityRepository"
_PATCH_POOL = "src.modules.creature_species.services.SpeciesAbilityPoolRepository"


class TestSpeciesAbilityPoolServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.species_repo = AsyncMock()
        self.ability_repo = AsyncMock()
        self.pool_repo = AsyncMock()

    async def test_get_pool_returns_list(self) -> None:
        species_id = uuid.uuid4()
        ability_id = uuid.uuid4()
        pool_items = [
            SpeciesAbilityPoolReadDTO(
                id=uuid.uuid4(),
                species_id=species_id,
                ability_id=ability_id,
                slot=0,
                is_hidden=False,
            ),
        ]
        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.pool_repo.get_by_species.return_value = pool_items

        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
        ):
            result = await services.get_species_ability_pool(self.session, species_id)

        assert len(result) == 1
        assert result[0].slot == 0

    async def test_add_ability_slot2_sets_hidden(self) -> None:
        """BR-ABL-002: slot 2 automatically sets is_hidden=True."""
        species_id = uuid.uuid4()
        ability_id = uuid.uuid4()

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.ability_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.pool_repo.get_by_species_and_ability.return_value = None
        self.pool_repo.get_by_species_and_slot.return_value = None
        expected = SpeciesAbilityPoolReadDTO(
            id=uuid.uuid4(),
            species_id=species_id,
            ability_id=ability_id,
            slot=2,
            is_hidden=True,
        )
        self.pool_repo.save.return_value = expected

        data = SpeciesAbilityPoolCreateDTO(ability_id=ability_id, slot=2)
        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_ABILITY, return_value=self.ability_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
        ):
            result = await services.add_ability_to_species(self.session, species_id, data)

        assert result.is_hidden is True
        # Verify save was called with is_hidden=True
        saved_dto = self.pool_repo.save.call_args[0][0]
        assert saved_dto.is_hidden is True

    async def test_add_ability_slot0_not_hidden(self) -> None:
        """BR-ABL-002: slot 0 → is_hidden=False."""
        species_id = uuid.uuid4()
        ability_id = uuid.uuid4()

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.ability_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.pool_repo.get_by_species_and_ability.return_value = None
        self.pool_repo.get_by_species_and_slot.return_value = None
        expected = SpeciesAbilityPoolReadDTO(
            id=uuid.uuid4(),
            species_id=species_id,
            ability_id=ability_id,
            slot=0,
            is_hidden=False,
        )
        self.pool_repo.save.return_value = expected

        data = SpeciesAbilityPoolCreateDTO(ability_id=ability_id, slot=0)
        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_ABILITY, return_value=self.ability_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
        ):
            result = await services.add_ability_to_species(self.session, species_id, data)

        assert result.is_hidden is False

    async def test_add_ability_duplicate_raises_conflict(self) -> None:
        """BR-ABL-004: duplicate ability for species raises ConflictError."""
        species_id = uuid.uuid4()
        ability_id = uuid.uuid4()

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.ability_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.pool_repo.get_by_species_and_ability.return_value = AsyncMock()  # already exists

        data = SpeciesAbilityPoolCreateDTO(ability_id=ability_id, slot=0)
        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_ABILITY, return_value=self.ability_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
            pytest.raises(ConflictError, match="already assigned"),
        ):
            await services.add_ability_to_species(self.session, species_id, data)

    async def test_remove_ability_not_found(self) -> None:
        species_id = uuid.uuid4()
        ability_id = uuid.uuid4()
        self.pool_repo.get_by_species_and_ability.return_value = None

        with (
            patch(_PATCH_POOL, return_value=self.pool_repo),
            pytest.raises(NotFoundError, match="not found in species pool"),
        ):
            await services.remove_ability_from_species(self.session, species_id, ability_id)

    async def test_add_ability_duplicate_slot_raises_conflict(self) -> None:
        """Lines 280-281: duplicate slot for species raises ConflictError."""
        species_id = uuid.uuid4()
        ability_id = uuid.uuid4()

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.ability_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.pool_repo.get_by_species_and_ability.return_value = None  # ability not duplicate
        self.pool_repo.get_by_species_and_slot.return_value = AsyncMock()  # slot already occupied

        data = SpeciesAbilityPoolCreateDTO(ability_id=ability_id, slot=1)
        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_ABILITY, return_value=self.ability_repo),
            patch(_PATCH_POOL, return_value=self.pool_repo),
            pytest.raises(ConflictError, match="Slot 1 already occupied"),
        ):
            await services.add_ability_to_species(self.session, species_id, data)

    async def test_remove_ability_success(self) -> None:
        """Line 305: remove_ability_from_species success path."""
        species_id = uuid.uuid4()
        ability_id = uuid.uuid4()
        pool_instance = AsyncMock()
        self.pool_repo.get_by_species_and_ability.return_value = pool_instance

        with patch(_PATCH_POOL, return_value=self.pool_repo):
            await services.remove_ability_from_species(self.session, species_id, ability_id)

        self.pool_repo.delete.assert_awaited_once_with(pool_instance)
