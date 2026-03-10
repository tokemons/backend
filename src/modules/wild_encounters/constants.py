from enum import StrEnum

from src.core.constants import TimePeriod, get_current_time_period

__all__ = ("TimePeriod", "WildCreatureStatus", "get_current_time_period")


class WildCreatureStatus(StrEnum):
    ACTIVE = "active"
    CAPTURED = "captured"
    DEFEATED = "defeated"
    FLED = "fled"


def calculate_wild_max_hp(base_hp: int, level: int) -> int:
    return base_hp + level * 5


def calculate_wild_stat(base_stat: int, level: int) -> int:
    return base_stat + level * 2
