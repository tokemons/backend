from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from aiogram import F
from loguru import logger

from src.config import settings
from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.db.session import AsyncSessionMaker
from src.modules.battle_challenges.repositories import BattleChallengeApplicantRepository
from src.modules.battle_challenges.services import (
    apply_to_challenge,
    find_or_create_challenge,
    resolve_user_by_telegram_id,
    set_inline_message_id,
)
from src.modules.bot.constants import CALLBACK_ACCEPT_BATTLE, CALLBACK_ACCEPT_BATTLE_TG
from src.modules.bot.notifications import update_challenge_applicant_count

if TYPE_CHECKING:
    from aiogram import Router
    from aiogram.types import CallbackQuery
    from sqlalchemy.ext.asyncio import AsyncSession


def register_callback_handlers(router: Router) -> None:
    """Register callback query handlers on the given router."""

    @router.callback_query(F.data.startswith(CALLBACK_ACCEPT_BATTLE))
    async def handle_accept_battle(callback: CallbackQuery) -> None:
        if callback.data is None:
            return

        # Route: accept_battle:tg:<telegram_id> (lazy challenge creation)
        if callback.data.startswith(CALLBACK_ACCEPT_BATTLE_TG):
            challenger_tg_str = callback.data.removeprefix(CALLBACK_ACCEPT_BATTLE_TG)
            try:
                challenger_telegram_id = int(challenger_tg_str)
            except ValueError:
                await callback.answer("Invalid challenge", show_alert=True)
                return
            message = await _process_accept_by_telegram_id(callback, challenger_telegram_id)
        else:
            # Route: accept_battle:<challenge_uuid>
            challenge_id_str = callback.data.removeprefix(CALLBACK_ACCEPT_BATTLE)
            try:
                challenge_id = uuid.UUID(challenge_id_str)
            except ValueError:
                await callback.answer("Invalid challenge", show_alert=True)
                return
            message = await _process_accept(callback, challenge_id)

        await callback.answer(message, show_alert=message != "Request sent! Wait for the challenger.")


async def _process_accept_by_telegram_id(callback: CallbackQuery, challenger_telegram_id: int) -> str:
    """Handle accept when we only have the challenger's telegram_id (lazy flow)."""
    applicant_telegram_id = callback.from_user.id

    if applicant_telegram_id == challenger_telegram_id:
        return "Cannot apply to your own challenge"

    async with AsyncSessionMaker() as session:
        result = await _resolve_and_apply(
            session,
            applicant_telegram_id,
            challenger_telegram_id,
            callback.inline_message_id,
        )
        if isinstance(result, str):
            return result

        challenge_id = result

    # Update inline button with applicant count (fire-and-forget)
    if callback.inline_message_id and callback.bot and challenge_id is not None:
        async with AsyncSessionMaker() as session:
            applicant_repo = BattleChallengeApplicantRepository(session)
            count = await applicant_repo.count_pending_applicants(challenge_id)
        await update_challenge_applicant_count(
            callback.bot,
            callback.inline_message_id,
            challenger_telegram_id,
            count,
            bot_username=settings.telegram.bot_username,
        )

    return "Request sent! Wait for the challenger."


async def _resolve_and_apply(
    session: AsyncSession,
    applicant_telegram_id: int,
    challenger_telegram_id: int,
    inline_message_id: str | None = None,
) -> str | uuid.UUID | None:
    """Resolve users, find/create challenge, and apply.

    Return error message (str) or challenge_id (UUID) on success, None if apply succeeded but no challenge_id.
    """
    applicant_user = await resolve_user_by_telegram_id(session, applicant_telegram_id)
    if applicant_user is None:
        bot_username = settings.telegram.bot_username
        return f"You need to register first! Open: https://t.me/{bot_username}/game?startapp=register"

    challenger_user = await resolve_user_by_telegram_id(session, challenger_telegram_id)
    if challenger_user is None:
        return "Challenger is not registered"

    try:
        challenge = await find_or_create_challenge(
            session,
            challenger_id=challenger_user.id,
            ttl_minutes=settings.telegram.challenge_ttl_minutes,
        )
    except ValidationError as e:
        return e.detail
    except Exception:
        logger.exception("Failed to find/create challenge for tg user {}", challenger_telegram_id)
        return "Something went wrong"

    # Capture inline_message_id on the challenge
    if inline_message_id:
        await set_inline_message_id(session, challenge.id, inline_message_id)

    error = await _try_apply(session, challenge.id, applicant_user.id)
    if error is not None:
        return error

    return challenge.id


async def _try_apply(session: AsyncSession, challenge_id: uuid.UUID, applicant_id: uuid.UUID) -> str | None:
    """Try to apply to a challenge. Return error message or None on success."""
    try:
        await apply_to_challenge(session, challenge_id, applicant_id)
        await session.commit()
    except ValidationError as e:
        return e.detail
    except (ConflictError, NotFoundError) as e:
        return _ERROR_MESSAGES.get(type(e), e.detail)
    except Exception:
        logger.exception("Failed to apply to challenge {}", challenge_id)
        return "Something went wrong"
    return None


_ERROR_MESSAGES: dict[type[Exception], str] = {
    ConflictError: "Already applied!",
    NotFoundError: "Challenge expired or not found",
}


async def _process_accept(callback: CallbackQuery, challenge_id: uuid.UUID) -> str:
    telegram_id = callback.from_user.id

    async with AsyncSessionMaker() as session:
        user = await resolve_user_by_telegram_id(session, telegram_id)

        if user is None:
            bot_username = settings.telegram.bot_username
            return f"You need to register first! Open: https://t.me/{bot_username}/game?startapp=register"

        error = await _try_apply(session, challenge_id, user.id)
        if error is not None:
            return error

    return "Request sent! Wait for the challenger."
