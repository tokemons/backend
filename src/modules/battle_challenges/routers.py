import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, Request
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import DetailResponse, PaginatedResponse
from src.modules.auth.models import User
from src.modules.battle_challenges.dto import (
    BattleChallengeDetailDTO,
    BattleChallengeListDTO,
    BattleChallengeReadDTO,
)
from src.modules.battle_challenges.services import (
    accept_applicant,
    cancel_challenge,
    get_challenge_detail,
    get_my_challenges,
)

router = APIRouter(prefix="/battle-challenges", tags=["battle-challenges"], route_class=AuthAwareDishkaRoute)


@router.get("/my")
async def list_my_challenges(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[BattleChallengeListDTO]:
    result = await get_my_challenges(session, user.id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{challenge_id}")
async def get_challenge(
    challenge_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> BattleChallengeDetailDTO:
    return await get_challenge_detail(session, challenge_id, user.id)


@router.post("/{challenge_id}/accept/{applicant_id}")
async def accept_challenge_applicant(
    challenge_id: uuid.UUID,
    applicant_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    request: Request,
) -> BattleChallengeReadDTO:
    from src.modules.battle_challenges.services import create_battle_from_challenge
    from src.modules.battles.services.session_manager import battle_session_manager

    challenge_dto, accepted_user_id, declined_user_ids = await accept_applicant(
        session,
        challenge_id,
        applicant_id,
        user.id,
    )

    # Create battle from challenge
    battle_result, initiator_char_id, opponent_char_id = await create_battle_from_challenge(
        session,
        challenge_dto,
        accepted_user_id,
        user,
        battle_session_manager,
    )
    challenge_dto.battle_id = battle_result.battle.id

    await session.commit()

    # Fire-and-forget: WS push battle.start + bot notifications
    _send_battle_start_notification(
        request.app.state.dishka_container, battle_result, initiator_char_id, opponent_char_id
    )
    _send_accept_notifications(request, challenge_dto, accepted_user_id, declined_user_ids)

    return challenge_dto


@router.post("/{challenge_id}/cancel")
async def cancel_challenge_endpoint(
    challenge_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> DetailResponse:
    await cancel_challenge(session, challenge_id, user.id)
    await session.commit()
    return DetailResponse(detail="Challenge cancelled")


def _send_accept_notifications(
    request: Request,
    challenge: BattleChallengeReadDTO,
    accepted_applicant_id: uuid.UUID,
    declined_user_ids: list[uuid.UUID],
) -> None:
    """Fire-and-forget bot notifications after accepting an applicant."""
    import asyncio

    from src.modules.bot.state import get_bot

    bot = get_bot(request.app)
    if bot is None:
        return

    from src.config import settings
    from src.modules.bot.notifications import (
        notify_accepted_applicant,
        notify_declined_applicants,
        update_challenge_to_fighting,
    )

    bot_username = settings.telegram.bot_username

    async def _notify() -> None:
        try:
            if challenge.inline_message_id:
                deep_link_url = f"https://t.me/{bot_username}/game?startapp=battle_{challenge.id}"
                await update_challenge_to_fighting(bot, challenge.inline_message_id, deep_link_url)
            await notify_accepted_applicant(bot, accepted_applicant_id, challenge.id, bot_username)
            await notify_declined_applicants(bot, declined_user_ids, challenge.id)
        except Exception:
            logger.exception("Failed to send battle challenge notifications")

    asyncio.create_task(_notify())  # noqa: RUF006


def _send_battle_start_notification(
    container: object,
    battle_result: object,
    initiator_char_id: uuid.UUID,
    opponent_char_id: uuid.UUID,
) -> None:
    """Fire-and-forget: send battle.start WS push to both players."""
    import asyncio

    async def _push() -> None:
        try:
            from sqlalchemy.ext.asyncio import AsyncSession as _AsyncSession

            from src.modules.battles import ws_handler as battle_ws_handler

            async with container() as scope:  # type: ignore[operator]
                session = await scope.get(_AsyncSession)
                await battle_ws_handler.send_battle_start(
                    battle_result,  # type: ignore[arg-type]
                    initiator_char_id,
                    opponent_char_id,
                    session,
                )
        except Exception:
            logger.exception("Failed to send battle.start WS notification")

    asyncio.create_task(_push())  # noqa: RUF006
