import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.modules.creature_species.repositories import (
    AbilityRepository,
    CreatureSpeciesRepository,
    MoveRepository,
    SpeciesAbilityPoolRepository,
    SpeciesLearnsetRepository,
)
from tests.mimic.repo_helpers import make_scalar_result, make_scalars_result


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


def _make_ability_pool_mock() -> MagicMock:
    return MagicMock(
        id=uuid.uuid4(),
        species_id=uuid.uuid4(),
        ability_id=uuid.uuid4(),
        slot=0,
        is_hidden=False,
    )


def _make_learnset_mock() -> MagicMock:
    return MagicMock(
        id=uuid.uuid4(),
        species_id=uuid.uuid4(),
        move_id=uuid.uuid4(),
        learn_method="level_up",
        level_required=5,
    )


# ---------------------------------------------------------------------------
# CreatureSpeciesRepository
# ---------------------------------------------------------------------------


class TestCreatureSpeciesRepository:
    async def test_get_by_slug(self, mock_session: AsyncMock) -> None:
        species = MagicMock(slug="pikachu")
        mock_session.execute.return_value = make_scalar_result(species)

        repo = CreatureSpeciesRepository(mock_session)
        result = await repo.get_by_slug("pikachu")

        assert result is species
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slug_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = CreatureSpeciesRepository(mock_session)
        result = await repo.get_by_slug("nonexistent")

        assert result is None

    async def test_get_by_tokedex_number(self, mock_session: AsyncMock) -> None:
        species = MagicMock(tokedex_number=25)
        mock_session.execute.return_value = make_scalar_result(species)

        repo = CreatureSpeciesRepository(mock_session)
        result = await repo.get_by_tokedex_number(25)

        assert result is species
        mock_session.execute.assert_awaited_once()

    async def test_get_by_tokedex_number_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = CreatureSpeciesRepository(mock_session)
        result = await repo.get_by_tokedex_number(999)

        assert result is None

    async def test_get_by_ids(self, mock_session: AsyncMock) -> None:
        s1 = MagicMock()
        s2 = MagicMock()
        mock_session.execute.return_value = make_scalars_result([s1, s2])

        repo = CreatureSpeciesRepository(mock_session)
        result = await repo.get_by_ids({uuid.uuid4(), uuid.uuid4()})

        assert len(result) == 2
        mock_session.execute.assert_awaited_once()

    async def test_get_by_ids_empty_set(self, mock_session: AsyncMock) -> None:
        repo = CreatureSpeciesRepository(mock_session)
        result = await repo.get_by_ids(set())

        assert result == []
        mock_session.execute.assert_not_awaited()


# ---------------------------------------------------------------------------
# AbilityRepository
# ---------------------------------------------------------------------------


class TestAbilityRepository:
    async def test_get_by_slug(self, mock_session: AsyncMock) -> None:
        ability = MagicMock(slug="overgrow")
        mock_session.execute.return_value = make_scalar_result(ability)

        repo = AbilityRepository(mock_session)
        result = await repo.get_by_slug("overgrow")

        assert result is ability
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slug_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = AbilityRepository(mock_session)
        result = await repo.get_by_slug("nonexistent")

        assert result is None


# ---------------------------------------------------------------------------
# MoveRepository
# ---------------------------------------------------------------------------


class TestMoveRepository:
    async def test_get_by_slug(self, mock_session: AsyncMock) -> None:
        move = MagicMock(slug="tackle")
        mock_session.execute.return_value = make_scalar_result(move)

        repo = MoveRepository(mock_session)
        result = await repo.get_by_slug("tackle")

        assert result is move
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slug_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = MoveRepository(mock_session)
        result = await repo.get_by_slug("nonexistent")

        assert result is None

    async def test_get_by_ids(self, mock_session: AsyncMock) -> None:
        m1 = MagicMock()
        m2 = MagicMock()
        mock_session.execute.return_value = make_scalars_result([m1, m2])

        repo = MoveRepository(mock_session)
        result = await repo.get_by_ids({uuid.uuid4(), uuid.uuid4()})

        assert len(result) == 2
        mock_session.execute.assert_awaited_once()

    async def test_get_by_ids_empty_set(self, mock_session: AsyncMock) -> None:
        repo = MoveRepository(mock_session)
        result = await repo.get_by_ids(set())

        assert result == []
        mock_session.execute.assert_not_awaited()


