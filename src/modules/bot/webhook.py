from __future__ import annotations

from aiogram.types import Update
from fastapi import APIRouter, Request, Response, status
from loguru import logger

from src.config import settings
from src.modules.bot.state import get_bot, get_dispatcher

bot_webhook_router = APIRouter(prefix="/bot", tags=["bot"])


@bot_webhook_router.post("/webhook")
async def telegram_webhook(request: Request) -> Response:
    # Verify webhook secret
    expected_secret = settings.telegram.webhook_secret.get_secret_value()
    if expected_secret:
        header_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if header_secret != expected_secret:
            return Response(status_code=status.HTTP_403_FORBIDDEN)

    bot = get_bot(request.app)
    dp = get_dispatcher(request.app)

    if bot is None or dp is None:
        logger.warning("Bot or dispatcher not configured")
        return Response(status_code=status.HTTP_200_OK)

    try:
        body = await request.json()
        update = Update.model_validate(body, context={"bot": bot})
        await dp.feed_update(bot, update)
    except Exception:
        logger.exception("Error processing telegram webhook update")

    return Response(status_code=status.HTTP_200_OK)
