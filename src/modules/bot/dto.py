from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ChallengeCardData:
    display_name: str
    creature_level: int
    species_name: str
    species_slug: str
    sprite_url: str | None
    is_shiny: bool
