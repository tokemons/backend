from __future__ import annotations

import json
from typing import TYPE_CHECKING

from dishka import AsyncContainer, FromDishka  # noqa: TC002 — runtime required by @inject
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.websockets import WebSocket, WebSocketDisconnect

from src.core.di import inject
from src.core.ws.connection_manager import connection_manager
from src.core.ws.constants import WS_CLOSE_AUTH_FAILED, WS_CLOSE_BANNED, WS_CLOSE_NO_CHARACTER
from src.core.ws.models import WSMessage, WSResponse
from src.modules.auth.dependencies import _resolve_user_from_token
from src.modules.auth.services.jwt_service import JWTService  # noqa: TC001 — runtime required by @inject
from src.modules.battles.services.session_manager import battle_session_manager
from src.modules.characters.services import get_character_for_user

if TYPE_CHECKING:
    from uuid import UUID


async def _authenticate(
    websocket: WebSocket,
    token: str,
    container: AsyncContainer,
    jwt_service: JWTService,
) -> UUID | None:
    """Authenticate WS connection. Returns character_id or None (closes WS on failure)."""
    try:
        async with container() as auth_scope:
            session = await auth_scope.get(AsyncSession)
            user = await _resolve_user_from_token(token, session, jwt_service)

            if user.is_banned:
                await websocket.close(code=WS_CLOSE_BANNED, reason="User is banned")
                return None

            try:
                character = await get_character_for_user(session, user)
            except Exception:
                await websocket.close(code=WS_CLOSE_NO_CHARACTER, reason="No character found")
                return None
            return character.id
    except Exception:
        await websocket.close(code=WS_CLOSE_AUTH_FAILED, reason="Authentication failed")
        return None


async def _route_message(
    character_id: UUID,
    message: WSMessage,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    """Route a parsed WS message to the appropriate handler."""
    namespace = message.type.split(".")[0]
    match namespace:
        case "battle":
            from src.modules.battles import ws_handler as battle_ws_handler  # noqa: PLC0415

            await battle_ws_handler.handle(character_id, message, websocket, container)
        case _:
            error_msg = WSResponse(
                type="error",
                payload={"code": "UNKNOWN_TYPE", "detail": f"Unknown namespace: {namespace}"},
                error=True,
            )
            await websocket.send_text(error_msg.model_dump_json())


async def _send_reconnect_battle_state(
    character_id: UUID,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    """Send current battle state on WS reconnect."""
    try:
        battle_session = battle_session_manager.get_session_for_character(character_id)
        if battle_session is None:
            return
        async with container() as scope:
            from src.modules.battles.services import battle_service  # noqa: PLC0415

            session = await scope.get(AsyncSession)
            payload = await battle_service.build_battle_state_payload(session, battle_session, character_id)
        msg = WSResponse(type="battle.start", payload=payload)
        await websocket.send_text(msg.model_dump_json())
    except Exception:
        logger.opt(exception=True).warning("Failed to send reconnect battle state to {}", character_id)


async def _cleanup_on_disconnect(
    character_id: UUID,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    """Forfeit active battles when a character disconnects."""
    if not battle_session_manager.is_in_battle(character_id):
        return
    try:
        async with container() as cleanup_scope:
            from src.modules.battles.services import battle_service  # noqa: PLC0415

            session = await cleanup_scope.get(AsyncSession)
            event_bus = websocket.app.state.event_bus
            await battle_service.forfeit_battle(session, battle_session_manager, event_bus, character_id)
            await session.commit()
        logger.info("Auto-forfeited battle for disconnected character {}", character_id)
    except Exception:
        logger.opt(exception=True).warning("Failed to auto-forfeit for character {}", character_id)


@inject
async def websocket_handler(
    websocket: WebSocket,
    jwt_service: FromDishka[JWTService],
    container: FromDishka[AsyncContainer],
) -> None:
    """Main WebSocket endpoint. Handles auth + message routing."""
    await websocket.accept()

    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=WS_CLOSE_AUTH_FAILED, reason="Token required")
        return

    character_id = await _authenticate(websocket, token, container, jwt_service)
    if character_id is None:
        return

    await connection_manager.connect(character_id, websocket)
    logger.info("WS connected: character {}", character_id)

    # Reconnect: if player is already in a battle, send current state
    if battle_session_manager.is_in_battle(character_id):
        await _send_reconnect_battle_state(character_id, websocket, container)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
                message = WSMessage(**data)
            except Exception:
                error_msg = WSResponse(
                    type="error",
                    payload={"code": "INVALID_MESSAGE", "detail": "Invalid message format"},
                    error=True,
                )
                await websocket.send_text(error_msg.model_dump_json())
                continue

            await _route_message(character_id, message, websocket, container)
    except WebSocketDisconnect:
        logger.info("WS disconnected: character {}", character_id)
    except Exception:
        logger.opt(exception=True).warning("WS error for character {}", character_id)
    finally:
        connection_manager.disconnect(character_id)
        await _cleanup_on_disconnect(character_id, websocket, container)
