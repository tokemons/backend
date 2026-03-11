from enum import StrEnum


class QuestType(StrEnum):
    ONE_TIME = "one_time"
    REPEATABLE = "repeatable"


class QuestStatus(StrEnum):
    LOCKED = "locked"
    AVAILABLE = "available"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class TriggerEventType(StrEnum):
    NPC_TALK = "npc_talk"
    ZONE_ENTER = "zone_enter"
    LEVEL_REACH = "level_reach"
    QUEST_COMPLETE = "quest_complete"
    ITEM_ACQUIRE = "item_acquire"
    CREATURE_CAPTURE = "creature_capture"
    CREATURE_DEFEAT = "creature_defeat"
    TRAINER_DEFEATED = "trainer_defeated"
    PVP_BATTLE_WIN = "pvp_battle_win"
    CREATURE_LEVEL_UP = "creature_level_up"
    MAP_VISIT = "map_visit"
    ITEM_COLLECT = "item_collect"
    ITEM_USE = "item_use"
    TRADE_COMPLETE = "trade_complete"
    TALK_TO_NPC = "talk_to_npc"


class RewardType(StrEnum):
    CURRENCY = "currency"
    ITEM = "item"
    CREATURE = "creature"
