"""Seed tokemons-api database from PokeAPI (https://pokeapi.co/api/v2/).

Usage:
    uv run python scripts/seed.py
    uv run python scripts/seed.py --range 1-50
    uv run python scripts/seed.py --skip-abilities --skip-items
    uv run python scripts/seed.py --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
from loguru import logger
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

# Import all models so SQLAlchemy can resolve cross-module relationships
import src.modules.auth.models as _auth_models  # noqa: F401
import src.modules.characters.models as _char_models  # noqa: F401
import src.modules.currency.models as _currency_models  # noqa: F401
import src.modules.maps.models as _map_models  # noqa: F401
import src.modules.npcs.models as _npc_models  # noqa: F401
from src.db.session import AsyncSessionMaker
from src.modules.auth.models import Role
from src.modules.creature_species.constants import (
    AbilityEffectType,
    CreatureType,
    LearnMethod,
    MoveCategory,
    MoveEffectType,
)
from src.modules.creature_species.models import Ability, CreatureSpecies, Move, SpeciesAbilityPool, SpeciesLearnset
from src.modules.items.models import ItemTemplate
from src.modules.player_creatures.models import StarterSpecies

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

# ---------------------------------------------------------------------------
# PokeAPI Client
# ---------------------------------------------------------------------------

POKEAPI_BASE = "https://pokeapi.co/api/v2/"
MAX_RETRIES = 3
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class PokeAPIClient:
    def __init__(self, concurrency: int = 10) -> None:
        self._sem = asyncio.Semaphore(concurrency)
        self._client = httpx.AsyncClient(
            base_url=POKEAPI_BASE,
            timeout=30.0,
            follow_redirects=True,
        )
        self._pokemon_cache: dict[int, dict[str, Any]] = {}

    async def close(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str) -> dict[str, Any]:
        async with self._sem:
            for attempt in range(1, MAX_RETRIES + 1):
                resp = await self._client.get(path)
                if resp.is_success:
                    return resp.json()  # type: ignore[no-any-return]
                if resp.status_code in RETRY_STATUSES and attempt < MAX_RETRIES:
                    wait = 2**attempt
                    logger.warning(
                        "PokeAPI {} returned {}, retry {}/{} in {}s", path, resp.status_code, attempt, MAX_RETRIES, wait
                    )
                    await asyncio.sleep(wait)
                    continue
                resp.raise_for_status()
        msg = "unreachable"
        raise RuntimeError(msg)  # pragma: no cover

    async def fetch_pokemon(self, id_: int) -> dict[str, Any]:
        if id_ in self._pokemon_cache:
            return self._pokemon_cache[id_]
        data = await self._get(f"pokemon/{id_}")
        self._pokemon_cache[id_] = data
        return data

    async def fetch_species(self, id_: int) -> dict[str, Any]:
        return await self._get(f"pokemon-species/{id_}")

    async def fetch_ability(self, name: str) -> dict[str, Any]:
        return await self._get(f"ability/{name}")

    async def fetch_move(self, name: str) -> dict[str, Any]:
        return await self._get(f"move/{name}")

    async def fetch_item(self, name: str) -> dict[str, Any]:
        return await self._get(f"item/{name}")

    async def fetch_item_category(self, name: str) -> dict[str, Any]:
        return await self._get(f"item-category/{name}")


# ---------------------------------------------------------------------------
# Ability effect mapping
# ---------------------------------------------------------------------------

ABILITY_EFFECT_MAPPING: dict[str, tuple[AbilityEffectType, int, dict[str, str] | None]] = {
    # LOW_HP_TYPE_BOOST
    "overgrow": (AbilityEffectType.LOW_HP_TYPE_BOOST, 50, {"type": "grass"}),
    "blaze": (AbilityEffectType.LOW_HP_TYPE_BOOST, 50, {"type": "fire"}),
    "torrent": (AbilityEffectType.LOW_HP_TYPE_BOOST, 50, {"type": "water"}),
    "swarm": (AbilityEffectType.LOW_HP_TYPE_BOOST, 50, {"type": "bug"}),
    # TYPE_IMMUNITY
    "levitate": (AbilityEffectType.TYPE_IMMUNITY, 0, {"immune_to": "ground"}),
    "flash-fire": (AbilityEffectType.TYPE_IMMUNITY, 0, {"immune_to": "fire"}),
    "water-absorb": (AbilityEffectType.TYPE_IMMUNITY, 0, {"immune_to": "water"}),
    "volt-absorb": (AbilityEffectType.TYPE_IMMUNITY, 0, {"immune_to": "electric"}),
    "lightning-rod": (AbilityEffectType.TYPE_IMMUNITY, 0, {"immune_to": "electric"}),
    "storm-drain": (AbilityEffectType.TYPE_IMMUNITY, 0, {"immune_to": "water"}),
    "motor-drive": (AbilityEffectType.TYPE_IMMUNITY, 0, {"immune_to": "electric"}),
    "sap-sipper": (AbilityEffectType.TYPE_IMMUNITY, 0, {"immune_to": "grass"}),
    "dry-skin": (AbilityEffectType.TYPE_IMMUNITY, 0, {"immune_to": "water"}),
    # ON_ENTRY_STAT_CHANGE
    "intimidate": (AbilityEffectType.ON_ENTRY_STAT_CHANGE, -1, {"stat": "attack", "target": "opponent"}),
    "drizzle": (AbilityEffectType.ON_ENTRY_STAT_CHANGE, 0, {"stat": "weather", "target": "field", "weather": "rain"}),
    "drought": (AbilityEffectType.ON_ENTRY_STAT_CHANGE, 0, {"stat": "weather", "target": "field", "weather": "sun"}),
    "sand-stream": (
        AbilityEffectType.ON_ENTRY_STAT_CHANGE,
        0,
        {"stat": "weather", "target": "field", "weather": "sandstorm"},
    ),
    "snow-warning": (
        AbilityEffectType.ON_ENTRY_STAT_CHANGE,
        0,
        {"stat": "weather", "target": "field", "weather": "hail"},
    ),
    # WEATHER_SPEED_BOOST
    "chlorophyll": (AbilityEffectType.WEATHER_SPEED_BOOST, 100, {"weather": "sun"}),
    "swift-swim": (AbilityEffectType.WEATHER_SPEED_BOOST, 100, {"weather": "rain"}),
    "sand-rush": (AbilityEffectType.WEATHER_SPEED_BOOST, 100, {"weather": "sandstorm"}),
    "slush-rush": (AbilityEffectType.WEATHER_SPEED_BOOST, 100, {"weather": "hail"}),
    # CONTACT_DAMAGE
    "static": (AbilityEffectType.CONTACT_DAMAGE, 30, {"status": "paralysis"}),
    "poison-point": (AbilityEffectType.CONTACT_DAMAGE, 30, {"status": "poison"}),
    "flame-body": (AbilityEffectType.CONTACT_DAMAGE, 30, {"status": "burn"}),
    "rough-skin": (AbilityEffectType.CONTACT_DAMAGE, 12, {"status": "damage"}),
    "iron-barbs": (AbilityEffectType.CONTACT_DAMAGE, 12, {"status": "damage"}),
    "effect-spore": (AbilityEffectType.CONTACT_DAMAGE, 30, {"status": "random"}),
    "cute-charm": (AbilityEffectType.CONTACT_DAMAGE, 30, {"status": "infatuation"}),
    # STATUS_IMMUNITY
    "limber": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "paralysis"}),
    "insomnia": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "sleep"}),
    "vital-spirit": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "sleep"}),
    "immunity": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "poison"}),
    "own-tempo": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "confusion"}),
    "oblivious": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "infatuation"}),
    "magma-armor": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "freeze"}),
    "water-veil": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "burn"}),
    "inner-focus": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "flinch"}),
    "natural-cure": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "all_on_switch"}),
    "shed-skin": (AbilityEffectType.STATUS_IMMUNITY, 33, {"immune_to": "all_each_turn"}),
    "early-bird": (AbilityEffectType.STATUS_IMMUNITY, 0, {"immune_to": "sleep_early"}),
    # STAT_BOOST
    "huge-power": (AbilityEffectType.STAT_BOOST, 100, {"stat": "attack"}),
    "pure-power": (AbilityEffectType.STAT_BOOST, 100, {"stat": "attack"}),
    "speed-boost": (AbilityEffectType.STAT_BOOST, 1, {"stat": "speed", "trigger": "end_of_turn"}),
    "compound-eyes": (AbilityEffectType.STAT_BOOST, 30, {"stat": "accuracy"}),
    "hustle": (AbilityEffectType.STAT_BOOST, 50, {"stat": "attack", "penalty_stat": "accuracy"}),
    "thick-fat": (AbilityEffectType.STAT_BOOST, 50, {"stat": "fire_ice_resistance"}),
    "marvel-scale": (AbilityEffectType.STAT_BOOST, 50, {"stat": "defense", "trigger": "status_condition"}),
    "guts": (AbilityEffectType.STAT_BOOST, 50, {"stat": "attack", "trigger": "status_condition"}),
    "sand-veil": (AbilityEffectType.STAT_BOOST, 20, {"stat": "evasion", "trigger": "sandstorm"}),
    "snow-cloak": (AbilityEffectType.STAT_BOOST, 20, {"stat": "evasion", "trigger": "hail"}),
    "keen-eye": (AbilityEffectType.STAT_BOOST, 0, {"stat": "accuracy_no_lower"}),
    "hyper-cutter": (AbilityEffectType.STAT_BOOST, 0, {"stat": "attack_no_lower"}),
    "clear-body": (AbilityEffectType.STAT_BOOST, 0, {"stat": "all_no_lower"}),
    "white-smoke": (AbilityEffectType.STAT_BOOST, 0, {"stat": "all_no_lower"}),
    "battle-armor": (AbilityEffectType.STAT_BOOST, 0, {"stat": "no_critical_hits"}),
    "shell-armor": (AbilityEffectType.STAT_BOOST, 0, {"stat": "no_critical_hits"}),
    "super-luck": (AbilityEffectType.STAT_BOOST, 1, {"stat": "critical_hit_rate"}),
    "sniper": (AbilityEffectType.STAT_BOOST, 50, {"stat": "critical_hit_damage"}),
    "tinted-lens": (AbilityEffectType.STAT_BOOST, 100, {"stat": "not_very_effective_boost"}),
}

# ---------------------------------------------------------------------------
# Item effect mapping
# ---------------------------------------------------------------------------

ITEM_EFFECT_VALUES: dict[str, tuple[str, str, int, dict[str, Any] | None]] = {
    # Poke Balls: (item_type, effect_type, effect_value, metadata)
    "poke-ball": ("consumable", "capture", 100, {"catch_rate_modifier": 1.0}),
    "great-ball": ("consumable", "capture", 150, {"catch_rate_modifier": 1.5}),
    "ultra-ball": ("consumable", "capture", 200, {"catch_rate_modifier": 2.0}),
    "master-ball": ("consumable", "capture", 25500, {"catch_rate_modifier": 255.0}),
    "safari-ball": ("consumable", "capture", 150, {"catch_rate_modifier": 1.5}),
    "net-ball": ("consumable", "capture", 350, {"catch_rate_modifier": 3.5, "bonus_types": ["water", "bug"]}),
    "dive-ball": ("consumable", "capture", 350, {"catch_rate_modifier": 3.5, "condition": "underwater"}),
    "nest-ball": ("consumable", "capture", 100, {"catch_rate_modifier": 1.0, "scales_with_level": True}),
    "repeat-ball": ("consumable", "capture", 350, {"catch_rate_modifier": 3.5, "condition": "already_caught"}),
    "timer-ball": ("consumable", "capture", 100, {"catch_rate_modifier": 1.0, "scales_with_turns": True}),
    "luxury-ball": ("consumable", "capture", 100, {"catch_rate_modifier": 1.0, "happiness_bonus": True}),
    "premier-ball": ("consumable", "capture", 100, {"catch_rate_modifier": 1.0}),
    "dusk-ball": ("consumable", "capture", 350, {"catch_rate_modifier": 3.5, "condition": "night_or_cave"}),
    "heal-ball": ("consumable", "capture", 100, {"catch_rate_modifier": 1.0, "heals_on_catch": True}),
    "quick-ball": ("consumable", "capture", 500, {"catch_rate_modifier": 5.0, "condition": "first_turn"}),
    # Healing
    "potion": ("consumable", "heal_hp", 20, None),
    "super-potion": ("consumable", "heal_hp", 60, None),
    "hyper-potion": ("consumable", "heal_hp", 120, None),
    "max-potion": ("consumable", "heal_hp", 9999, None),
    "full-restore": ("consumable", "heal_hp", 9999, {"cures_status": True}),
    "fresh-water": ("consumable", "heal_hp", 30, None),
    "soda-pop": ("consumable", "heal_hp", 50, None),
    "lemonade": ("consumable", "heal_hp", 70, None),
    "moomoo-milk": ("consumable", "heal_hp", 100, None),
    "berry-juice": ("consumable", "heal_hp", 20, None),
    "energy-powder": ("consumable", "heal_hp", 60, None),
    "energy-root": ("consumable", "heal_hp", 120, None),
    # Revival
    "revive": ("consumable", "revive", 50, None),
    "max-revive": ("consumable", "revive", 100, None),
    "revival-herb": ("consumable", "revive", 100, None),
    # PP recovery
    "ether": ("consumable", "restore_pp", 10, {"target": "single_move"}),
    "max-ether": ("consumable", "restore_pp", 9999, {"target": "single_move"}),
    "elixir": ("consumable", "restore_pp", 10, {"target": "all_moves"}),
    "max-elixir": ("consumable", "restore_pp", 9999, {"target": "all_moves"}),
    # Status cures
    "antidote": ("consumable", "cure_status", 0, {"cures": "poison"}),
    "paralyze-heal": ("consumable", "cure_status", 0, {"cures": "paralysis"}),
    "burn-heal": ("consumable", "cure_status", 0, {"cures": "burn"}),
    "ice-heal": ("consumable", "cure_status", 0, {"cures": "freeze"}),
    "awakening": ("consumable", "cure_status", 0, {"cures": "sleep"}),
    "full-heal": ("consumable", "cure_status", 0, {"cures": "all"}),
    "heal-powder": ("consumable", "cure_status", 0, {"cures": "all"}),
    "lava-cookie": ("consumable", "cure_status", 0, {"cures": "all"}),
    "old-gateau": ("consumable", "cure_status", 0, {"cures": "all"}),
}

# Item categories to fetch from PokeAPI
ITEM_CATEGORIES = [
    "standard-balls",
    "special-balls",
    "healing",
    "revival",
    "pp-recovery",
    "status-cures",
]

STARTER_POKEDEX = [(1, 0), (4, 1), (7, 2)]

# PokeAPI stat name → model field suffix
STAT_NAME_MAP: dict[str, str] = {
    "hp": "hp",
    "attack": "attack",
    "defense": "defense",
    "special-attack": "special_attack",
    "special-defense": "special_defense",
    "speed": "speed",
}

TOKEMON_DATA_PATH = Path(__file__).parent / "data" / "tokemons.json"

# ---------------------------------------------------------------------------
# Move & learnset constants
# ---------------------------------------------------------------------------

TARGET_VERSION_GROUP = "firered-leafgreen"

POKEAPI_LEARN_METHOD_MAP: dict[str, LearnMethod] = {
    "level-up": LearnMethod.LEVEL_UP,
    "egg": LearnMethod.EGG,
    "tutor": LearnMethod.TUTOR,
    "machine": LearnMethod.TM,
}

WEATHER_MOVE_SLUGS: dict[str, str] = {
    "rain-dance": "rain",
    "sunny-day": "sun",
    "sandstorm": "sandstorm",
    "hail": "hail",
}


def load_tokemon_names() -> dict[int, dict[str, str]]:
    """Load crypto-themed name overrides keyed by pokedex_number."""
    if not TOKEMON_DATA_PATH.exists():
        return {}
    with TOKEMON_DATA_PATH.open() as f:
        entries: list[dict[str, Any]] = json.load(f)
    return {
        entry["pokedex_number"]: {
            "name": entry["name"],
            "slug": entry["name"].lower().replace(" ", "-"),
            "description": entry["description"],
        }
        for entry in entries
    }


# ---------------------------------------------------------------------------
# Transformers
# ---------------------------------------------------------------------------


def _first_english_flavor_text(species_data: dict[str, Any]) -> str | None:
    for entry in species_data.get("flavor_text_entries", []):
        if entry.get("language", {}).get("name") == "en":
            text: str = entry["flavor_text"]
            return text.replace("\n", " ").replace("\f", " ").strip()
    return None


def _first_english_effect(entries: list[dict[str, Any]]) -> str:
    for entry in entries:
        if entry.get("language", {}).get("name") == "en":
            return str(entry.get("short_effect") or entry.get("effect", ""))
    return ""


def transform_species(
    pokemon: dict[str, Any],
    species: dict[str, Any],
    name_override: dict[str, str] | None = None,
) -> dict[str, Any]:
    stats: dict[str, int] = {}
    evs: dict[str, int] = {}
    for s in pokemon["stats"]:
        key = STAT_NAME_MAP.get(s["stat"]["name"])
        if key:
            stats[key] = s["base_stat"]
            evs[key] = s["effort"]

    types = sorted(pokemon["types"], key=lambda t: t["slot"])
    primary = types[0]["type"]["name"]
    secondary = types[1]["type"]["name"] if len(types) > 1 else None

    gender_rate = species.get("gender_rate")
    gender_ratio: int | None = None if gender_rate == -1 else gender_rate

    hatch_counter = species.get("hatch_counter") or 20
    sprites = pokemon.get("sprites", {})

    data: dict[str, Any] = {
        "slug": pokemon["name"],
        "name": pokemon["name"].replace("-", " ").title(),
        "pokedex_number": pokemon["id"],
        "description": _first_english_flavor_text(species),
        "base_hp": stats.get("hp", 50),
        "base_attack": stats.get("attack", 50),
        "base_defense": stats.get("defense", 50),
        "base_special_attack": stats.get("special_attack", 50),
        "base_special_defense": stats.get("special_defense", 50),
        "base_speed": stats.get("speed", 50),
        "base_experience_yield": pokemon.get("base_experience") or 64,
        "ev_hp": evs.get("hp", 0),
        "ev_attack": evs.get("attack", 0),
        "ev_defense": evs.get("defense", 0),
        "ev_special_attack": evs.get("special_attack", 0),
        "ev_special_defense": evs.get("special_defense", 0),
        "ev_speed": evs.get("speed", 0),
        "primary_type": CreatureType(primary),
        "secondary_type": CreatureType(secondary) if secondary else None,
        "catch_rate": species.get("capture_rate", 128),
        "egg_groups": [eg["name"] for eg in species.get("egg_groups", [])],
        "gender_ratio": gender_ratio,
        "hatch_steps": hatch_counter * 256,
        "sprite_front": sprites.get("front_default"),
        "sprite_back": sprites.get("back_default"),
        "sprite_front_shiny": sprites.get("front_shiny"),
        "sprite_back_shiny": sprites.get("back_shiny"),
    }

    if name_override:
        data["name"] = name_override["name"]
        data["slug"] = name_override["slug"]
        data["description"] = name_override["description"]

    return data


def transform_ability(data: dict[str, Any], *, is_hidden: bool) -> dict[str, Any]:
    slug: str = data["name"]
    name = slug.replace("-", " ").title()
    description = _first_english_effect(data.get("effect_entries", []))
    if not description:
        description = _first_english_effect(data.get("flavor_text_entries", []))

    effect_type, effect_value, effect_metadata = ABILITY_EFFECT_MAPPING.get(
        slug, (AbilityEffectType.STAT_BOOST, 0, None)
    )

    return {
        "slug": slug,
        "name": name,
        "description": description or f"Ability: {name}",
        "effect_type": effect_type,
        "effect_value": effect_value,
        "effect_metadata": effect_metadata,
        "is_hidden": is_hidden,
    }


def transform_item(data: dict[str, Any]) -> dict[str, Any] | None:
    slug: str = data["name"]
    known = ITEM_EFFECT_VALUES.get(slug)
    if known is None:
        return None

    item_type, effect_type, effect_value, item_metadata = known
    name = slug.replace("-", " ").title()

    description = ""
    for entry in data.get("effect_entries", []):
        if entry.get("language", {}).get("name") == "en":
            description = entry.get("short_effect") or entry.get("effect", "")
            break
    if not description:
        for entry in data.get("flavor_text_entries", []):
            if entry.get("language", {}).get("name") == "en":
                description = entry["text"].replace("\n", " ").strip()
                break

    cost = data.get("cost", 0) or 0

    return {
        "slug": slug,
        "name": name,
        "description": description or f"Item: {name}",
        "item_type": item_type,
        "stackable": True,
        "max_stack": 999,
        "base_buy_price": cost,
        "base_sell_price": cost // 2,
        "effect_type": effect_type,
        "effect_value": effect_value,
        "is_tradeable": True,
        "item_metadata": item_metadata,
    }


def _get_move_effect_type(slug: str, meta: dict[str, Any] | None) -> MoveEffectType | None:
    if slug in WEATHER_MOVE_SLUGS:
        return MoveEffectType.WEATHER_SET
    if meta is None:
        return None
    ailment = meta.get("ailment", {})
    has_ailment = isinstance(ailment, dict) and ailment.get("name", "none") != "none"
    checks: list[tuple[bool, MoveEffectType]] = [
        (has_ailment, MoveEffectType.STATUS_INFLICT),
        ((meta.get("healing") or 0) > 0, MoveEffectType.HEAL),
        ((meta.get("drain") or 0) < 0, MoveEffectType.RECOIL),
        ((meta.get("flinch_chance") or 0) > 0, MoveEffectType.FLINCH),
        (meta.get("min_hits") is not None, MoveEffectType.MULTI_HIT),
    ]
    return next((effect for condition, effect in checks if condition), None)


def _build_effect_metadata(slug: str, data: dict[str, Any]) -> dict[str, Any] | None:
    meta = data.get("meta")
    stat_changes = data.get("stat_changes", [])

    parts: dict[str, Any] = {}

    if slug in WEATHER_MOVE_SLUGS:
        parts["weather"] = WEATHER_MOVE_SLUGS[slug]

    if meta:
        ailment = meta.get("ailment", {})
        if isinstance(ailment, dict) and ailment.get("name", "none") != "none":
            parts["ailment"] = ailment["name"]
        if meta.get("drain"):
            parts["drain"] = meta["drain"]
        if meta.get("healing"):
            parts["healing"] = meta["healing"]
        if meta.get("min_hits") is not None:
            parts["min_hits"] = meta["min_hits"]
            parts["max_hits"] = meta.get("max_hits")
        if meta.get("flinch_chance"):
            parts["flinch_chance"] = meta["flinch_chance"]
        if meta.get("crit_rate"):
            parts["crit_rate"] = meta["crit_rate"]

    if stat_changes:
        parts["stat_changes"] = [{"stat": sc["stat"]["name"], "change": sc["change"]} for sc in stat_changes]

    return parts or None


def transform_move(data: dict[str, Any]) -> dict[str, Any]:
    slug: str = data["name"]
    name = slug.replace("-", " ").title()

    description = _first_english_effect(data.get("effect_entries", []))
    if not description:
        for entry in data.get("flavor_text_entries", []):
            if entry.get("language", {}).get("name") == "en":
                description = entry["text"].replace("\n", " ").strip()
                break

    meta = data.get("meta")
    effect_type = _get_move_effect_type(slug, meta)
    if effect_type is None and data.get("stat_changes"):
        effect_type = MoveEffectType.STAT_CHANGE

    return {
        "slug": slug,
        "name": name,
        "description": description or f"Move: {name}",
        "move_type": CreatureType(data["type"]["name"]),
        "category": MoveCategory(data["damage_class"]["name"]),
        "power": data.get("power"),
        "accuracy": data.get("accuracy") or 100,
        "pp": data.get("pp") or 5,
        "priority": data.get("priority") or 0,
        "effect_type": effect_type,
        "effect_chance": data.get("effect_chance"),
        "effect_metadata": _build_effect_metadata(slug, data),
    }


# ---------------------------------------------------------------------------
# Upsert utility
# ---------------------------------------------------------------------------


async def upsert(session: AsyncSession, model: type[Any], data: dict[str, Any], conflict_column: str = "slug") -> None:
    stmt = pg_insert(model).values(**data)
    update_cols = {k: v for k, v in data.items() if k not in ("id", conflict_column, "created_at")}
    stmt = stmt.on_conflict_do_update(index_elements=[conflict_column], set_=update_cols)
    await session.execute(stmt)


# ---------------------------------------------------------------------------
# Default roles
# ---------------------------------------------------------------------------

DEFAULT_ROLES: list[dict[str, str]] = [
    {"slug": "player", "name": "Player", "description": "Default role for all players"},
    {"slug": "admin", "name": "Admin", "description": "Administrator with full access"},
]


# ---------------------------------------------------------------------------
# Seeders
# ---------------------------------------------------------------------------


async def seed_roles(session: AsyncSession) -> int:
    logger.info("[0/7] Seeding default roles...")

    count = 0
    for role_data in DEFAULT_ROLES:
        stmt = pg_insert(Role).values(**role_data)
        stmt = stmt.on_conflict_do_update(
            index_elements=["slug"],
            set_={k: v for k, v in role_data.items() if k != "slug"},
        )
        await session.execute(stmt)
        count += 1

    await session.commit()
    logger.info("[0/7] Seeding roles... {}/{} done", count, len(DEFAULT_ROLES))
    return count


async def seed_abilities(client: PokeAPIClient, session: AsyncSession, start: int, end: int) -> int:
    logger.info("[1/7] Collecting abilities from pokemon {}-{}...", start, end)

    # Fetch all pokemon to collect ability slugs
    pokemon_list = await asyncio.gather(*(client.fetch_pokemon(i) for i in range(start, end + 1)))

    ability_map: dict[str, bool] = {}  # slug -> is_hidden
    for pkmn in pokemon_list:
        for ab in pkmn.get("abilities", []):
            slug = ab["ability"]["name"]
            is_hidden = ab.get("is_hidden", False)
            if slug not in ability_map:
                ability_map[slug] = is_hidden

    logger.info("[1/7] Fetching {} unique abilities...", len(ability_map))

    ability_data_list = await asyncio.gather(
        *(client.fetch_ability(slug) for slug in ability_map),
        return_exceptions=True,
    )

    count = 0
    slugs = list(ability_map.keys())
    for i, result in enumerate(ability_data_list):
        slug = slugs[i]
        if isinstance(result, BaseException):
            logger.warning("Failed to fetch ability {}: {}", slug, result)
            continue
        try:
            data = transform_ability(result, is_hidden=ability_map[slug])
            await upsert(session, Ability, data)
            count += 1
        except Exception:
            logger.exception("Failed to transform ability {}", slug)

    await session.commit()
    logger.info("[1/7] Seeding abilities... {}/{} done", count, len(ability_map))
    return count


async def seed_creature_species(client: PokeAPIClient, session: AsyncSession, start: int, end: int) -> int:
    logger.info("[2/7] Fetching pokemon and species data for {}-{}...", start, end)

    overrides = load_tokemon_names()
    if overrides:
        logger.info("[2/7] Loaded {} name overrides from tokemon data", len(overrides))

    ids = list(range(start, end + 1))
    pokemon_results, species_results = await asyncio.gather(
        asyncio.gather(*(client.fetch_pokemon(i) for i in ids), return_exceptions=True),
        asyncio.gather(*(client.fetch_species(i) for i in ids), return_exceptions=True),
    )

    count = 0
    for i, pid in enumerate(ids):
        pkmn = pokemon_results[i]
        spec = species_results[i]
        if isinstance(pkmn, BaseException) or isinstance(spec, BaseException):
            logger.warning("Failed to fetch data for pokemon #{}: pkmn={}, spec={}", pid, pkmn, spec)
            continue
        try:
            data = transform_species(pkmn, spec, name_override=overrides.get(pid))
            await upsert(session, CreatureSpecies, data, conflict_column="pokedex_number")
            count += 1
        except Exception:
            logger.exception("Failed to transform species #{}", pid)

    await session.commit()
    logger.info("[2/7] Seeding species... {}/{} done", count, len(ids))
    return count


async def seed_items(client: PokeAPIClient, session: AsyncSession) -> int:
    logger.info("[3/7] Fetching item categories...")

    all_item_slugs: set[str] = set()
    for cat_name in ITEM_CATEGORIES:
        try:
            cat = await client.fetch_item_category(cat_name)
            for item in cat.get("items", []):
                all_item_slugs.add(item["name"])
        except Exception:
            logger.exception("Failed to fetch category {}", cat_name)

    # Only fetch items we have mappings for
    known_slugs = all_item_slugs & ITEM_EFFECT_VALUES.keys()
    # Also add any items from our mapping that might not be in these categories
    known_slugs |= ITEM_EFFECT_VALUES.keys()

    logger.info("[3/7] Fetching {} items...", len(known_slugs))

    item_results = await asyncio.gather(
        *(client.fetch_item(slug) for slug in known_slugs),
        return_exceptions=True,
    )

    count = 0
    slugs = list(known_slugs)
    for i, result in enumerate(item_results):
        slug = slugs[i]
        if isinstance(result, BaseException):
            logger.warning("Failed to fetch item {}: {}", slug, result)
            continue
        try:
            data = transform_item(result)
            if data is None:
                continue
            await upsert(session, ItemTemplate, data)
            count += 1
        except Exception:
            logger.exception("Failed to transform item {}", slug)

    await session.commit()
    logger.info("[3/7] Seeding items... {}/{} done", count, len(known_slugs))
    return count


async def seed_starters(session: AsyncSession) -> int:
    logger.info("[4/7] Setting up starter species...")

    count = 0
    for pokedex_number, display_order in STARTER_POKEDEX:
        result = await session.execute(
            select(CreatureSpecies.id).where(CreatureSpecies.pokedex_number == pokedex_number)
        )
        species_id = result.scalar_one_or_none()
        if species_id is None:
            logger.warning("Species #{} not found, skipping starter", pokedex_number)
            continue

        stmt = pg_insert(StarterSpecies).values(
            species_id=species_id,
            display_order=display_order,
            is_active=True,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["species_id"],
            set_={"display_order": display_order, "is_active": True},
        )
        await session.execute(stmt)
        count += 1

    await session.commit()
    logger.info("[4/7] Seeding starters... {}/{} done", count, len(STARTER_POKEDEX))
    return count


async def seed_moves(client: PokeAPIClient, session: AsyncSession, start: int, end: int) -> int:
    logger.info("[5/7] Collecting moves from pokemon {}-{}...", start, end)

    # Collect unique move slugs from all pokemon, filtered by TARGET_VERSION_GROUP
    move_slugs: set[str] = set()
    for pid in range(start, end + 1):
        pkmn = await client.fetch_pokemon(pid)
        for move_entry in pkmn.get("moves", []):
            for vgd in move_entry.get("version_group_details", []):
                if vgd.get("version_group", {}).get("name") == TARGET_VERSION_GROUP:
                    move_slugs.add(move_entry["move"]["name"])
                    break

    logger.info("[5/7] Fetching {} unique moves...", len(move_slugs))

    slug_list = sorted(move_slugs)
    move_results = await asyncio.gather(
        *(client.fetch_move(slug) for slug in slug_list),
        return_exceptions=True,
    )

    count = 0
    for i, result in enumerate(move_results):
        slug = slug_list[i]
        if isinstance(result, BaseException):
            logger.warning("Failed to fetch move {}: {}", slug, result)
            continue
        try:
            data = transform_move(result)
            await upsert(session, Move, data)
            count += 1
        except Exception:
            logger.exception("Failed to transform move {}", slug)

    await session.commit()
    logger.info("[5/7] Seeding moves... {}/{} done", count, len(slug_list))
    return count


async def seed_ability_pool(client: PokeAPIClient, session: AsyncSession, start: int, end: int) -> int:
    logger.info("[6/7] Seeding species ability pool for pokemon {}-{}...", start, end)

    # Pre-load maps from DB
    species_rows = await session.execute(select(CreatureSpecies.pokedex_number, CreatureSpecies.id))
    species_map: dict[int, uuid.UUID] = {row[0]: row[1] for row in species_rows}

    ability_rows = await session.execute(select(Ability.slug, Ability.id))
    ability_map: dict[str, uuid.UUID] = {row[0]: row[1] for row in ability_rows}

    count = 0
    for pid in range(start, end + 1):
        sid = species_map.get(pid)
        if sid is None:
            continue

        pkmn = await client.fetch_pokemon(pid)
        for ab in pkmn.get("abilities", []):
            ability_slug = ab["ability"]["name"]
            ability_id = ability_map.get(ability_slug)
            if ability_id is None:
                logger.warning("Ability {} not found in DB, skipping for pokemon #{}", ability_slug, pid)
                continue

            is_hidden: bool = ab.get("is_hidden", False)
            slot: int = ab["slot"] - 1
            if is_hidden:
                slot = 2

            values = {
                "species_id": sid,
                "ability_id": ability_id,
                "slot": slot,
                "is_hidden": is_hidden,
            }
            stmt = pg_insert(SpeciesAbilityPool).values(**values)
            stmt = stmt.on_conflict_do_update(
                constraint="species_ability_pool_species_id_slot_key",
                set_={"ability_id": ability_id, "is_hidden": is_hidden},
            )
            await session.execute(stmt)
            count += 1

    await session.commit()
    logger.info("[6/7] Seeding ability pool... {} entries done", count)
    return count


async def seed_learnsets(client: PokeAPIClient, session: AsyncSession, start: int, end: int) -> int:
    logger.info("[7/7] Seeding species learnsets for pokemon {}-{}...", start, end)

    # Pre-load maps from DB
    species_rows = await session.execute(select(CreatureSpecies.pokedex_number, CreatureSpecies.id))
    species_map: dict[int, uuid.UUID] = {row[0]: row[1] for row in species_rows}

    move_rows = await session.execute(select(Move.slug, Move.id))
    move_map: dict[str, uuid.UUID] = {row[0]: row[1] for row in move_rows}

    count = 0
    for pid in range(start, end + 1):
        sid = species_map.get(pid)
        if sid is None:
            continue

        pkmn = await client.fetch_pokemon(pid)
        for move_entry in pkmn.get("moves", []):
            move_slug = move_entry["move"]["name"]
            move_id = move_map.get(move_slug)
            if move_id is None:
                continue

            for vgd in move_entry.get("version_group_details", []):
                if vgd.get("version_group", {}).get("name") != TARGET_VERSION_GROUP:
                    continue

                method_name = vgd.get("move_learn_method", {}).get("name", "")
                learn_method = POKEAPI_LEARN_METHOD_MAP.get(method_name)
                if learn_method is None:
                    continue

                level_learned = vgd.get("level_learned_at", 0)
                level_required: int | None = None
                if learn_method == LearnMethod.LEVEL_UP:
                    level_required = max(level_learned, 1)

                values = {
                    "species_id": sid,
                    "move_id": move_id,
                    "learn_method": learn_method,
                    "level_required": level_required,
                }
                stmt = pg_insert(SpeciesLearnset).values(**values)
                stmt = stmt.on_conflict_do_update(
                    constraint="species_learnset_species_id_move_id_learn_method_key",
                    set_={"level_required": level_required},
                )
                await session.execute(stmt)
                count += 1

    await session.commit()
    logger.info("[7/7] Seeding learnsets... {} entries done", count)
    return count


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed tokemons-api database from PokeAPI")
    parser.add_argument("--range", default="1-151", help="Pokemon ID range, e.g. 1-151 (default: 1-151)")
    parser.add_argument("--skip-abilities", action="store_true", help="Skip seeding abilities")
    parser.add_argument("--skip-items", action="store_true", help="Skip seeding items")
    parser.add_argument("--skip-moves", action="store_true", help="Skip seeding moves")
    parser.add_argument("--skip-ability-pool", action="store_true", help="Skip seeding ability pool")
    parser.add_argument("--skip-learnsets", action="store_true", help="Skip seeding learnsets")
    parser.add_argument("--dry-run", action="store_true", help="Fetch data but don't write to DB")
    return parser.parse_args()


async def main() -> None:
    args = parse_args()

    start_str, end_str = args.range.split("-")
    start, end = int(start_str), int(end_str)

    logger.info(
        "Seed started: range={}-{}, skip_abilities={}, skip_items={}, skip_moves={}, "
        "skip_ability_pool={}, skip_learnsets={}, dry_run={}",
        start,
        end,
        args.skip_abilities,
        args.skip_items,
        args.skip_moves,
        args.skip_ability_pool,
        args.skip_learnsets,
        args.dry_run,
    )

    client = PokeAPIClient()
    try:
        async with AsyncSessionMaker() as session:
            await seed_roles(session)

            if not args.skip_abilities:
                await seed_abilities(client, session, start, end)

            await seed_creature_species(client, session, start, end)

            if not args.skip_items:
                await seed_items(client, session)

            await seed_starters(session)

            if not args.skip_moves:
                await seed_moves(client, session, start, end)

            if not args.skip_ability_pool:
                await seed_ability_pool(client, session, start, end)

            if not args.skip_learnsets:
                await seed_learnsets(client, session, start, end)

            if args.dry_run:
                await session.rollback()
                logger.info("Dry run — all changes rolled back")
            else:
                logger.info("Seed completed successfully!")
    finally:
        await client.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Seed interrupted")
        sys.exit(1)
    except Exception:
        import traceback

        traceback.print_exc()
        sys.exit(1)
