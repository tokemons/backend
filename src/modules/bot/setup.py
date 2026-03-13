from __future__ import annotations

from aiogram import Bot, Dispatcher, Router
from loguru import logger

from src.config import settings
from src.modules.bot.handlers.callback_query import register_callback_handlers
from src.modules.bot.handlers.inline_query import register_inline_handlers


def create_bot() -> Bot | None:
    token = settings.telegram.bot_token.get_secret_value()
    if not token:
        logger.info("Telegram bot token not configured, skipping bot setup")
        return None
    return Bot(token=token)


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    inline_router = Router(name="inline_query")
    callback_router = Router(name="callback_query")
    register_inline_handlers(inline_router)
    register_callback_handlers(callback_router)
    dp.include_router(inline_router)
    dp.include_router(callback_router)
    return dp


async def on_startup(bot: Bot) -> None:
    webhook_url = settings.telegram.webhook_url
    if not webhook_url:
        logger.warning("Telegram webhook URL not configured, skipping webhook setup")
        return

    secret = settings.telegram.webhook_secret.get_secret_value()
    await bot.set_webhook(
        url=webhook_url,
        secret_token=secret or None,
        drop_pending_updates=True,
    )
    logger.info("Telegram webhook set: {}", webhook_url)


async def on_shutdown(bot: Bot) -> None:
    # NOTE: do NOT call bot.delete_webhook() here.
    # During rolling updates the old pod's shutdown races with the new pod's
    # startup, and delete_webhook would remove the webhook the new pod just set.
    try:
        await bot.session.close()
    except Exception:
        logger.exception("Failed to close bot session")
