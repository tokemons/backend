from __future__ import annotations

import httpx
from fastapi import APIRouter
from fastapi.responses import Response
from loguru import logger

from src.config import settings
from src.db.session import AsyncSessionMaker
from src.modules.bot.challenge_card import compose_card
from src.modules.bot.dto import ChallengeCardData
from src.modules.bot.services import get_challenge_card_data

challenge_card_router = APIRouter(prefix="/bot", tags=["bot"])

_CACHE_CONTROL = "public, max-age=300"
_FALLBACK_DATA = ChallengeCardData(
    display_name="Trainer",
    creature_level=1,
    species_name="???",
    species_slug="unknown",
    sprite_url=None,
    is_shiny=False,
)


@challenge_card_router.get("/challenge-card/{telegram_id}")
async def get_challenge_card(telegram_id: int) -> Response:
    """Generate a challenge card image for the given Telegram user."""
    async with AsyncSessionMaker() as session:
        card_data = await get_challenge_card_data(session, telegram_id)

    data = card_data or _FALLBACK_DATA

    sprite_bytes: bytes | None = None
    if data.sprite_url:
        sprite_bytes = await _fetch_sprite(data.sprite_url)

    image_bytes = compose_card(data, sprite_bytes)

    return Response(
        content=image_bytes,
        media_type="image/png",
        headers={"Cache-Control": _CACHE_CONTROL},
    )


async def _fetch_sprite(url: str) -> bytes | None:
    """Fetch sprite image bytes from URL."""
    base = settings.sprites.base_url.rstrip("/")
    full_url = f"{base}/{url.lstrip('/')}" if base and not url.startswith("http") else url

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(full_url)
            resp.raise_for_status()
            return resp.content
    except Exception:
        logger.warning("Failed to fetch sprite from {}", full_url)
        return None
