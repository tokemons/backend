from datetime import UTC, datetime
from enum import StrEnum


class TimePeriod(StrEnum):
    DAWN = "dawn"  # 06:00-09:59
    DAY = "day"  # 10:00-17:59
    DUSK = "dusk"  # 18:00-20:59
    NIGHT = "night"  # 21:00-05:59


class WildCreatureStatus(StrEnum):
    ACTIVE = "active"
    CAPTURED = "captured"
    DEFEATED = "defeated"
    FLED = "fled"


_DAWN_START = 6
_DAWN_END = 9
_DAY_START = 10
_DAY_END = 17
_DUSK_START = 18
_DUSK_END = 20


def get_current_time_period() -> TimePeriod:
    hour = datetime.now(tz=UTC).hour
    if _DAWN_START <= hour <= _DAWN_END:
        return TimePeriod.DAWN
    if _DAY_START <= hour <= _DAY_END:
        return TimePeriod.DAY
    if _DUSK_START <= hour <= _DUSK_END:
        return TimePeriod.DUSK
    return TimePeriod.NIGHT


def calculate_wild_max_hp(base_hp: int, level: int) -> int:
    return base_hp + level * 5


def calculate_wild_stat(base_stat: int, level: int) -> int:
    return base_stat + level * 2
