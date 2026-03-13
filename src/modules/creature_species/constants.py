from enum import StrEnum


class CreatureType(StrEnum):
    NORMAL = "normal"
    FIRE = "fire"
    WATER = "water"
    ELECTRIC = "electric"
    GRASS = "grass"
    ICE = "ice"
    FIGHTING = "fighting"
    POISON = "poison"
    GROUND = "ground"
    FLYING = "flying"
    PSYCHIC = "psychic"
    BUG = "bug"
    ROCK = "rock"
    GHOST = "ghost"
    DRAGON = "dragon"
    DARK = "dark"
    STEEL = "steel"
    FAIRY = "fairy"


class MoveCategory(StrEnum):
    PHYSICAL = "physical"
    SPECIAL = "special"
    STATUS = "status"


class MoveEffectType(StrEnum):
    STAT_CHANGE = "stat_change"
    STATUS_INFLICT = "status_inflict"
    HEAL = "heal"
    WEATHER_SET = "weather_set"
    FLINCH = "flinch"
    RECOIL = "recoil"
    MULTI_HIT = "multi_hit"


class LearnMethod(StrEnum):
    LEVEL_UP = "level_up"
    EGG = "egg"
    TUTOR = "tutor"
    TM = "tm"


MAX_ABILITY_SLOTS: int = 3
HIDDEN_ABILITY_SLOT: int = 2


class AbilityEffectType(StrEnum):
    LOW_HP_TYPE_BOOST = "low_hp_type_boost"
    TYPE_IMMUNITY = "type_immunity"
    ON_ENTRY_STAT_CHANGE = "on_entry_stat_change"
    WEATHER_SPEED_BOOST = "weather_speed_boost"
    CONTACT_DAMAGE = "contact_damage"
    STATUS_IMMUNITY = "status_immunity"
    STAT_BOOST = "stat_boost"


# 25 natures: (boosted_stat, reduced_stat) or (None, None) for neutral
NATURE_MODIFIERS: dict[str, tuple[str | None, str | None]] = {
    "hardy": (None, None),
    "lonely": ("attack", "defense"),
    "brave": ("attack", "speed"),
    "adamant": ("attack", "special_attack"),
    "naughty": ("attack", "special_defense"),
    "bold": ("defense", "attack"),
    "docile": (None, None),
    "relaxed": ("defense", "speed"),
    "impish": ("defense", "special_attack"),
    "lax": ("defense", "special_defense"),
    "timid": ("speed", "attack"),
    "hasty": ("speed", "defense"),
    "serious": (None, None),
    "jolly": ("speed", "special_attack"),
    "naive": ("speed", "special_defense"),
    "modest": ("special_attack", "attack"),
    "mild": ("special_attack", "defense"),
    "quiet": ("special_attack", "speed"),
    "bashful": (None, None),
    "rash": ("special_attack", "special_defense"),
    "calm": ("special_defense", "attack"),
    "gentle": ("special_defense", "defense"),
    "sassy": ("special_defense", "speed"),
    "careful": ("special_defense", "special_attack"),
    "quirky": (None, None),
}

