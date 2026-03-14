from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageFont

from src.modules.bot.challenge_card import (
    CARD_HEIGHT,
    CARD_WIDTH,
    _load_font,
    _load_template,
    compose_card,
)
from src.modules.bot.dto import ChallengeCardData


class TestComposeCard:
    def test_returns_png_bytes(self) -> None:
        data = ChallengeCardData(
            display_name="Ash",
            creature_level=42,
            species_name="Pikachu",
            species_slug="pikachu",
            sprite_url=None,
            is_shiny=False,
        )
        result = compose_card(data, sprite_bytes=None)
        assert isinstance(result, bytes)
        assert result[:8] == b"\x89PNG\r\n\x1a\n"

    def test_shiny_species_text(self) -> None:
        data = ChallengeCardData(
            display_name="Red",
            creature_level=100,
            species_name="Charizard",
            species_slug="charizard",
            sprite_url=None,
            is_shiny=True,
        )
        result = compose_card(data, sprite_bytes=None)
        assert isinstance(result, bytes)
        assert len(result) > 0

    def test_with_sprite_bytes(self) -> None:
        # Create a small test sprite
        sprite = Image.new("RGBA", (96, 96), (255, 0, 0, 255))
        buf = io.BytesIO()
        sprite.save(buf, format="PNG")
        sprite_bytes = buf.getvalue()

        data = ChallengeCardData(
            display_name="Blue",
            creature_level=50,
            species_name="Blastoise",
            species_slug="blastoise",
            sprite_url="http://example.com/sprite.png",
            is_shiny=False,
        )
        result = compose_card(data, sprite_bytes=sprite_bytes)
        assert isinstance(result, bytes)
        assert result[:8] == b"\x89PNG\r\n\x1a\n"


class TestLoadTemplate:
    def test_fallback_gradient_when_bg_missing(self) -> None:
        """When background image does not exist, generates a gradient placeholder."""
        with patch("src.modules.bot.challenge_card._BG_PATH", Path("/nonexistent/path.png")):
            img = _load_template()

        assert img.size == (CARD_WIDTH, CARD_HEIGHT)
        assert img.mode == "RGBA"

        # Verify gradient: top-left pixel should be darker than bottom pixel
        top_pixel = img.getpixel((0, 0))
        bottom_pixel = img.getpixel((0, CARD_HEIGHT - 1))
        assert isinstance(top_pixel, tuple)
        assert isinstance(bottom_pixel, tuple)
        assert top_pixel[0] < bottom_pixel[0]  # R channel increases


class TestLoadFont:
    def test_fallback_font_when_ttf_not_found(self) -> None:
        """When font file does not exist, falls back to default font."""
        font = _load_font(Path("/nonexistent/font.ttf"), 20)
        assert isinstance(font, (ImageFont.FreeTypeFont, ImageFont.ImageFont))
