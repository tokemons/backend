from typing import TYPE_CHECKING

from src.core.events.events import (
    BattleCompleted,
    CreatureCaptured,
    CreatureDefeated,
    CreatureLevelUp,
    ItemAcquired,
    ItemUsed,
    MapVisited,
    NPCTalkedTo,
    PvPBattleWon,
    TradeCompleted,
    TrainerDefeated,
    ZoneEntered,
)
from src.modules.battle_challenges.handlers import handle_battle_completed
from src.modules.quests.handlers import (
    handle_quest_creature_captured,
    handle_quest_creature_defeated,
    handle_quest_creature_level_up,
    handle_quest_item_acquired,
    handle_quest_item_used,
    handle_quest_map_visited,
    handle_quest_npc_talked,
    handle_quest_pvp_battle_won,
    handle_quest_trade_completed,
    handle_quest_trainer_defeated,
    handle_quest_zone_entered,
)

if TYPE_CHECKING:
    from src.core.events.bus import EventBus


def register_event_handlers(event_bus: EventBus) -> None:
    """Register all event handlers at startup.

    Handlers are added as modules are implemented.
    """
    event_bus.subscribe(CreatureCaptured, handle_quest_creature_captured)
    event_bus.subscribe(CreatureDefeated, handle_quest_creature_defeated)
    event_bus.subscribe(CreatureLevelUp, handle_quest_creature_level_up)
    event_bus.subscribe(PvPBattleWon, handle_quest_pvp_battle_won)
    event_bus.subscribe(TrainerDefeated, handle_quest_trainer_defeated)
    event_bus.subscribe(TradeCompleted, handle_quest_trade_completed)
    event_bus.subscribe(ZoneEntered, handle_quest_zone_entered)
    event_bus.subscribe(MapVisited, handle_quest_map_visited)
    event_bus.subscribe(ItemAcquired, handle_quest_item_acquired)
    event_bus.subscribe(ItemUsed, handle_quest_item_used)
    event_bus.subscribe(NPCTalkedTo, handle_quest_npc_talked)

    # Battle challenge lifecycle
    event_bus.subscribe(BattleCompleted, handle_battle_completed)
