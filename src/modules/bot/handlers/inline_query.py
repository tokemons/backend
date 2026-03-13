from __future__ import annotations

from typing import TYPE_CHECKING

from aiogram.types import (
    ChosenInlineResult,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
)
from loguru import logger

from src.config import settings
from src.db.session import AsyncSessionMaker
from src.modules.battle_challenges.services import create_challenge, resolve_user_by_telegram_id
from src.modules.bot.constants import INLINE_BATTLE_RESULT_ID
from src.modules.bot.keyboards import accept_battle_keyboard

if TYPE_CHECKING:
    from aiogram import Bot, Router


def register_inline_handlers(router: Router) -> None:
    """Register inline query handlers on the given router."""

    @router.inline_query()
    async def handle_inline_query(query: InlineQuery) -> None:
        query_text = query.query.strip().lower()
        if query_text not in ("", "battle"):
            await query.answer([], cache_time=1, is_personal=True)
            return

        result = InlineQueryResultArticle(
            id=INLINE_BATTLE_RESULT_ID,
            title="Battle Request",
            description="Challenge someone to a Tokemons battle!",
            thumbnail_url=settings.telegram.challenge_preview_image_url or None,
            input_message_content=InputTextMessageContent(
                message_text="A Tokemons battle challenge has been issued! Tap the button below to accept.",
            ),
        )
        await query.answer([result], cache_time=1, is_personal=True)

    @router.chosen_inline_result()
    async def handle_chosen_inline_result(chosen: ChosenInlineResult, bot: Bot) -> None:
        if chosen.inline_message_id is None:
            return

        telegram_id = chosen.from_user.id

        async with AsyncSessionMaker() as session:
            user = await resolve_user_by_telegram_id(session, telegram_id)
            if user is None:
                logger.warning("Inline result from unregistered telegram user: {}", telegram_id)
                return

            try:
                challenge = await create_challenge(
                    session,
                    challenger_id=user.id,
                    ttl_minutes=settings.telegram.challenge_ttl_minutes,
                )
            except Exception:
                logger.exception("Failed to create challenge for user {}", user.id)
                return

            # Save inline_message_id on the challenge
            from sqlalchemy import select

            from src.modules.battle_challenges.models import BattleChallenge

            query = select(BattleChallenge).where(BattleChallenge.id == challenge.id)
            result = await session.execute(query)
            challenge_model = result.scalar_one_or_none()
            if challenge_model is not None:
                challenge_model.inline_message_id = chosen.inline_message_id

            await session.commit()

        try:
            await bot.edit_message_reply_markup(
                inline_message_id=chosen.inline_message_id,
                reply_markup=accept_battle_keyboard(challenge.id),
            )
        except Exception:
            logger.exception("Failed to edit inline message reply markup")
