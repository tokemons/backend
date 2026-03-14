from __future__ import annotations

import io
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw, ImageFont

if TYPE_CHECKING:
    from src.modules.bot.dto import ChallengeCardData

CARD_WIDTH = 600
CARD_HEIGHT = 320
SPRITE_SIZE = 160
SPRITE_X = 400
SPRITE_Y = 80

_ASSETS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "assets"
_BG_PATH = _ASSETS_DIR / "img" / "tokemons-bg-image.png"
_FONT_BOLD_PATH = _ASSETS_DIR / "fonts" / "JetBrainsMono-Bold.ttf"
_FONT_MEDIUM_PATH = _ASSETS_DIR / "fonts" / "JetBrainsMono-Medium.ttf"
_FONT_REGULAR_PATH = _ASSETS_DIR / "fonts" / "JetBrainsMono-Regular.ttf"


def compose_card(data: ChallengeCardData, sprite_bytes: bytes | None) -> bytes:
    """Compose a challenge card PNG from data + optional sprite."""
    template = _load_template()
    card = template.copy()
    if sprite_bytes:
        _paste_sprite(card, sprite_bytes)
    _draw_text(card, data)
    return _render_png(card)


def _load_template() -> Image.Image:
    """Load background template or generate a dark gradient placeholder."""
    if _BG_PATH.exists():
        return Image.open(_BG_PATH).convert("RGBA").resize((CARD_WIDTH, CARD_HEIGHT))

    img = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT))
    draw = ImageDraw.Draw(img)
    for y in range(CARD_HEIGHT):
        ratio = y / CARD_HEIGHT
        r = int(20 + 15 * ratio)
        g = int(20 + 10 * ratio)
        b = int(40 + 30 * ratio)
        draw.line([(0, y), (CARD_WIDTH, y)], fill=(r, g, b, 255))
    return img


def _paste_sprite(card: Image.Image, sprite_bytes: bytes) -> None:
    """Paste creature sprite onto the right area of the card."""
    sprite = Image.open(io.BytesIO(sprite_bytes)).convert("RGBA")
    sprite = sprite.resize((SPRITE_SIZE, SPRITE_SIZE), Image.Resampling.LANCZOS)
    card.paste(sprite, (SPRITE_X, SPRITE_Y), sprite)


def _load_font(path: Path, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load custom font or fall back to default."""
    if path.exists():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size)


def _draw_text(card: Image.Image, data: ChallengeCardData) -> None:
    """Draw challenger info text on the left area of the card."""
    draw = ImageDraw.Draw(card)

    title_font = _load_font(_FONT_BOLD_PATH, 28)
    label_font = _load_font(_FONT_REGULAR_PATH, 20)
    value_font = _load_font(_FONT_MEDIUM_PATH, 22)

    draw.text((30, 30), "Battle Challenge", font=title_font, fill=(255, 215, 0, 255))

    # Challenger name
    draw.text((30, 90), "Challenger", font=label_font, fill=(180, 180, 200, 255))
    draw.text((30, 115), data.display_name, font=value_font, fill=(255, 255, 255, 255))

    # Lead creature
    draw.text((30, 165), "Lead Creature", font=label_font, fill=(180, 180, 200, 255))
    species_text = data.species_name
    if data.is_shiny:
        species_text += " \u2728"
    draw.text((30, 190), species_text, font=value_font, fill=(255, 255, 255, 255))

    # Level
    draw.text((30, 240), f"Lv. {data.creature_level}", font=value_font, fill=(100, 220, 255, 255))


def _render_png(card: Image.Image) -> bytes:
    """Render the card to PNG bytes."""
    buf = io.BytesIO()
    card.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
