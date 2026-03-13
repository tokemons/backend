from __future__ import annotations

from typing import TYPE_CHECKING

from aiogram.types import (
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
)

from src.config import settings
from src.modules.bot.constants import INLINE_BATTLE_RESULT_ID
from src.modules.bot.keyboards import accept_battle_keyboard_by_telegram_id

if TYPE_CHECKING:
    from aiogram import Router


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
            reply_markup=accept_battle_keyboard_by_telegram_id(query.from_user.id),
        )
        await query.answer([result], cache_time=1, is_personal=True)
