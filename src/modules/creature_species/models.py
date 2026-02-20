import enum
import uuid
from datetime import datetime

from sqlalchemy import Integer, String, Text, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import SAModel
from src.modules.creature_species.constants import AbilityEffectType, CreatureType


def _enum_values(e: type[enum.Enum]) -> list[str]:
    return [m.value for m in e]


class CreatureSpecies(SAModel):
    __tablename__ = "creature_species"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    pokedex_number: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text)

    # Base stats
    base_hp: Mapped[int] = mapped_column(Integer)
    base_attack: Mapped[int] = mapped_column(Integer)
    base_defense: Mapped[int] = mapped_column(Integer)
    base_special_attack: Mapped[int] = mapped_column(Integer)
    base_special_defense: Mapped[int] = mapped_column(Integer)
    base_speed: Mapped[int] = mapped_column(Integer)
    base_experience_yield: Mapped[int] = mapped_column(Integer)

    # EV yields
    ev_hp: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_attack: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_defense: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_special_attack: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_special_defense: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_speed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Types
    primary_type: Mapped[CreatureType] = mapped_column(
        postgresql.ENUM(CreatureType, name="creaturetype", create_type=False, values_callable=_enum_values),
    )
    secondary_type: Mapped[CreatureType | None] = mapped_column(
        postgresql.ENUM(CreatureType, name="creaturetype", create_type=False, values_callable=_enum_values),
    )

    # Catch & breeding
    catch_rate: Mapped[int] = mapped_column(Integer, default=128, server_default="128")
    egg_groups: Mapped[list[str]] = mapped_column(postgresql.JSONB, default=list, server_default="[]")
    gender_ratio: Mapped[int | None] = mapped_column(Integer)
    hatch_steps: Mapped[int] = mapped_column(Integer, default=5000, server_default="5000")

    # Sprites
    sprite_front: Mapped[str | None] = mapped_column(String(500))
    sprite_back: Mapped[str | None] = mapped_column(String(500))
    sprite_front_shiny: Mapped[str | None] = mapped_column(String(500))
    sprite_back_shiny: Mapped[str | None] = mapped_column(String(500))

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Ability(SAModel):
    __tablename__ = "abilities"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    effect_type: Mapped[AbilityEffectType] = mapped_column(
        postgresql.ENUM(AbilityEffectType, name="abilityeffecttype", create_type=False, values_callable=_enum_values),
    )
    effect_value: Mapped[int] = mapped_column(Integer)
    effect_metadata: Mapped[dict[str, object] | None] = mapped_column(postgresql.JSONB)
    is_hidden: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
