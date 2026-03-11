from typing import TYPE_CHECKING

from src.modules.quests.services.quest_trigger_service import check_auto_start_quests, process_event

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.events.events import (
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


async def handle_quest_creature_captured(event: CreatureCaptured, session: "AsyncSession") -> None:
    conditions = {"species_id": str(event.species_id)}
    if event.map_id is not None:
        conditions["map_id"] = str(event.map_id)
    await process_event(session, ["creature_capture"], event.character_id, conditions)
    await check_auto_start_quests(session, ["creature_capture"], event.character_id, conditions)


async def handle_quest_creature_defeated(event: CreatureDefeated, session: "AsyncSession") -> None:
    conditions = {"species_id": str(event.species_id), "battle_id": str(event.battle_id)}
    await process_event(session, ["creature_defeat"], event.character_id, conditions)
    await check_auto_start_quests(session, ["creature_defeat"], event.character_id, conditions)


async def handle_quest_creature_level_up(event: CreatureLevelUp, session: "AsyncSession") -> None:
    conditions = {"species_id": str(event.species_id), "new_level": str(event.new_level), "level": str(event.new_level)}
    await process_event(session, ["creature_level_up", "level_reach"], event.character_id, conditions)
    await check_auto_start_quests(session, ["creature_level_up", "level_reach"], event.character_id, conditions)


async def handle_quest_pvp_battle_won(event: PvPBattleWon, session: "AsyncSession") -> None:
    conditions = {"opponent_character_id": str(event.opponent_character_id)}
    await process_event(session, ["pvp_battle_win"], event.character_id, conditions)
    await check_auto_start_quests(session, ["pvp_battle_win"], event.character_id, conditions)


async def handle_quest_trainer_defeated(event: TrainerDefeated, session: "AsyncSession") -> None:
    conditions = {"npc_id": str(event.npc_id)}
    await process_event(session, ["trainer_defeated"], event.character_id, conditions)
    await check_auto_start_quests(session, ["trainer_defeated"], event.character_id, conditions)


async def handle_quest_trade_completed(event: TradeCompleted, session: "AsyncSession") -> None:
    conditions = {"trade_id": str(event.trade_id)}
    await process_event(session, ["trade_complete"], event.initiator_character_id, conditions)
    await check_auto_start_quests(session, ["trade_complete"], event.initiator_character_id, conditions)
    # Also process for the partner
    await process_event(session, ["trade_complete"], event.partner_character_id, conditions)
    await check_auto_start_quests(session, ["trade_complete"], event.partner_character_id, conditions)


async def handle_quest_zone_entered(event: ZoneEntered, session: "AsyncSession") -> None:
    conditions = {"map_id": str(event.map_id)}
    await process_event(session, ["zone_enter"], event.character_id, conditions)
    await check_auto_start_quests(session, ["zone_enter"], event.character_id, conditions)


async def handle_quest_map_visited(event: MapVisited, session: "AsyncSession") -> None:
    conditions = {"map_id": str(event.map_id)}
    await process_event(session, ["map_visit"], event.character_id, conditions)
    await check_auto_start_quests(session, ["map_visit"], event.character_id, conditions)


async def handle_quest_item_acquired(event: ItemAcquired, session: "AsyncSession") -> None:
    conditions = {"item_template_id": str(event.item_template_id), "quantity": str(event.quantity)}
    await process_event(session, ["item_acquire", "item_collect"], event.character_id, conditions)
    await check_auto_start_quests(session, ["item_acquire", "item_collect"], event.character_id, conditions)


async def handle_quest_item_used(event: ItemUsed, session: "AsyncSession") -> None:
    conditions = {"item_template_id": str(event.item_template_id)}
    await process_event(session, ["item_use"], event.character_id, conditions)
    await check_auto_start_quests(session, ["item_use"], event.character_id, conditions)


async def handle_quest_npc_talked(event: NPCTalkedTo, session: "AsyncSession") -> None:
    conditions = {"npc_id": str(event.npc_id)}
    await process_event(session, ["npc_talk", "talk_to_npc"], event.character_id, conditions)
    await check_auto_start_quests(session, ["npc_talk", "talk_to_npc"], event.character_id, conditions)
