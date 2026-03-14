import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.modules.breeding.constants import BreedingRequestStatus
from src.modules.breeding.repositories import BreedingRequestRepository, EggRepository
from tests.mimic.repo_helpers import make_count_result, make_scalar_result, make_scalars_result


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


def _make_egg_mock() -> MagicMock:
    return MagicMock(
        id=uuid.uuid4(),
        owner_character_id=uuid.uuid4(),
        mother_id=uuid.uuid4(),
        father_id=uuid.uuid4(),
        species_id=uuid.uuid4(),
        current_steps=50,
        required_steps=100,
        inherited_moves=[],
        created_at=datetime.now(UTC),
        hatched_at=None,
        hatched_creature_id=None,
    )


def _make_breeding_request_mock() -> MagicMock:
    now = datetime.now(UTC)
    return MagicMock(
        id=uuid.uuid4(),
        character_id=uuid.uuid4(),
        sire_creature_id=uuid.uuid4(),
        dam_creature_id=uuid.uuid4(),
        breed_id=None,
        tx_hash=None,
        status=BreedingRequestStatus.PENDING,
        fee_paid=100,
        child_creature_id=None,
        error_message=None,
        created_at=now,
        completed_at=None,
    )


# ---------------------------------------------------------------------------
# EggRepository
# ---------------------------------------------------------------------------


class TestEggRepository:
    async def test_get_unhatched_by_owner(self, mock_session: AsyncMock) -> None:
        egg = _make_egg_mock()
        mock_session.execute.side_effect = [
            make_count_result(1),
            make_scalars_result([egg]),
        ]

        repo = EggRepository(mock_session)
        result = await repo.get_unhatched_by_owner(uuid.uuid4())

        assert result.total == 1
        assert len(result.items) == 1
        assert mock_session.execute.await_count == 2

    async def test_get_unhatched_by_owner_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = EggRepository(mock_session)
        result = await repo.get_unhatched_by_owner(uuid.uuid4())

        assert result.total == 0
        assert result.items == []

    async def test_get_by_id_and_owner(self, mock_session: AsyncMock) -> None:
        egg = MagicMock(id=uuid.uuid4())
        mock_session.execute.return_value = make_scalar_result(egg)

        repo = EggRepository(mock_session)
        result = await repo.get_by_id_and_owner(egg.id, uuid.uuid4())

        assert result is egg
        mock_session.execute.assert_awaited_once()

    async def test_get_by_id_and_owner_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = EggRepository(mock_session)
        result = await repo.get_by_id_and_owner(uuid.uuid4(), uuid.uuid4())

        assert result is None

    async def test_to_read_dto(self) -> None:
        egg = _make_egg_mock()
        egg.current_steps = 75
        egg.required_steps = 100

        dto = EggRepository.to_read_dto(egg)

        assert dto.id == egg.id
        assert dto.progress_percent == 75.0

    async def test_to_read_dto_zero_required_steps(self) -> None:
        egg = _make_egg_mock()
        egg.current_steps = 0
        egg.required_steps = 0

        dto = EggRepository.to_read_dto(egg)

        assert dto.progress_percent == 0.0

    async def test_to_read_dto_over_100(self) -> None:
        egg = _make_egg_mock()
        egg.current_steps = 150
        egg.required_steps = 100

        dto = EggRepository.to_read_dto(egg)

        assert dto.progress_percent == 100.0

    async def test_save_model_instance(self, mock_session: AsyncMock) -> None:
        egg = _make_egg_mock()
        from src.modules.breeding.models import Egg

        egg.__class__ = Egg  # type: ignore[assignment]

        repo = EggRepository(mock_session)
        repo.is_modified = MagicMock(return_value=True)  # type: ignore[method-assign]
        await repo.save(egg)

        mock_session.add.assert_called_once_with(egg)
        mock_session.flush.assert_awaited_once()
        mock_session.refresh.assert_awaited_once_with(egg)

    async def test_save_model_not_modified_returns_early(self, mock_session: AsyncMock) -> None:
        """EggRepository.save() returns read DTO without flushing when model is not modified."""
        egg = _make_egg_mock()
        egg.current_steps = 50
        egg.required_steps = 100
        from src.modules.breeding.models import Egg

        egg.__class__ = Egg  # type: ignore[assignment]

        repo = EggRepository(mock_session)
        repo.is_modified = MagicMock(return_value=False)  # type: ignore[method-assign]
        result = await repo.save(egg)

        # Should NOT call add/flush/refresh — early return
        mock_session.add.assert_not_called()
        mock_session.flush.assert_not_awaited()
        mock_session.refresh.assert_not_awaited()
        # Should return a valid read DTO
        assert result.id == egg.id
        assert result.progress_percent == 50.0


# ---------------------------------------------------------------------------
# BreedingRequestRepository
# ---------------------------------------------------------------------------


class TestBreedingRequestRepository:
    async def test_get_by_id_and_owner(self, mock_session: AsyncMock) -> None:
        request = MagicMock(id=uuid.uuid4())
        mock_session.execute.return_value = make_scalar_result(request)

        repo = BreedingRequestRepository(mock_session)
        result = await repo.get_by_id_and_owner(request.id, uuid.uuid4())

        assert result is request
        mock_session.execute.assert_awaited_once()

    async def test_get_by_id_and_owner_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = BreedingRequestRepository(mock_session)
        result = await repo.get_by_id_and_owner(uuid.uuid4(), uuid.uuid4())

        assert result is None

    async def test_get_by_character(self, mock_session: AsyncMock) -> None:
        req = _make_breeding_request_mock()
        mock_session.execute.side_effect = [
            make_count_result(1),
            make_scalars_result([req]),
        ]

        repo = BreedingRequestRepository(mock_session)
        result = await repo.get_by_character(uuid.uuid4())

        assert result.total == 1
        assert len(result.items) == 1
        assert mock_session.execute.await_count == 2

    async def test_get_by_character_with_status_filter(self, mock_session: AsyncMock) -> None:
        req = _make_breeding_request_mock()
        mock_session.execute.side_effect = [
            make_count_result(1),
            make_scalars_result([req]),
        ]

        repo = BreedingRequestRepository(mock_session)
        result = await repo.get_by_character(
            uuid.uuid4(),
            status_filter=BreedingRequestStatus.PENDING,
        )

        assert result.total == 1
        assert len(result.items) == 1

    async def test_get_by_character_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = BreedingRequestRepository(mock_session)
        result = await repo.get_by_character(uuid.uuid4())

        assert result.total == 0
        assert result.items == []
