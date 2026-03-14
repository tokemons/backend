from __future__ import annotations

from typing import TYPE_CHECKING

from aiogram.types import (
    InlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultPhoto,
    InputTextMessageContent,
)

from src.config import settings
from src.db.session import AsyncSessionMaker
from src.modules.bot.constants import INLINE_BATTLE_RESULT_ID
from src.modules.bot.keyboards import accept_battle_keyboard_by_telegram_id, challenge_keyboard
from src.modules.bot.services import get_challenge_card_data

if TYPE_CHECKING:
    from aiogram import Router

    from src.modules.bot.dto import ChallengeCardData


def register_inline_handlers(router: Router) -> None:
    """Register inline query handlers on the given router."""

    @router.inline_query()
    async def handle_inline_query(query: InlineQuery) -> None:
        query_text = query.query.strip().lower()
        if query_text not in ("", "battle"):
            await query.answer([], cache_time=1, is_personal=True)
            return

        bot_username = settings.telegram.bot_username
        public_base_url = settings.telegram.public_base_url

        card_data = await _load_card_data(query.from_user.id)

        inline_result: InlineQueryResultPhoto | InlineQueryResultArticle
        if card_data and public_base_url:
            inline_result = _build_photo_result(card_data, query.from_user.id, bot_username, public_base_url)
        else:
            inline_result = _build_article_fallback(query.from_user.id, bot_username)

        await query.answer([inline_result], cache_time=1, is_personal=True)


async def _load_card_data(telegram_id: int) -> ChallengeCardData | None:
    """Load challenge card data for the given Telegram user."""
    async with AsyncSessionMaker() as session:
        return await get_challenge_card_data(session, telegram_id)


def _build_photo_result(
    data: ChallengeCardData,
    telegram_id: int,
    bot_username: str,
    public_base_url: str,
) -> InlineQueryResultPhoto:
    """Build a rich photo inline result with HTML caption."""
    image_url = f"{public_base_url}/bot/challenge-card/{telegram_id}"

    species_link = (
        f'<a href="https://t.me/{bot_username}/game?startapp=species_{data.species_slug}">{data.species_name}</a>'
    )
    caption_lines = [
        f"\u2694\ufe0f <b>{data.display_name}</b> challenges you to battle!",
        "",
        f"\ud83d\udc3e Lead: <b>{species_link}</b> Lv.{data.creature_level}",
        "",
        f'<a href="https://t.me/{bot_username}/game">Open Tokemons</a> to prepare your team',
    ]

    return InlineQueryResultPhoto(
        id=INLINE_BATTLE_RESULT_ID,
        photo_url=image_url,
        thumbnail_url=image_url,
        photo_width=600,
        photo_height=320,
        caption="\n".join(caption_lines),
        parse_mode="HTML",
        reply_markup=challenge_keyboard(telegram_id, bot_username),
    )


def _build_article_fallback(telegram_id: int, bot_username: str) -> InlineQueryResultArticle:
    """Build a plain-text article result as fallback."""
    return InlineQueryResultArticle(
        id=INLINE_BATTLE_RESULT_ID,
        title="Battle Request",
        description="Challenge someone to a Tokemons battle!",
        thumbnail_url=settings.telegram.challenge_preview_image_url or None,
        input_message_content=InputTextMessageContent(
            message_text="A Tokemons battle challenge has been issued! Tap the button below to accept.",
        ),
        reply_markup=accept_battle_keyboard_by_telegram_id(telegram_id, bot_username),
    )
