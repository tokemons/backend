from enum import Enum


class ItemType(str, Enum):
    CONSUMABLE = "consumable"
    EQUIPMENT = "equipment"
    KEY_ITEM = "key_item"
    CURRENCY = "currency_token"
    MISC = "misc"


class EffectType(str, Enum):
    NONE = "none"
    HEAL_HP = "heal_hp"
    REVIVE = "revive"
    BUFF = "buff"
    CAPTURE = "capture"
    RESTORE_PP = "restore_pp"
    CURE_STATUS = "cure_status"
    BOOST_EXP = "boost_exp"
