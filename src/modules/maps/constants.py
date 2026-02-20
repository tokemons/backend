from enum import Enum

MAX_EDITOR_PORTALS = 1000


class Weather(str, Enum):
    CLEAR = "clear"
    SUN = "sun"
    RAIN = "rain"
    SANDSTORM = "sandstorm"
    HAIL = "hail"
