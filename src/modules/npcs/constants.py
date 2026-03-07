from enum import StrEnum


class NPCType(StrEnum):
    GENERIC = "generic"
    QUEST_GIVER = "quest_giver"
    SHOPKEEPER = "shopkeeper"
    HEALER = "healer"
    OFFICER = "officer"


class TimePeriod(StrEnum):
    DAWN = "dawn"
    DAY = "day"
    DUSK = "dusk"
    NIGHT = "night"
