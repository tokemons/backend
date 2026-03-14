import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.creature_species import services
from src.modules.creature_species.constants import LearnMethod
from src.modules.creature_species.dto import MoveReadDTO, SpeciesLearnsetCreateDTO, SpeciesLearnsetReadDTO

_PATCH_SPECIES = "src.modules.creature_species.services.CreatureSpeciesRepository"
_PATCH_MOVE = "src.modules.creature_species.services.MoveRepository"
_PATCH_LEARNSET = "src.modules.creature_species.services.SpeciesLearnsetRepository"


class TestSpeciesLearnsetServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.species_repo = AsyncMock()
        self.move_repo = AsyncMock()
        self.learnset_repo = AsyncMock()

    async def test_add_level_up_requires_level(self) -> None:
        """BR-ABL-008: level_up method requires level_required."""
        species_id = uuid.uuid4()
        move_id = uuid.uuid4()

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.move_repo.get_by_id_or_raise.return_value = AsyncMock()

        data = SpeciesLearnsetCreateDTO(
            move_id=move_id,
            learn_method=LearnMethod.LEVEL_UP,
            level_required=None,
        )
        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_MOVE, return_value=self.move_repo),
            pytest.raises(AppValidationError, match="level_required is required"),
        ):
            await services.add_learnset_entry(self.session, species_id, data)

    async def test_add_egg_rejects_level(self) -> None:
        """BR-ABL-009: egg method must not have level_required."""
        species_id = uuid.uuid4()
        move_id = uuid.uuid4()

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.move_repo.get_by_id_or_raise.return_value = AsyncMock()

        data = SpeciesLearnsetCreateDTO(
            move_id=move_id,
            learn_method=LearnMethod.EGG,
            level_required=5,
        )
        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_MOVE, return_value=self.move_repo),
            pytest.raises(AppValidationError, match="level_required must be null"),
        ):
            await services.add_learnset_entry(self.session, species_id, data)

    async def test_add_duplicate_raises_conflict(self) -> None:
        """BR-ABL-007: unique (species, move, method)."""
        species_id = uuid.uuid4()
        move_id = uuid.uuid4()

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.move_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.learnset_repo.get_by_species_and_move_and_method.return_value = AsyncMock()

        data = SpeciesLearnsetCreateDTO(
            move_id=move_id,
            learn_method=LearnMethod.LEVEL_UP,
            level_required=10,
        )
        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_MOVE, return_value=self.move_repo),
            patch(_PATCH_LEARNSET, return_value=self.learnset_repo),
            pytest.raises(ConflictError, match="already exists"),
        ):
            await services.add_learnset_entry(self.session, species_id, data)

    async def test_add_level_up_success(self) -> None:
        species_id = uuid.uuid4()
        move_id = uuid.uuid4()

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.move_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.learnset_repo.get_by_species_and_move_and_method.return_value = None
        expected = SpeciesLearnsetReadDTO(
            id=uuid.uuid4(),
            species_id=species_id,
            move_id=move_id,
            learn_method="level_up",
            level_required=10,
        )
        self.learnset_repo.save.return_value = expected

        data = SpeciesLearnsetCreateDTO(
            move_id=move_id,
            learn_method=LearnMethod.LEVEL_UP,
            level_required=10,
        )
        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_MOVE, return_value=self.move_repo),
            patch(_PATCH_LEARNSET, return_value=self.learnset_repo),
        ):
            result = await services.add_learnset_entry(self.session, species_id, data)

        assert result.learn_method == "level_up"
        assert result.level_required == 10

    async def test_batch_add(self) -> None:
        species_id = uuid.uuid4()
        move_id_1 = uuid.uuid4()
        move_id_2 = uuid.uuid4()

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.move_repo.get_by_id_or_raise.return_value = AsyncMock()
        self.learnset_repo.get_by_species_and_move_and_method.return_value = None

        expected_1 = SpeciesLearnsetReadDTO(
            id=uuid.uuid4(),
            species_id=species_id,
            move_id=move_id_1,
            learn_method="level_up",
            level_required=5,
        )
        expected_2 = SpeciesLearnsetReadDTO(
            id=uuid.uuid4(),
            species_id=species_id,
            move_id=move_id_2,
            learn_method="egg",
            level_required=None,
        )
        self.learnset_repo.save.side_effect = [expected_1, expected_2]

        entries = [
            SpeciesLearnsetCreateDTO(move_id=move_id_1, learn_method=LearnMethod.LEVEL_UP, level_required=5),
            SpeciesLearnsetCreateDTO(move_id=move_id_2, learn_method=LearnMethod.EGG),
        ]

        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_MOVE, return_value=self.move_repo),
            patch(_PATCH_LEARNSET, return_value=self.learnset_repo),
        ):
            results = await services.batch_add_learnset(self.session, species_id, entries)

        assert len(results) == 2

    async def test_remove_learnset_entry_not_found_none(self) -> None:
        """Lines 399-403: remove_learnset_entry raises NotFoundError when entry not found."""
        species_id = uuid.uuid4()
        entry_id = uuid.uuid4()

        self.learnset_repo.get_by_id.return_value = None

        with (
            patch(_PATCH_LEARNSET, return_value=self.learnset_repo),
            pytest.raises(NotFoundError, match="Learnset entry not found"),
        ):
            await services.remove_learnset_entry(self.session, species_id, entry_id)

    async def test_remove_learnset_entry_wrong_species(self) -> None:
        """Lines 399-403: remove_learnset_entry raises NotFoundError when species mismatch."""
        species_id = uuid.uuid4()
        other_species_id = uuid.uuid4()
        entry_id = uuid.uuid4()

        entry = MagicMock()
        entry.species_id = other_species_id  # different from requested
        self.learnset_repo.get_by_id.return_value = entry

        with (
            patch(_PATCH_LEARNSET, return_value=self.learnset_repo),
            pytest.raises(NotFoundError, match="Learnset entry not found"),
        ):
            await services.remove_learnset_entry(self.session, species_id, entry_id)

    async def test_remove_learnset_entry_success(self) -> None:
        """Lines 399-404: remove_learnset_entry success path."""
        species_id = uuid.uuid4()
        entry_id = uuid.uuid4()

        entry = MagicMock()
        entry.species_id = species_id
        self.learnset_repo.get_by_id.return_value = entry

        with patch(_PATCH_LEARNSET, return_value=self.learnset_repo):
            await services.remove_learnset_entry(self.session, species_id, entry_id)

        self.learnset_repo.delete.assert_awaited_once_with(entry)

    async def test_get_learnset_returns_detailed_moves(self) -> None:
        species_id = uuid.uuid4()
        move_id = uuid.uuid4()
        now = datetime(2025, 1, 1, tzinfo=UTC)

        self.species_repo.get_by_id_or_raise.return_value = AsyncMock()

        learnset_entry = SpeciesLearnsetReadDTO(
            id=uuid.uuid4(),
            species_id=species_id,
            move_id=move_id,
            learn_method="level_up",
            level_required=10,
        )
        self.learnset_repo.get_by_species.return_value = [learnset_entry]

        move_model = MagicMock()
        move_model.id = move_id
        move_model.slug = "tackle"
        move_model.name = "Tackle"
        move_model.description = "A physical attack"
        move_model.move_type = "normal"
        move_model.category = "physical"
        move_model.power = 40
        move_model.accuracy = 100
        move_model.pp = 35
        move_model.priority = 0
        move_model.effect_type = None
        move_model.effect_chance = None
        move_model.effect_metadata = None
        move_model.created_at = now
        move_model.updated_at = now
        self.move_repo.get_by_ids.return_value = [move_model]

        with (
            patch(_PATCH_SPECIES, return_value=self.species_repo),
            patch(_PATCH_MOVE, return_value=self.move_repo),
            patch(_PATCH_LEARNSET, return_value=self.learnset_repo),
        ):
            results = await services.get_species_learnset(self.session, species_id)

        assert len(results) == 1
        entry = results[0]
        assert entry.species_id == species_id
        assert entry.learn_method == "level_up"
        assert entry.level_required == 10
        assert isinstance(entry.move, MoveReadDTO)
        assert entry.move.id == move_id
        assert entry.move.slug == "tackle"
        assert entry.move.name == "Tackle"
        assert entry.move.power == 40
