import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import NotFoundError
from src.modules.wild_encounters.dto import WildSpawnZoneListDTO
from src.modules.wild_encounters.models import WildSpawnSpecies, WildSpawnZone
from src.modules.wild_encounters.repositories import (
    WildSpawnSpeciesRepository,
    WildSpawnZoneRepository,
)
from tests.mimic.repo_helpers import (
    make_count_result,
    make_scalar_result,
    make_scalars_result,
)


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


class TestWildSpawnZoneRepository:
    async def test_get_by_id_with_species(self, mock_session: AsyncMock) -> None:
        zone = MagicMock(spec=WildSpawnZone)
        mock_session.execute.return_value = make_scalar_result(zone)

        repo = WildSpawnZoneRepository(mock_session)
        found = await repo.get_by_id_with_species(uuid.uuid4())

        assert found is zone
        mock_session.execute.assert_awaited_once()

    async def test_get_by_id_with_species_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = WildSpawnZoneRepository(mock_session)
        found = await repo.get_by_id_with_species(uuid.uuid4())

        assert found is None

    async def test_get_zones_for_map_paginated(self, mock_session: AsyncMock) -> None:
        z1 = MagicMock()
        z2 = MagicMock()
        mock_session.execute.side_effect = [
            make_count_result(2),
            make_scalars_result([z1, z2]),
        ]

        repo = WildSpawnZoneRepository(mock_session)
        with patch.object(WildSpawnZoneListDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_zones_for_map_paginated(uuid.uuid4(), limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2
        assert mock_session.execute.await_count == 2

    async def test_get_zones_for_map_paginated_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = WildSpawnZoneRepository(mock_session)
        with patch.object(WildSpawnZoneListDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_zones_for_map_paginated(uuid.uuid4())

        assert result.total == 0
        assert result.items == []

    async def test_get_active_zones_at_position(self, mock_session: AsyncMock) -> None:
        z1 = MagicMock(spec=WildSpawnZone)
        z2 = MagicMock(spec=WildSpawnZone)
        mock_session.execute.return_value = make_scalars_result([z1, z2])

        repo = WildSpawnZoneRepository(mock_session)
        zones = await repo.get_active_zones_at_position(uuid.uuid4(), x=5, y=10)

        assert len(zones) == 2
        assert z1 in zones
        mock_session.execute.assert_awaited_once()

    async def test_get_active_zones_at_position_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result([])

        repo = WildSpawnZoneRepository(mock_session)
        zones = await repo.get_active_zones_at_position(uuid.uuid4(), x=0, y=0)

        assert zones == []


class TestWildSpawnSpeciesRepository:
    async def test_get_by_id(self, mock_session: AsyncMock) -> None:
        entry = MagicMock(spec=WildSpawnSpecies)
        mock_session.execute.return_value = make_scalar_result(entry)

        repo = WildSpawnSpeciesRepository(mock_session)
        found = await repo.get_by_id(uuid.uuid4())

        assert found is entry
        mock_session.execute.assert_awaited_once()

    async def test_get_by_id_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = WildSpawnSpeciesRepository(mock_session)
        found = await repo.get_by_id(uuid.uuid4())

        assert found is None

    async def test_get_by_id_or_raise_found(self, mock_session: AsyncMock) -> None:
        entry = MagicMock(spec=WildSpawnSpecies)
        mock_session.execute.return_value = make_scalar_result(entry)

        repo = WildSpawnSpeciesRepository(mock_session)
        found = await repo.get_by_id_or_raise(uuid.uuid4())

        assert found is entry

    async def test_get_by_id_or_raise_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = WildSpawnSpeciesRepository(mock_session)
        with pytest.raises(NotFoundError):
            await repo.get_by_id_or_raise(uuid.uuid4())

    async def test_get_by_zone_and_species(self, mock_session: AsyncMock) -> None:
        entry = MagicMock(spec=WildSpawnSpecies)
        mock_session.execute.return_value = make_scalar_result(entry)

        repo = WildSpawnSpeciesRepository(mock_session)
        found = await repo.get_by_zone_and_species(uuid.uuid4(), uuid.uuid4())

        assert found is entry
        mock_session.execute.assert_awaited_once()

    async def test_get_by_zone_and_species_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = WildSpawnSpeciesRepository(mock_session)
        found = await repo.get_by_zone_and_species(uuid.uuid4(), uuid.uuid4())

        assert found is None

    async def test_save_creates_model_from_dto(self, mock_session: AsyncMock) -> None:
        dto = MagicMock()
        dto.model_dump.return_value = {
            "species_id": uuid.uuid4(),
            "weight": 100,
            "min_level_override": None,
            "max_level_override": None,
            "spawn_time_periods": [],
        }

        repo = WildSpawnSpeciesRepository(mock_session)
        with patch("src.modules.wild_encounters.repositories.WildSpawnSpeciesReadDTO") as mock_dto:
            mock_dto.model_validate.return_value = MagicMock()
            await repo.save(dto)

        mock_session.add.assert_called_once()
        mock_session.flush.assert_awaited_once()
        mock_session.refresh.assert_awaited_once()

    async def test_save_existing_instance(self, mock_session: AsyncMock) -> None:
        instance = MagicMock(spec=WildSpawnSpecies)

        repo = WildSpawnSpeciesRepository(mock_session)
        with patch("src.modules.wild_encounters.repositories.WildSpawnSpeciesReadDTO") as mock_dto:
            mock_dto.model_validate.return_value = MagicMock()
            await repo.save(instance)

        mock_session.add.assert_called_once_with(instance)
        mock_session.flush.assert_awaited_once()

    async def test_delete(self, mock_session: AsyncMock) -> None:
        entry = MagicMock(spec=WildSpawnSpecies)

        repo = WildSpawnSpeciesRepository(mock_session)
        await repo.delete(entry)

        mock_session.delete.assert_awaited_once_with(entry)
        mock_session.flush.assert_awaited_once()
