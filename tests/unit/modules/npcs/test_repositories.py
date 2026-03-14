import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.modules.npcs.dto import NPCReadDTO
from src.modules.npcs.models import NPC, DialogueNode
from src.modules.npcs.repositories import DialogueNodeRepository, NPCRepository
from tests.mimic.repo_helpers import (
    make_count_result,
    make_scalar_result,
    make_scalars_result,
)


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


class TestNPCRepository:
    async def test_get_by_slug(self, mock_session: AsyncMock) -> None:
        npc = MagicMock(spec=NPC)
        mock_session.execute.return_value = make_scalar_result(npc)

        repo = NPCRepository(mock_session)
        found = await repo.get_by_slug("test-npc")

        assert found is npc
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slug_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = NPCRepository(mock_session)
        found = await repo.get_by_slug("nonexistent")

        assert found is None

    async def test_get_active_npcs_for_map(self, mock_session: AsyncMock) -> None:
        n1 = MagicMock()
        n2 = MagicMock()
        mock_session.execute.side_effect = [
            make_count_result(2),
            make_scalars_result([n1, n2]),
        ]

        repo = NPCRepository(mock_session)
        with patch.object(NPCReadDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_active_npcs_for_map(uuid.uuid4(), limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2
        assert mock_session.execute.await_count == 2

    async def test_get_active_npcs_for_map_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = NPCRepository(mock_session)
        with patch.object(NPCReadDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_active_npcs_for_map(uuid.uuid4())

        assert result.total == 0
        assert result.items == []

    async def test_get_all_npcs_for_map(self, mock_session: AsyncMock) -> None:
        n1 = MagicMock()
        mock_session.execute.side_effect = [
            make_count_result(1),
            make_scalars_result([n1]),
        ]

        repo = NPCRepository(mock_session)
        with patch.object(NPCReadDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_all_npcs_for_map(uuid.uuid4(), limit=20, offset=0)

        assert result.total == 1
        assert len(result.items) == 1

    async def test_get_all_npcs_for_map_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = NPCRepository(mock_session)
        with patch.object(NPCReadDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_all_npcs_for_map(uuid.uuid4())

        assert result.total == 0
        assert result.items == []


class TestDialogueNodeRepository:
    async def test_get_nodes_for_npc(self, mock_session: AsyncMock) -> None:
        d1 = MagicMock(spec=DialogueNode)
        d2 = MagicMock(spec=DialogueNode)
        mock_session.execute.return_value = make_scalars_result([d1, d2])

        repo = DialogueNodeRepository(mock_session)
        nodes = await repo.get_nodes_for_npc(uuid.uuid4())

        assert len(nodes) == 2
        assert d1 in nodes
        mock_session.execute.assert_awaited_once()

    async def test_get_root_nodes_for_npc(self, mock_session: AsyncMock) -> None:
        root = MagicMock(spec=DialogueNode)
        mock_session.execute.return_value = make_scalars_result([root])

        repo = DialogueNodeRepository(mock_session)
        nodes = await repo.get_root_nodes_for_npc(uuid.uuid4())

        assert len(nodes) == 1
        assert nodes[0] is root

    async def test_get_by_npc_and_key(self, mock_session: AsyncMock) -> None:
        node = MagicMock(spec=DialogueNode)
        mock_session.execute.return_value = make_scalar_result(node)

        repo = DialogueNodeRepository(mock_session)
        found = await repo.get_by_npc_and_key(uuid.uuid4(), "greeting")

        assert found is node
        mock_session.execute.assert_awaited_once()

    async def test_get_by_npc_and_key_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = DialogueNodeRepository(mock_session)
        found = await repo.get_by_npc_and_key(uuid.uuid4(), "nonexistent")

        assert found is None

    async def test_delete_all_for_npc(self, mock_session: AsyncMock) -> None:
        repo = DialogueNodeRepository(mock_session)
        await repo.delete_all_for_npc(uuid.uuid4())

        mock_session.execute.assert_awaited_once()
        mock_session.flush.assert_awaited_once()
