from __future__ import annotations

from typing import TYPE_CHECKING

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.ws.connection_manager import connection_manager
from src.core.ws.models import WSResponse
from src.modules.battles.dto import SubmitActionDTO
from src.modules.battles.engine.state import BattleSession, TurnResult
from src.modules.battles.services import battle_service
from src.modules.battles.services.session_manager import battle_session_manager

if TYPE_CHECKING:
    from uuid import UUID

    from dishka import AsyncContainer
    from starlette.websockets import WebSocket

    from src.core.ws.models import WSMessage
    from src.modules.battles.engine.state import BattleStartResult, CreatureBattleState


def _build_creature_hp_payload(state: CreatureBattleState | None) -> dict[str, object]:
    return {
        "current_hp": state.current_hp if state else 0,
        "max_hp": state.max_hp if state else 0,
        "status_effect": (state.status_effect.value if state and state.status_effect else None),
    }


async def handle(
    character_id: UUID,
    message: WSMessage,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    """Route battle WS messages to appropriate handlers."""
    match message.type:
        case "battle.action":
            await _handle_action(character_id, message, websocket, container)
        case "battle.forfeit":
            await _handle_forfeit(character_id, message, websocket, container)
        case "battle.run":
            await _handle_run(character_id, message, websocket, container)
        case _:
            await _send_error(websocket, "UNKNOWN_BATTLE_TYPE", f"Unknown type: {message.type}", message.request_id)


async def _handle_action(
    character_id: UUID,
    message: WSMessage,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    try:
        action_dto = SubmitActionDTO(**message.payload)
    except Exception:
        await _send_error(websocket, "INVALID_PAYLOAD", "Invalid action payload", message.request_id)
        return

    # Capture session ref before submit (may be removed if battle ends)
    battle_session = battle_session_manager.get_session_for_character(character_id)

    async with container() as request_scope:
        session = await request_scope.get(AsyncSession)
        try:
            event_bus = websocket.app.state.event_bus
            result = await battle_service.submit_action(
                session,
                battle_session_manager,
                event_bus,
                character_id,
                action_dto,
            )
            await session.commit()
        except Exception as exc:
            await _send_error(websocket, "ACTION_FAILED", str(exc), message.request_id)
            return

    if result is None:
        await _send_waiting(character_id, battle_session, websocket, message.request_id)
    else:
        await _send_turn_result(character_id, battle_session, result, websocket, message.request_id)
        # Restart turn timer if battle continues, cancel if ended
        turn_timer = getattr(websocket.app.state, "turn_timer", None)
        if turn_timer is not None and isinstance(battle_session, BattleSession):
            if result.battle_ended:
                turn_timer.cancel(battle_session.battle_id)
            else:
                turn_timer.start(battle_session.battle_id)


async def _handle_forfeit(
    character_id: UUID,
    message: WSMessage,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    battle_session = battle_session_manager.get_session_for_character(character_id)
    event_bus = websocket.app.state.event_bus

    async with container() as request_scope:
        session = await request_scope.get(AsyncSession)
        try:
            result = await battle_service.forfeit_battle(session, battle_session_manager, event_bus, character_id)
            await session.commit()
        except Exception as exc:
            await _send_error(websocket, "FORFEIT_FAILED", str(exc), message.request_id)
            return

    # Cancel turn timer
    turn_timer = getattr(websocket.app.state, "turn_timer", None)
    if turn_timer is not None and battle_session is not None:
        turn_timer.cancel(battle_session.battle_id)

    forfeit_payload: dict[str, object] = {
        "battle_id": str(result.id),
        "status": result.status,
        "winner_character_id": str(result.winner_character_id) if result.winner_character_id else None,
    }
    forfeit_msg = WSResponse(
        type="battle.forfeit_result",
        payload=forfeit_payload,
        request_id=message.request_id,
    )
    await websocket.send_text(forfeit_msg.model_dump_json())

    # Notify opponent
    if battle_session is not None:
        opponent_id = (
            battle_session.opponent_id if character_id == battle_session.initiator_id else battle_session.initiator_id
        )
        if opponent_id is not None:
            await connection_manager.send_to(
                opponent_id,
                WSResponse(type="battle.opponent_forfeit", payload=forfeit_payload),
            )


async def _handle_run(
    character_id: UUID,
    message: WSMessage,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    async with container() as request_scope:
        session = await request_scope.get(AsyncSession)
        try:
            success, escape_chance = await battle_service.attempt_run(session, battle_session_manager, character_id)
            if success:
                await session.commit()
        except Exception as exc:
            await _send_error(websocket, "RUN_FAILED", str(exc), message.request_id)
            return

    run_msg = WSResponse(
        type="battle.escape_result",
        payload={"success": success, "escape_chance": escape_chance},
        request_id=message.request_id,
    )
    await websocket.send_text(run_msg.model_dump_json())


# ── Helpers ──


async def _send_waiting(
    character_id: UUID,
    battle_session: object | None,
    websocket: WebSocket,
    request_id: str | None,
) -> None:
    waiting_payload: dict[str, object] = {"message": "Waiting for opponent action"}
    if isinstance(battle_session, BattleSession):
        waiting_payload["battle_id"] = str(battle_session.battle_id)

    waiting_msg = WSResponse(
        type="battle.waiting",
        payload=waiting_payload,
        request_id=request_id,
    )
    await websocket.send_text(waiting_msg.model_dump_json())

    if isinstance(battle_session, BattleSession):
        opponent_id = (
            battle_session.opponent_id if character_id == battle_session.initiator_id else battle_session.initiator_id
        )
        if opponent_id is not None:
            await connection_manager.send_to(
                opponent_id,
                WSResponse(
                    type="battle.opponent_ready",
                    payload={"battle_id": str(battle_session.battle_id)},
                ),
            )


async def _send_turn_result(
    character_id: UUID,
    battle_session: object | None,
    result: object,
    websocket: WebSocket,
    request_id: str | None,
) -> None:

    if not isinstance(result, TurnResult):
        return

    turn_number = 0
    opponent_id: UUID | None = None
    battle_id_str: str | None = None
    is_initiator = True
    if isinstance(battle_session, BattleSession):
        turn_number = battle_session.turn_number
        battle_id_str = str(battle_session.battle_id)
        is_initiator = character_id == battle_session.initiator_id
        opponent_id = battle_session.opponent_id if is_initiator else battle_session.initiator_id

    base_payload: dict[str, object] = {
        "turn_number": turn_number,
        "battle_id": battle_id_str,
        "events": [e.to_dict() for e in result.events],
        "battle_ended": result.battle_ended,
        "winner_character_id": str(result.winner_character_id) if result.winner_character_id else None,
    }

    # Build personalized creature HP payloads
    if isinstance(battle_session, BattleSession):
        initiator_hp = _build_creature_hp_payload(battle_session.initiator_state)
        opponent_hp = _build_creature_hp_payload(battle_session.opponent_state)

        submitter_payload = {
            **base_payload,
            "your_creature": initiator_hp if is_initiator else opponent_hp,
            "opponent_creature": opponent_hp if is_initiator else initiator_hp,
        }
        opponent_payload = {
            **base_payload,
            "your_creature": opponent_hp if is_initiator else initiator_hp,
            "opponent_creature": initiator_hp if is_initiator else opponent_hp,
        }
    else:
        submitter_payload = base_payload
        opponent_payload = base_payload

    await websocket.send_text(
        WSResponse(
            type="battle.turn_result",
            payload=submitter_payload,
            request_id=request_id,
        ).model_dump_json()
    )

    if opponent_id is not None:
        await connection_manager.send_to(
            opponent_id,
            WSResponse(type="battle.turn_result", payload=opponent_payload),
        )

    if result.battle_ended:
        end_payload: dict[str, object] = {
            "winner_character_id": str(result.winner_character_id) if result.winner_character_id else None,
            "reason": "knockout",
            "battle_id": battle_id_str,
        }
        end_msg = WSResponse(type="battle.end", payload=end_payload)
        await websocket.send_text(end_msg.model_dump_json())
        if opponent_id is not None:
            await connection_manager.send_to(opponent_id, end_msg)


async def _send_error(
    websocket: WebSocket,
    error_code: str,
    detail: str,
    request_id: str | None = None,
) -> None:
    msg = WSResponse(
        type="error",
        payload={"code": error_code, "detail": detail},
        request_id=request_id,
        error=True,
    )
    try:
        await websocket.send_text(msg.model_dump_json())
    except Exception:
        logger.opt(exception=True).debug("Failed to send WS error message")


async def send_battle_start(
    battle_result: BattleStartResult,
    initiator_char_id: UUID,
    opponent_char_id: UUID,
    session: AsyncSession,
) -> None:
    """Send personalized battle.start WS messages to both participants."""

    bs = battle_session_manager.get_session(battle_result.battle.id)
    if bs is None:
        return

    for char_id in (initiator_char_id, opponent_char_id):
        if not connection_manager.is_connected(char_id):
            continue
        payload = await battle_service.build_battle_state_payload(
            session,
            bs,
            char_id,
            entry_events=battle_result.entry_events,
        )
        await connection_manager.send_to(
            char_id,
            WSResponse(type="battle.start", payload=payload),
        )
