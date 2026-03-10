from enum import StrEnum


class BattleStatus(StrEnum):
    ACTIVE = "active"
    FINISHED = "finished"
    CANCELLED = "cancelled"
    FORFEIT = "forfeit"


class StatusEffect(StrEnum):
    POISON = "poison"
    BURN = "burn"
    PARALYSIS = "paralysis"
    SLEEP = "sleep"
    FREEZE = "freeze"


class BattleType(StrEnum):
    PVP = "pvp"
    PVE = "pve"
    WILD = "wild"


class BattleAction(StrEnum):
    ATTACK = "attack"
    SWITCH = "switch"
    RUN = "run"
    ITEM = "item"


# Stat stage multipliers: stage -6..+6 → multiplier
STAT_STAGE_MULTIPLIERS: dict[int, float] = {
    -6: 2 / 8,
    -5: 2 / 7,
    -4: 2 / 6,
    -3: 2 / 5,
    -2: 2 / 4,
    -1: 2 / 3,
    0: 1.0,
    1: 3 / 2,
    2: 4 / 2,
    3: 5 / 2,
    4: 6 / 2,
    5: 7 / 2,
    6: 8 / 2,
}
