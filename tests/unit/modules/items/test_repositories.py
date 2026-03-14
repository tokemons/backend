from unittest.mock import AsyncMock, MagicMock

import pytest

from src.modules.items.models import ItemTemplate
from src.modules.items.repositories import ItemTemplateRepository
from tests.mimic.repo_helpers import make_scalar_result


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


class TestItemTemplateRepository:
    async def test_get_by_slug(self, mock_session: AsyncMock) -> None:
        item = MagicMock(spec=ItemTemplate)
        mock_session.execute.return_value = make_scalar_result(item)

        repo = ItemTemplateRepository(mock_session)
        found = await repo.get_by_slug("potion")

        assert found is item
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slug_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = ItemTemplateRepository(mock_session)
        found = await repo.get_by_slug("nonexistent")

        assert found is None
