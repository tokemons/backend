from enum import StrEnum


class EvolutionTriggerType(StrEnum):
    LEVEL = "level"
    ITEM = "item"
    TRADE = "trade"
    HAPPINESS = "happiness"
    TIME_OF_DAY = "time_of_day"
