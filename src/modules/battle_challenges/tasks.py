from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from loguru import logger

from src.config import settings
from src.db.session import AsyncSessionMaker
from src.modules.battle_challenges.repositories import BattleChallengeRepository
from src.modules.bot.notifications import update_challenge_to_expired

if TYPE_CHECKING:
    from aiogram import Bot

EXPIRE_INTERVAL_SECONDS = 60


async def expire_challenges_loop(bot: Bot | None) -> None:
    """Periodically expire stale battle challenges."""
    while True:
        try:
            await _expire_challenges(bot)
        except Exception:
            logger.exception("Error in expire_challenges task")
        await asyncio.sleep(EXPIRE_INTERVAL_SECONDS)


async def _expire_challenges(bot: Bot | None) -> None:
    # DB work — release session before Telegram calls
    async with AsyncSessionMaker() as session:
        repo = BattleChallengeRepository(session)
        expired_count, inline_message_ids = await repo.expire_stale(datetime.now(tz=UTC))
        await session.commit()

    if expired_count:
        logger.info("Expired {} stale battle challenges", expired_count)

    # Telegram notifications
    if bot and inline_message_ids:
        bot_username = settings.telegram.bot_username
        for msg_id in inline_message_ids:
            await update_challenge_to_expired(bot, msg_id, bot_username)
