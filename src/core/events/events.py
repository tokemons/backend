from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from uuid import UUID


@dataclass(frozen=True)
class CreatureCaptured:
    character_id: UUID
    creature_id: UUID
    species_id: UUID
    map_id: UUID | None
    is_shiny: bool


@dataclass(frozen=True)
class CreatureDefeated:
    character_id: UUID
    creature_id: UUID
    species_id: UUID
    battle_id: UUID


@dataclass(frozen=True)
class CreatureLevelUp:
    character_id: UUID
    creature_id: UUID
    species_id: UUID
    old_level: int
    new_level: int


@dataclass(frozen=True)
class CreatureEvolved:
    character_id: UUID
    creature_id: UUID
    from_species_id: UUID
    to_species_id: UUID


@dataclass(frozen=True)
class BattleCompleted:
    battle_id: UUID
    winner_character_id: UUID
    loser_character_id: UUID
    battle_type: str  # "pvp", "pve", "wild"


@dataclass(frozen=True)
class PvPBattleWon:
    character_id: UUID
    opponent_character_id: UUID
    battle_id: UUID


@dataclass(frozen=True)
class TrainerDefeated:
    character_id: UUID
    npc_id: UUID
    battle_id: UUID


@dataclass(frozen=True)
class TradeCompleted:
    initiator_character_id: UUID
    partner_character_id: UUID
    trade_id: UUID


@dataclass(frozen=True)
class ZoneEntered:
    character_id: UUID
    map_id: UUID
    x: int
    y: int


@dataclass(frozen=True)
class MapVisited:
    character_id: UUID
    map_id: UUID


@dataclass(frozen=True)
class ItemAcquired:
    character_id: UUID
    item_template_id: UUID
    quantity: int
    source: str  # "shop", "quest", "trade", "drop"


@dataclass(frozen=True)
class ItemUsed:
    character_id: UUID
    item_template_id: UUID
    target_creature_id: UUID | None


@dataclass(frozen=True)
class NPCTalkedTo:
    character_id: UUID
    npc_id: UUID


@dataclass(frozen=True)
class CreatureStatsChanged:
    creature_id: UUID
    character_id: UUID
    reason: str  # "level_up", "evolution", "ev_change", "held_item"
