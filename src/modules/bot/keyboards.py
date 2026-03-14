from __future__ import annotations

from typing import TYPE_CHECKING

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from src.modules.bot.constants import (
    BUTTON_ACCEPT_TEXT,
    BUTTON_COMPLETED_TEXT,
    BUTTON_EXPIRED_TEXT,
    BUTTON_FIGHTING_TEXT,
    CALLBACK_ACCEPT_BATTLE,
    CALLBACK_ACCEPT_BATTLE_TG,
)

if TYPE_CHECKING:
    import uuid


def expired_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=BUTTON_EXPIRED_TEXT,
                    url=f"https://t.me/{bot_username}/game",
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
                ),
            ],
        ],
    )


def accept_battle_keyboard(challenge_id: uuid.UUID) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=BUTTON_ACCEPT_TEXT,
                    callback_data=f"{CALLBACK_ACCEPT_BATTLE}{challenge_id}",
                ),
            ],
        ],
    )


def accept_battle_keyboard_by_telegram_id(telegram_id: int, count: int | None = None) -> InlineKeyboardMarkup:
    text = f"{BUTTON_ACCEPT_TEXT} [{count}]" if count else BUTTON_ACCEPT_TEXT
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=text,
                    callback_data=f"{CALLBACK_ACCEPT_BATTLE_TG}{telegram_id}",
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
                ),
            ],
        ],
    )
