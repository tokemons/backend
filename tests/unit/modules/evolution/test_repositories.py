import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.modules.evolution.models import EvolutionTrigger
from src.modules.evolution.repositories import EvolutionTriggerRepository
from tests.mimic.repo_helpers import make_scalar_result, make_scalars_result


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


class TestEvolutionTriggerRepository:
    async def test_get_triggers_for_species(self, mock_session: AsyncMock) -> None:
        t1 = MagicMock(spec=EvolutionTrigger)
        t2 = MagicMock(spec=EvolutionTrigger)
        mock_session.execute.return_value = make_scalars_result([t1, t2])

        repo = EvolutionTriggerRepository(mock_session)
        triggers = await repo.get_triggers_for_species(uuid.uuid4())

        assert len(triggers) == 2
        assert t1 in triggers
        mock_session.execute.assert_awaited_once()

    async def test_get_triggers_for_species_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result([])

        repo = EvolutionTriggerRepository(mock_session)
        triggers = await repo.get_triggers_for_species(uuid.uuid4())

        assert triggers == []

    async def test_get_trigger(self, mock_session: AsyncMock) -> None:
        trigger = MagicMock(spec=EvolutionTrigger)
        mock_session.execute.return_value = make_scalar_result(trigger)

        repo = EvolutionTriggerRepository(mock_session)
        found = await repo.get_trigger(uuid.uuid4(), uuid.uuid4())

        assert found is trigger
        mock_session.execute.assert_awaited_once()

    async def test_get_trigger_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = EvolutionTriggerRepository(mock_session)
        found = await repo.get_trigger(uuid.uuid4(), uuid.uuid4())

        assert found is None

    async def test_get_triggers_to_species(self, mock_session: AsyncMock) -> None:
        t1 = MagicMock(spec=EvolutionTrigger)
        mock_session.execute.return_value = make_scalars_result([t1])

        repo = EvolutionTriggerRepository(mock_session)
        triggers = await repo.get_triggers_to_species(uuid.uuid4())

        assert len(triggers) == 1
        assert triggers[0] is t1

    async def test_get_triggers_by_species_ids(self, mock_session: AsyncMock) -> None:
        t1 = MagicMock(spec=EvolutionTrigger)
        t2 = MagicMock(spec=EvolutionTrigger)
        mock_session.execute.return_value = make_scalars_result([t1, t2])

        repo = EvolutionTriggerRepository(mock_session)
        species_ids = {uuid.uuid4(), uuid.uuid4()}
        triggers = await repo.get_triggers_by_species_ids(species_ids)

        assert len(triggers) == 2
        mock_session.execute.assert_awaited_once()

    async def test_get_triggers_by_species_ids_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result([])

        repo = EvolutionTriggerRepository(mock_session)
        triggers = await repo.get_triggers_by_species_ids(set())

        assert triggers == []