# ---------------------------------------------------------------------------
# SpeciesAbilityPoolRepository
# ---------------------------------------------------------------------------


class TestSpeciesAbilityPoolRepository:
    async def test_get_by_species(self, mock_session: AsyncMock) -> None:
        pool = _make_ability_pool_mock()
        mock_session.execute.return_value = make_scalars_result([pool])

        repo = SpeciesAbilityPoolRepository(mock_session)
        result = await repo.get_by_species(uuid.uuid4())

        assert len(result) == 1
        mock_session.execute.assert_awaited_once()

    async def test_get_by_species_and_slot(self, mock_session: AsyncMock) -> None:
        pool = MagicMock()
        mock_session.execute.return_value = make_scalar_result(pool)

        repo = SpeciesAbilityPoolRepository(mock_session)
        result = await repo.get_by_species_and_slot(uuid.uuid4(), 0)

        assert result is pool
        mock_session.execute.assert_awaited_once()

    async def test_get_by_species_and_slot_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = SpeciesAbilityPoolRepository(mock_session)
        result = await repo.get_by_species_and_slot(uuid.uuid4(), 2)

        assert result is None

    async def test_get_by_species_and_ability(self, mock_session: AsyncMock) -> None:
        pool = MagicMock()
        mock_session.execute.return_value = make_scalar_result(pool)

        repo = SpeciesAbilityPoolRepository(mock_session)
        result = await repo.get_by_species_and_ability(uuid.uuid4(), uuid.uuid4())

        assert result is pool
        mock_session.execute.assert_awaited_once()

    async def test_get_by_species_and_ability_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = SpeciesAbilityPoolRepository(mock_session)
        result = await repo.get_by_species_and_ability(uuid.uuid4(), uuid.uuid4())

        assert result is None


# ---------------------------------------------------------------------------
# SpeciesLearnsetRepository
# ---------------------------------------------------------------------------


class TestSpeciesLearnsetRepository:
    async def test_get_by_species(self, mock_session: AsyncMock) -> None:
        entry = _make_learnset_mock()
        mock_session.execute.return_value = make_scalars_result([entry])

        repo = SpeciesLearnsetRepository(mock_session)
        result = await repo.get_by_species(uuid.uuid4())

        assert len(result) == 1
        mock_session.execute.assert_awaited_once()

    async def test_get_by_species_and_move_and_method(self, mock_session: AsyncMock) -> None:
        entry = MagicMock()
        mock_session.execute.return_value = make_scalar_result(entry)

        repo = SpeciesLearnsetRepository(mock_session)
        result = await repo.get_by_species_and_move_and_method(uuid.uuid4(), uuid.uuid4(), "level_up")

        assert result is entry
        mock_session.execute.assert_awaited_once()

    async def test_get_by_species_and_move_and_method_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = SpeciesLearnsetRepository(mock_session)
        result = await repo.get_by_species_and_move_and_method(uuid.uuid4(), uuid.uuid4(), "tutor")

        assert result is None

    async def test_get_by_species_for_level(self, mock_session: AsyncMock) -> None:
        entry = _make_learnset_mock()
        mock_session.execute.return_value = make_scalars_result([entry])

        repo = SpeciesLearnsetRepository(mock_session)
        result = await repo.get_by_species_for_level(uuid.uuid4(), 10)

        assert len(result) == 1
        mock_session.execute.assert_awaited_once()

    async def test_get_by_species_for_level_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result([])

        repo = SpeciesLearnsetRepository(mock_session)
        result = await repo.get_by_species_for_level(uuid.uuid4(), 1)

        assert result == []
