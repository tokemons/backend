from __future__ import annotations

from src.modules.bot.challenge_card import compose_card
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
        import io

        from PIL import Image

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
