import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.modules.maps.dto import MapPortalReadDTO
from src.modules.maps.models import Map
from src.modules.maps.repositories import MapPortalRepository, MapRepository
from tests.mimic.repo_helpers import (
    make_count_result,
    make_scalar_result,
    make_scalars_result,
)


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


class TestMapRepository:
    async def test_get_by_slug(self, mock_session: AsyncMock) -> None:
        m = MagicMock(spec=Map)
        mock_session.execute.return_value = make_scalar_result(m)

        repo = MapRepository(mock_session)
        found = await repo.get_by_slug("starter-town")

        assert found is m
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slug_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = MapRepository(mock_session)
        found = await repo.get_by_slug("nonexistent")

        assert found is None

    async def test_get_default(self, mock_session: AsyncMock) -> None:
        m = MagicMock(spec=Map)
        mock_session.execute.return_value = make_scalar_result(m)

        repo = MapRepository(mock_session)
        found = await repo.get_default()

        assert found is m
        mock_session.execute.assert_awaited_once()

    async def test_get_default_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = MapRepository(mock_session)
        found = await repo.get_default()

        assert found is None

    async def test_save_jsonb(self, mock_session: AsyncMock) -> None:
        m = MagicMock()

        repo = MapRepository(mock_session)
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            await repo.save_jsonb(m)

        mock_session.add.assert_called_once_with(m)
        mock_session.flush.assert_awaited_once()


class TestMapPortalRepository:
    async def test_get_portals_for_map(self, mock_session: AsyncMock) -> None:
        p1 = MagicMock()
        p2 = MagicMock()
        mock_session.execute.side_effect = [
            make_count_result(2),
            make_scalars_result([p1, p2]),
        ]

        repo = MapPortalRepository(mock_session)
        with patch.object(MapPortalReadDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_portals_for_map(uuid.uuid4(), limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2
        assert mock_session.execute.await_count == 2

    async def test_get_portals_for_map_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = MapPortalRepository(mock_session)
        with patch.object(MapPortalReadDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_portals_for_map(uuid.uuid4())

        assert result.total == 0
        assert result.items == []
