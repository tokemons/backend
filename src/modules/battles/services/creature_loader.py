from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from src.modules.battles.engine.state import CreatureBattleState
from src.modules.player_creatures.models import PlayerCreature
from src.modules.wild_encounters.models import WildCreatureInstance

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession


async def load_player_creature_state(session: AsyncSession, creature_id: UUID) -> CreatureBattleState:
    """Build CreatureBattleState from a PlayerCreature with its species and ability."""
    from src.core.exceptions import NotFoundError

    query = (
        select(PlayerCreature)
        .options(
            selectinload(PlayerCreature.species),
            selectinload(PlayerCreature.ability),
            selectinload(PlayerCreature.held_item),
        )
        .where(PlayerCreature.id == creature_id)
    )
    result = await session.execute(query)
    creature = result.scalar_one_or_none()

    if creature is None:
        msg = f"Player creature {creature_id} not found"
        raise NotFoundError(msg)

    types: list[str] = [creature.species.primary_type.value]
    if creature.species.secondary_type is not None:
        types.append(creature.species.secondary_type.value)

    ability_slug: str | None = None
    ability_effect_type = None
    ability_effect_metadata: dict[str, object] | None = None
    if creature.ability is not None:
        ability_slug = creature.ability.slug
        ability_effect_type = creature.ability.effect_type
        ability_effect_metadata = creature.ability.effect_metadata

    held_item_slug: str | None = None
    if creature.held_item is not None:
        held_item_slug = creature.held_item.slug

    return CreatureBattleState(
        creature_id=creature.id,
        species_id=creature.species_id,
        owner_character_id=creature.owner_character_id,
        level=creature.level,
        current_hp=creature.current_hp,
        max_hp=creature.max_hp,
        base_stats={
            "attack": creature.attack,
            "defense": creature.defense,
            "special_attack": creature.special_attack,
            "special_defense": creature.special_defense,
            "speed": creature.speed,
        },
        types=types,
        ability_slug=ability_slug,
        ability_effect_type=ability_effect_type,
        ability_effect_metadata=ability_effect_metadata,
        held_item_slug=held_item_slug,
    )


async def load_wild_creature_state(session: AsyncSession, creature_id: UUID) -> CreatureBattleState:
    """Build CreatureBattleState from a WildCreatureInstance with its species."""

    from src.core.exceptions import NotFoundError

    query = (
        select(WildCreatureInstance)
        .options(selectinload(WildCreatureInstance.creature_species))
        .where(WildCreatureInstance.id == creature_id)
    )
    result = await session.execute(query)
    creature = result.scalar_one_or_none()

    if creature is None:
        msg = f"Wild creature {creature_id} not found"
        raise NotFoundError(msg)

    types: list[str] = [creature.creature_species.primary_type.value]
    if creature.creature_species.secondary_type is not None:
        types.append(creature.creature_species.secondary_type.value)

    # Wild creatures have no owner, use a nil UUID
    import uuid as uuid_mod

    wild_owner_id = uuid_mod.UUID(int=0)

    return CreatureBattleState(
        creature_id=creature.id,
        species_id=creature.species_id,
        owner_character_id=wild_owner_id,
        level=creature.level,
        current_hp=creature.current_hp,
        max_hp=creature.max_hp,
        base_stats={
            "attack": creature.attack,
            "defense": creature.defense,
            "special_attack": creature.special_attack,
            "special_defense": creature.special_defense,
            "speed": creature.speed,
        },
        types=types,
    )
