import uuid
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.creature_species import services
from src.modules.creature_species.constants import LearnMethod
from src.modules.creature_species.dto import SpeciesLearnsetCreateDTO, SpeciesLearnsetReadDTO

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
