from enum import StrEnum

from src.core.constants import TimePeriod

__all__ = ("NPCType", "TimePeriod")


class NPCType(StrEnum):
    GENERIC = "generic"
    QUEST_GIVER = "quest_giver"
    SHOPKEEPER = "shopkeeper"
    HEALER = "healer"
    OFFICER = "officer"
