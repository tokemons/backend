import uuid
from datetime import UTC, datetime

from src.modules.creature_species.dto import CreatureSpeciesCreateDTO, CreatureSpeciesReadDTO

BULBASAUR_DEFAULTS: dict[str, object] = {
    "slug": "bulbasaur",
    "name": "Bulbasaur",
    "pokedex_number": 1,
    "base_hp": 45,
    "base_attack": 49,
    "base_defense": 49,
    "base_special_attack": 65,
    "base_special_defense": 65,
    "base_speed": 45,
    "base_experience_yield": 64,
    "primary_type": "grass",
    "secondary_type": "poison",
}


def build_species_payload(**overrides: object) -> dict[str, object]:
    defaults = {**BULBASAUR_DEFAULTS}
    defaults.update(overrides)
    return defaults


def build_species_create_dto(**overrides: object) -> CreatureSpeciesCreateDTO:
    defaults = {**BULBASAUR_DEFAULTS}
    defaults.update(overrides)
    return CreatureSpeciesCreateDTO(**defaults)  # type: ignore[arg-type]


def build_species_read_dto(**overrides: object) -> CreatureSpeciesReadDTO:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        **BULBASAUR_DEFAULTS,
        "description": None,
        "ev_hp": 0,
        "ev_attack": 0,
        "ev_defense": 0,
        "ev_special_attack": 1,
        "ev_special_defense": 0,
        "ev_speed": 0,
        "catch_rate": 45,
        "egg_groups": ["monster", "grass"],
        "gender_ratio": 87,
        "hatch_steps": 5120,
        "sprite_front": None,
        "sprite_back": None,
        "sprite_front_shiny": None,
        "sprite_back_shiny": None,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return CreatureSpeciesReadDTO(**defaults)  # type: ignore[arg-type]
