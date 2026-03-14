from __future__ import annotations

from typing import TYPE_CHECKING

from loguru import logger

from src.modules.bot.keyboards import (
    accept_battle_keyboard_by_telegram_id,
    completed_keyboard,
    expired_keyboard,
    fighting_keyboard,
)

if TYPE_CHECKING:
    import uuid

    from aiogram import Bot


async def update_challenge_to_expired(bot: Bot, inline_message_id: str, bot_username: str) -> None:
    try:
        await bot.edit_message_reply_markup(
            inline_message_id=inline_message_id,
            reply_markup=expired_keyboard(bot_username),
        )
    except Exception:
        logger.exception("Failed to update inline message to expired state")


async def update_challenge_to_fighting(bot: Bot, inline_message_id: str, deep_link_url: str) -> None:
    try:
        await bot.edit_message_reply_markup(
            inline_message_id=inline_message_id,
            reply_markup=fighting_keyboard(deep_link_url),
        )
    except Exception:
        logger.exception("Failed to update inline message to fighting state")


async def update_challenge_to_completed(bot: Bot, inline_message_id: str, bot_username: str) -> None:
    try:
        await bot.edit_message_reply_markup(
            inline_message_id=inline_message_id,
            reply_markup=completed_keyboard(bot_username),
        )
    except Exception:
        logger.exception("Failed to update inline message to completed state")


async def update_challenge_applicant_count(
    bot: Bot,
    inline_message_id: str,
    telegram_id: int,
    count: int,
) -> None:
    try:
        await bot.edit_message_reply_markup(
            inline_message_id=inline_message_id,
            reply_markup=accept_battle_keyboard_by_telegram_id(telegram_id, count),
        )
    except Exception:
        logger.exception("Failed to update inline message applicant count")


async def notify_accepted_applicant(
    bot: Bot,  # noqa: ARG001
    applicant_user_id: uuid.UUID,
    challenge_id: uuid.UUID,
    bot_username: str,  # noqa: ARG001
) -> None:
    """Notify accepted applicant — needs telegram_id lookup in the caller."""
    logger.info(
        "Accepted applicant notification: user_id={}, challenge_id={}",
        applicant_user_id,
        challenge_id,
    )


async def notify_declined_applicants(
    bot: Bot,  # noqa: ARG001
    declined_user_ids: list[uuid.UUID],
    challenge_id: uuid.UUID,
) -> None:
    """Notify declined applicants — needs telegram_id lookup in the caller."""
    if not declined_user_ids:
        return
    logger.info(
        "Declined applicants notification: user_ids={}, challenge_id={}",
        declined_user_ids,
        challenge_id,
    )
