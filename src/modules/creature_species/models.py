import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import SAModel, enum_values
from src.modules.creature_species.constants import (
    AbilityEffectType,
    CreatureType,
    LearnMethod,
    MoveCategory,
    MoveEffectType,
)


class CreatureSpecies(SAModel):
    __tablename__ = "creature_species"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    tokedex_number: Mapped[int] = mapped_column(Integer, unique=True, index=True)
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
        postgresql.ENUM(CreatureType, name="creaturetype", create_type=False, values_callable=enum_values),
    )
    secondary_type: Mapped[CreatureType | None] = mapped_column(
        postgresql.ENUM(CreatureType, name="creaturetype", create_type=False, values_callable=enum_values),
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
        postgresql.ENUM(AbilityEffectType, name="abilityeffecttype", create_type=False, values_callable=enum_values),
    )
    effect_value: Mapped[int] = mapped_column(Integer)
    effect_metadata: Mapped[dict[str, object] | None] = mapped_column(postgresql.JSONB)
    is_hidden: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Move(SAModel):
    __tablename__ = "moves"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    move_type: Mapped[CreatureType] = mapped_column(
        postgresql.ENUM(CreatureType, name="creaturetype", create_type=False, values_callable=enum_values),
    )
    category: Mapped[MoveCategory] = mapped_column(
        postgresql.ENUM(MoveCategory, name="movecategory", create_type=False, values_callable=enum_values),
    )
    power: Mapped[int | None] = mapped_column(Integer)
    accuracy: Mapped[int] = mapped_column(Integer)
    pp: Mapped[int] = mapped_column(Integer)
    priority: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    effect_type: Mapped[MoveEffectType | None] = mapped_column(
        postgresql.ENUM(MoveEffectType, name="moveeffecttype", create_type=False, values_callable=enum_values),
    )
    effect_chance: Mapped[int | None] = mapped_column(Integer)
    effect_metadata: Mapped[dict[str, object] | None] = mapped_column(postgresql.JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class SpeciesAbilityPool(SAModel):
    __tablename__ = "species_ability_pool"
    __table_args__ = (
        UniqueConstraint("species_id", "slot"),
        UniqueConstraint("species_id", "ability_id"),
        CheckConstraint("slot >= 0 AND slot <= 2", name="slot_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="CASCADE"),
        index=True,
    )
    ability_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("abilities.id", ondelete="CASCADE"),
    )
    slot: Mapped[int] = mapped_column(Integer)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class SpeciesLearnset(SAModel):
    __tablename__ = "species_learnset"
    __table_args__ = (
        UniqueConstraint("species_id", "move_id", "learn_method"),
        CheckConstraint("level_required IS NULL OR level_required >= 1", name="level_required_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="CASCADE"),
        index=True,
    )
    move_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("moves.id", ondelete="CASCADE"),
        index=True,
    )
    learn_method: Mapped[LearnMethod] = mapped_column(
        postgresql.ENUM(LearnMethod, name="learnmethod", create_type=False, values_callable=enum_values),
    )
    level_required: Mapped[int | None] = mapped_column(Integer)
