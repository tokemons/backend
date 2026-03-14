from __future__ import annotations

from typing import TYPE_CHECKING

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from src.modules.bot.constants import (
    BUTTON_COMPLETED_TEXT,
    BUTTON_EXPIRED_TEXT,
    BUTTON_FIGHTING_TEXT,
    BUTTON_OPEN_GAME_TEXT,
    BUTTON_REQUEST_TEXT,
    CALLBACK_ACCEPT_BATTLE,
    CALLBACK_ACCEPT_BATTLE_TG,
)

if TYPE_CHECKING:
    import uuid


def challenge_keyboard(
    telegram_id: int,
    bot_username: str,
    count: int | None = None,
) -> InlineKeyboardMarkup:
    text = f"{BUTTON_REQUEST_TEXT} [{count}]" if count else BUTTON_REQUEST_TEXT
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=text,
                    callback_data=f"{CALLBACK_ACCEPT_BATTLE_TG}{telegram_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=BUTTON_OPEN_GAME_TEXT,
                    url=f"https://t.me/{bot_username}/game",
                    style="primary",
                ),
            ],
        ],
    )


def accept_battle_keyboard(challenge_id: uuid.UUID) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=BUTTON_REQUEST_TEXT,
                    callback_data=f"{CALLBACK_ACCEPT_BATTLE}{challenge_id}",
                ),
            ],
        ],
    )


def accept_battle_keyboard_by_telegram_id(
    telegram_id: int,
    bot_username: str,
    count: int | None = None,
) -> InlineKeyboardMarkup:
    return challenge_keyboard(telegram_id, bot_username, count)


def expired_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=BUTTON_EXPIRED_TEXT,
                    url=f"https://t.me/{bot_username}/game",
                    style="danger",
                ),
            ],
        ],
    )


def completed_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=BUTTON_COMPLETED_TEXT,
                    url=f"https://t.me/{bot_username}/game",
                    style="success",
                ),
            ],
        ],
    )


def fighting_keyboard(deep_link_url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=BUTTON_FIGHTING_TEXT,
                    url=deep_link_url,
                    style="primary",
                ),
            ],
        ],
    )
