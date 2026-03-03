from enum import StrEnum

MAX_EDITOR_PORTALS = 1000


class Weather(StrEnum):
    CLEAR = "clear"
    SUN = "sun"
    RAIN = "rain"
    SANDSTORM = "sandstorm"
    HAIL = "hail"
