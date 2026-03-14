import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.battles.dto import (
    ActionStatus,
    BattleActionResponseDTO,
    BattleListDTO,
    BattleReadDTO,
    BattleStartRequestDTO,
    BattleStateDTO,
    BattleTurnReadDTO,
    EscapeResultDTO,
    SubmitActionDTO,
    TurnResultDTO,
)
from src.modules.battles.services import battle_service
from src.modules.battles.services.session_manager import battle_session_manager
from src.modules.characters.services import get_character_for_user

router = APIRouter(prefix="/battles", tags=["battles"], route_class=AuthAwareDishkaRoute)


@router.get("/history")
async def get_battle_history(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[BattleListDTO]:
    character = await get_character_for_user(session, user)
    result = await battle_service.get_battle_history(session, character.id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.post("/start")
async def start_battle(
    body: BattleStartRequestDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> BattleReadDTO:
    character = await get_character_for_user(session, user)
    result = await battle_service.start_battle(
        session,
        battle_session_manager,
        initiator_character_id=character.id,
        initiator_creature_id=body.initiator_creature_id,
        opponent_creature_id=body.opponent_creature_id,
        battle_type=body.battle_type,
        opponent_character_id=body.opponent_character_id,
        map_id=body.map_id,
    )
    await session.commit()
    return result.battle


@router.post("/{battle_id}/action")
async def submit_action(
    battle_id: uuid.UUID,  # noqa: ARG001
    body: SubmitActionDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    request: Request,
) -> BattleActionResponseDTO:
    character = await get_character_for_user(session, user)
    # Capture session ref before submit (session may be removed if battle ends)
    battle_session = battle_session_manager.get_session_for_character(character.id)
    event_bus = request.app.state.event_bus
    turn_result = await battle_service.submit_action(session, battle_session_manager, event_bus, character.id, body)
    await session.commit()
    if turn_result is not None:
        return BattleActionResponseDTO(
            status=ActionStatus.RESOLVED,
            turn_result=TurnResultDTO(
                turn_number=battle_session.turn_number if battle_session else 0,
                events=[e.to_dict() for e in turn_result.events],
                battle_ended=turn_result.battle_ended,
                winner_character_id=turn_result.winner_character_id,
            ),
        )
    return BattleActionResponseDTO(status=ActionStatus.WAITING)


@router.post("/{battle_id}/forfeit")
async def forfeit_battle(
    battle_id: uuid.UUID,  # noqa: ARG001
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    request: Request,
) -> BattleReadDTO:
    character = await get_character_for_user(session, user)
    event_bus = request.app.state.event_bus
    result = await battle_service.forfeit_battle(session, battle_session_manager, event_bus, character.id)
    await session.commit()
    return result


@router.post("/{battle_id}/run")
async def attempt_run(
    battle_id: uuid.UUID,  # noqa: ARG001
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> EscapeResultDTO:
    character = await get_character_for_user(session, user)
    success, escape_chance = await battle_service.attempt_run(session, battle_session_manager, character.id)
    if success:
        await session.commit()
    return EscapeResultDTO(success=success, escape_chance=escape_chance)


@router.get("/{battle_id}/state")
async def get_battle_state(
    battle_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> BattleStateDTO:
    from src.core.exceptions import NotFoundError  # noqa: PLC0415

    character = await get_character_for_user(session, user)
    battle_session = battle_session_manager.get_session(battle_id)
    if battle_session is None:
        msg = "No active battle session found"
        raise NotFoundError(msg)

    if character.id not in (battle_session.initiator_id, battle_session.opponent_id):
        msg = "Battle not found"
        raise NotFoundError(msg)

    payload = await battle_service.build_battle_state_payload(session, battle_session, character.id)
    return BattleStateDTO.model_validate(payload)


@router.get("/{battle_id}")
async def get_battle_details(
    battle_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> BattleReadDTO:
    character = await get_character_for_user(session, user)
    return await battle_service.get_battle_details(session, battle_id, character.id)


@router.get("/{battle_id}/turns")
async def get_battle_turns(
    battle_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[BattleTurnReadDTO]:
    character = await get_character_for_user(session, user)
    turns = await battle_service.get_battle_turns(session, battle_id, character.id)
    return list(turns)
