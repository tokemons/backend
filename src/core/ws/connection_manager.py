from __future__ import annotations

from typing import TYPE_CHECKING

from loguru import logger

from src.core.ws.constants import WS_CLOSE_DUPLICATE

if TYPE_CHECKING:
    from uuid import UUID

    from starlette.websockets import WebSocket

    from src.core.ws.models import WSResponse


class ConnectionManager:
    """Manages active WebSocket connections, one per character."""

    def __init__(self) -> None:
        self._connections: dict[UUID, WebSocket] = {}

    async def connect(self, character_id: UUID, websocket: WebSocket) -> None:
        existing = self._connections.get(character_id)
        if existing is not None:
            logger.info("Closing duplicate WS connection for character {}", character_id)
            await existing.close(code=WS_CLOSE_DUPLICATE, reason="Duplicate connection")
        self._connections[character_id] = websocket

    def disconnect(self, character_id: UUID, websocket: WebSocket | None = None) -> None:
        if websocket is not None and self._connections.get(character_id) is not websocket:
            return  # Newer connection replaced this one
        self._connections.pop(character_id, None)

    async def send_to(self, character_id: UUID, message: WSResponse) -> None:
        websocket = self._connections.get(character_id)
        if websocket is None:
            return
        try:
            await websocket.send_text(message.model_dump_json())
        except Exception:
            logger.opt(exception=True).debug("Failed to send WS message to {}", character_id)

    def is_connected(self, character_id: UUID) -> bool:
        return character_id in self._connections


connection_manager = ConnectionManager()
