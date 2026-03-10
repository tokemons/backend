from __future__ import annotations

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.core.ws.constants import WS_CLOSE_AUTH_FAILED


class TestWebSocketAuth:
    def test_no_token_closes_with_4001(self, test_app: object) -> None:
        """Connection without token should close with WS_CLOSE_AUTH_FAILED."""
        client = TestClient(test_app)  # type: ignore[arg-type]
        with client.websocket_connect("/v1/ws/game") as ws:
            # Server accepts, then checks token, then closes
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_text()
            assert exc_info.value.code == WS_CLOSE_AUTH_FAILED

    def test_invalid_token_closes_with_4001(self, test_app: object) -> None:
        """Connection with invalid JWT should close with WS_CLOSE_AUTH_FAILED."""
        client = TestClient(test_app)  # type: ignore[arg-type]
        with client.websocket_connect("/v1/ws/game?token=invalid.jwt.token") as ws:
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_text()
            assert exc_info.value.code == WS_CLOSE_AUTH_FAILED
