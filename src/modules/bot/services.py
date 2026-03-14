from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from src.modules.bot.dto import ChallengeCardData

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def get_challenge_card_data(session: AsyncSession, telegram_id: int) -> ChallengeCardData | None:
    """Lookup chain: telegram_id → User → Character → PartySlot(0) → Creature → Species."""
    from src.modules.auth.models import User
    from src.modules.characters.models import PlayerCharacter
    from src.modules.creature_species.models import CreatureSpecies
    from src.modules.player_creatures.models import PartySlot, PlayerCreature

    query = (
        select(
            User.display_name,
            PlayerCreature.level,
            PlayerCreature.is_shiny,
            CreatureSpecies.name,
            CreatureSpecies.slug,
            CreatureSpecies.sprite_front,
            CreatureSpecies.sprite_front_shiny,
        )
        .join(PlayerCharacter, PlayerCharacter.user_id == User.public_key)
        .join(PartySlot, PartySlot.character_id == PlayerCharacter.id)
        .join(PlayerCreature, PlayerCreature.id == PartySlot.creature_id)
        .join(CreatureSpecies, CreatureSpecies.id == PlayerCreature.species_id)
        .where(User.telegram_id == telegram_id, PartySlot.slot == 0)
    )

    result = await session.execute(query)
    row = result.one_or_none()
    if row is None:
        return None

    display_name, level, is_shiny, species_name, species_slug, sprite_front, sprite_front_shiny = row.tuple()

    sprite_url = sprite_front_shiny if is_shiny and sprite_front_shiny else sprite_front

    return ChallengeCardData(
        display_name=display_name or "Trainer",
        creature_level=level,
        species_name=species_name,
        species_slug=species_slug,
        sprite_url=sprite_url,
        is_shiny=is_shiny,
    )
