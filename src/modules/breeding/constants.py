from enum import StrEnum


class BreedingRequestStatus(StrEnum):
    PENDING = "pending"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EggGroup(StrEnum):
    MONSTER = "monster"
    WATER1 = "water1"
    WATER2 = "water2"
    WATER3 = "water3"
    BUG = "bug"
    FLYING = "flying"
    FIELD = "field"
    FAIRY = "fairy"
    GRASS = "grass"
    HUMAN_LIKE = "human_like"
    MINERAL = "mineral"
    AMORPHOUS = "amorphous"
    DITTO = "ditto"
    DRAGON = "dragon"
    UNDISCOVERED = "undiscovered"


COOLDOWN_BY_GENERATION: dict[int, int] = {
    0: 300,
    1: 3600,
    2: 3600,
    3: 3600,
    4: 3600,
}

DEFAULT_COOLDOWN_SECONDS: int = 86_400

MAX_STEPS_PER_REQUEST: int = 10_000
