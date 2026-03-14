import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.modules.inventory.dto import PlayerInventoryReadDTO
from src.modules.inventory.models import PlayerInventory
from src.modules.inventory.repositories import PlayerInventoryRepository
from tests.mimic.repo_helpers import (
    make_count_result,
    make_scalar_one_result,
    make_scalar_result,
    make_scalars_result,
)


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


class TestPlayerInventoryRepository:
    async def test_save_with_dto(self, mock_session: AsyncMock) -> None:
        from src.modules.inventory.dto import PlayerInventoryCreateDTO

        dto = PlayerInventoryCreateDTO(
            character_id=uuid.uuid4(),
            item_template_id=uuid.uuid4(),
            quantity=5,
        )
        refreshed = MagicMock()
        mock_session.execute.return_value = make_scalar_one_result(refreshed)

        repo = PlayerInventoryRepository(mock_session)
        with patch.object(PlayerInventoryReadDTO, "model_validate", side_effect=lambda x: x):
            await repo.save(dto)

        mock_session.add.assert_called_once()
        mock_session.flush.assert_awaited_once()
        mock_session.execute.assert_awaited_once()

    async def test_save_with_model_instance(self, mock_session: AsyncMock) -> None:
        instance = MagicMock(spec=PlayerInventory)
        instance.id = uuid.uuid4()
        refreshed = MagicMock()
        mock_session.execute.return_value = make_scalar_one_result(refreshed)

        repo = PlayerInventoryRepository(mock_session)
        with patch.object(PlayerInventoryReadDTO, "model_validate", side_effect=lambda x: x):
            await repo.save(instance)

        mock_session.add.assert_called_once()
        mock_session.flush.assert_awaited_once()

    async def test_get_by_character_paginated(self, mock_session: AsyncMock) -> None:
        item1 = MagicMock()
        item2 = MagicMock()
        mock_session.execute.side_effect = [
            make_count_result(2),
            make_scalars_result([item1, item2]),
        ]

        repo = PlayerInventoryRepository(mock_session)
        with patch.object(PlayerInventoryReadDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_by_character_paginated(uuid.uuid4(), limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2
        assert mock_session.execute.await_count == 2

    async def test_get_by_character_paginated_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = PlayerInventoryRepository(mock_session)
        with patch.object(PlayerInventoryReadDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_by_character_paginated(uuid.uuid4())

        assert result.total == 0
        assert result.items == []

    async def test_get_by_character_and_item(self, mock_session: AsyncMock) -> None:
        inv = MagicMock(spec=PlayerInventory)
        mock_session.execute.return_value = make_scalar_result(inv)

        repo = PlayerInventoryRepository(mock_session)
        found = await repo.get_by_character_and_item(uuid.uuid4(), uuid.uuid4())

        assert found is inv
        mock_session.execute.assert_awaited_once()

    async def test_get_by_character_and_item_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = PlayerInventoryRepository(mock_session)
        found = await repo.get_by_character_and_item(uuid.uuid4(), uuid.uuid4())

        assert found is None
