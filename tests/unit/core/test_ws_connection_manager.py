from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

from src.core.ws.connection_manager import ConnectionManager
from src.core.ws.constants import WS_CLOSE_DUPLICATE
from src.core.ws.models import WSResponse


class TestConnectionManager:
    def setup_method(self) -> None:
        self.manager = ConnectionManager()

    async def test_connect_stores_websocket(self) -> None:
        char_id = uuid.uuid4()
        ws = AsyncMock()
        await self.manager.connect(char_id, ws)

        assert self.manager.is_connected(char_id)

    async def test_disconnect_removes_websocket(self) -> None:
        char_id = uuid.uuid4()
        ws = AsyncMock()
        await self.manager.connect(char_id, ws)

        self.manager.disconnect(char_id)
        assert not self.manager.is_connected(char_id)

    async def test_disconnect_nonexistent_is_noop(self) -> None:
        self.manager.disconnect(uuid.uuid4())  # no error

    async def test_duplicate_connection_closes_old(self) -> None:
        char_id = uuid.uuid4()
        ws_old = AsyncMock()
        ws_new = AsyncMock()

        await self.manager.connect(char_id, ws_old)
        await self.manager.connect(char_id, ws_new)

        ws_old.close.assert_awaited_once_with(code=WS_CLOSE_DUPLICATE, reason="Duplicate connection")
        assert self.manager.is_connected(char_id)

    async def test_send_to_connected(self) -> None:
        char_id = uuid.uuid4()
        ws = AsyncMock()
        await self.manager.connect(char_id, ws)

        msg = WSResponse(type="test", payload={"key": "value"})
        await self.manager.send_to(char_id, msg)

        ws.send_text.assert_awaited_once_with(msg.model_dump_json())

    async def test_send_to_disconnected_is_noop(self) -> None:
        msg = WSResponse(type="test", payload={})
        await self.manager.send_to(uuid.uuid4(), msg)  # no error

    async def test_send_to_handles_send_error(self) -> None:
        char_id = uuid.uuid4()
        ws = AsyncMock()
        ws.send_text.side_effect = RuntimeError("connection closed")
        await self.manager.connect(char_id, ws)

        msg = WSResponse(type="test", payload={})
        await self.manager.send_to(char_id, msg)  # should not raise

    async def test_is_connected_false_initially(self) -> None:
        assert not self.manager.is_connected(uuid.uuid4())
