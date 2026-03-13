from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from aiogram import F
from loguru import logger

from src.config import settings
from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.db.session import AsyncSessionMaker
from src.modules.battle_challenges.services import apply_to_challenge, resolve_user_by_telegram_id
from src.modules.bot.constants import CALLBACK_ACCEPT_BATTLE

if TYPE_CHECKING:
    from aiogram import Router
    from aiogram.types import CallbackQuery

_ERROR_MESSAGES: dict[type[Exception], str] = {
    ConflictError: "Already applied!",
    NotFoundError: "Challenge expired or not found",
}


def register_callback_handlers(router: Router) -> None:
    """Register callback query handlers on the given router."""

    @router.callback_query(F.data.startswith(CALLBACK_ACCEPT_BATTLE))
    async def handle_accept_battle(callback: CallbackQuery) -> None:
        if callback.data is None:
            return

        challenge_id_str = callback.data.removeprefix(CALLBACK_ACCEPT_BATTLE)
        try:
            challenge_id = uuid.UUID(challenge_id_str)
        except ValueError:
            await callback.answer("Invalid challenge", show_alert=True)
            return

        message = await _process_accept(callback, challenge_id)
        await callback.answer(message, show_alert=message != "Request sent! Wait for the challenger.")


async def _process_accept(callback: CallbackQuery, challenge_id: uuid.UUID) -> str:
    telegram_id = callback.from_user.id

    async with AsyncSessionMaker() as session:
        user = await resolve_user_by_telegram_id(session, telegram_id)

        if user is None:
            bot_username = settings.telegram.bot_username
            return f"You need to register first! Open: https://t.me/{bot_username}/game?startapp=register"

        try:
            await apply_to_challenge(session, challenge_id, user.id)
            await session.commit()
        except ValidationError as e:
            return e.detail
        except (ConflictError, NotFoundError) as e:
            return _ERROR_MESSAGES.get(type(e), e.detail)
        except Exception:
            logger.exception("Failed to apply to challenge {}", challenge_id)
            return "Something went wrong"

    return "Request sent! Wait for the challenger."