# Type effectiveness chart — only non-1.0 entries stored.
# Key: (attacking_type, defending_type), Value: multiplier
TYPE_EFFECTIVENESS: dict[tuple[str, str], float] = {
    # Normal
    ("normal", "rock"): 0.5,
    ("normal", "ghost"): 0.0,
    ("normal", "steel"): 0.5,
    # Fire
    ("fire", "fire"): 0.5,
    ("fire", "water"): 0.5,
    ("fire", "grass"): 2.0,
    ("fire", "ice"): 2.0,
    ("fire", "bug"): 2.0,
    ("fire", "rock"): 0.5,
    ("fire", "dragon"): 0.5,
    ("fire", "steel"): 2.0,
    # Water
    ("water", "fire"): 2.0,
    ("water", "water"): 0.5,
    ("water", "grass"): 0.5,
    ("water", "ground"): 2.0,
    ("water", "rock"): 2.0,
    ("water", "dragon"): 0.5,
    # Electric
    ("electric", "water"): 2.0,
    ("electric", "electric"): 0.5,
    ("electric", "grass"): 0.5,
    ("electric", "ground"): 0.0,
    ("electric", "flying"): 2.0,
    ("electric", "dragon"): 0.5,
    # Grass
    ("grass", "fire"): 0.5,
    ("grass", "water"): 2.0,
    ("grass", "grass"): 0.5,
    ("grass", "poison"): 0.5,
    ("grass", "ground"): 2.0,
    ("grass", "flying"): 0.5,
    ("grass", "bug"): 0.5,
    ("grass", "rock"): 2.0,
    ("grass", "dragon"): 0.5,
    ("grass", "steel"): 0.5,
    # Ice
    ("ice", "fire"): 0.5,
    ("ice", "water"): 0.5,
    ("ice", "grass"): 2.0,
    ("ice", "ice"): 0.5,
    ("ice", "ground"): 2.0,
    ("ice", "flying"): 2.0,
    ("ice", "dragon"): 2.0,
    ("ice", "steel"): 0.5,
    # Fighting
    ("fighting", "normal"): 2.0,
    ("fighting", "ice"): 2.0,
    ("fighting", "poison"): 0.5,
    ("fighting", "flying"): 0.5,
    ("fighting", "psychic"): 0.5,
    ("fighting", "bug"): 0.5,
    ("fighting", "rock"): 2.0,
    ("fighting", "ghost"): 0.0,
    ("fighting", "dark"): 2.0,
    ("fighting", "steel"): 2.0,
    ("fighting", "fairy"): 0.5,
    # Poison
    ("poison", "grass"): 2.0,
    ("poison", "poison"): 0.5,
    ("poison", "ground"): 0.5,
    ("poison", "rock"): 0.5,
    ("poison", "ghost"): 0.5,
    ("poison", "steel"): 0.0,
    ("poison", "fairy"): 2.0,
    # Ground
    ("ground", "fire"): 2.0,
    ("ground", "electric"): 2.0,
    ("ground", "grass"): 0.5,
    ("ground", "poison"): 2.0,
    ("ground", "flying"): 0.0,
    ("ground", "bug"): 0.5,
    ("ground", "rock"): 2.0,
    ("ground", "steel"): 2.0,
    # Flying
    ("flying", "electric"): 0.5,
    ("flying", "grass"): 2.0,
    ("flying", "fighting"): 2.0,
    ("flying", "bug"): 2.0,
    ("flying", "rock"): 0.5,
    ("flying", "steel"): 0.5,
    # Psychic
    ("psychic", "fighting"): 2.0,
    ("psychic", "poison"): 2.0,
    ("psychic", "psychic"): 0.5,
    ("psychic", "dark"): 0.0,
    ("psychic", "steel"): 0.5,
    # Bug
    ("bug", "fire"): 0.5,
    ("bug", "grass"): 2.0,
    ("bug", "fighting"): 0.5,
    ("bug", "poison"): 0.5,
    ("bug", "flying"): 0.5,
    ("bug", "psychic"): 2.0,
    ("bug", "ghost"): 0.5,
    ("bug", "dark"): 2.0,
    ("bug", "steel"): 0.5,
    ("bug", "fairy"): 0.5,
    # Rock
    ("rock", "fire"): 2.0,
    ("rock", "ice"): 2.0,
    ("rock", "fighting"): 0.5,
    ("rock", "ground"): 0.5,
    ("rock", "flying"): 2.0,
    ("rock", "bug"): 2.0,
    ("rock", "steel"): 0.5,
    # Ghost
    ("ghost", "normal"): 0.0,
    ("ghost", "psychic"): 2.0,
    ("ghost", "ghost"): 2.0,
    ("ghost", "dark"): 0.5,
    # Dragon
    ("dragon", "dragon"): 2.0,
    ("dragon", "steel"): 0.5,
    ("dragon", "fairy"): 0.0,
    # Dark
    ("dark", "fighting"): 0.5,
    ("dark", "psychic"): 2.0,
    ("dark", "ghost"): 2.0,
    ("dark", "dark"): 0.5,
    ("dark", "fairy"): 0.5,
    # Steel
    ("steel", "fire"): 0.5,
    ("steel", "water"): 0.5,
    ("steel", "electric"): 0.5,
    ("steel", "ice"): 2.0,
    ("steel", "rock"): 2.0,
    ("steel", "steel"): 0.5,
    ("steel", "fairy"): 2.0,
    # Fairy
    ("fairy", "fire"): 0.5,
    ("fairy", "poison"): 0.5,
    ("fairy", "fighting"): 2.0,
    ("fairy", "dragon"): 2.0,
    ("fairy", "dark"): 2.0,
    ("fairy", "steel"): 0.5,
}
