import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel

if TYPE_CHECKING:
    from src.modules.creature_species.models import CreatureSpecies


class WildSpawnZone(SAModel):
    __tablename__ = "wild_spawn_zones"
    __table_args__ = (
        Index("wild_spawn_zones_map_id_x_y_idx", "map_id", "x", "y"),
        CheckConstraint("encounter_chance >= 0 AND encounter_chance <= 100", name="encounter_chance_range"),
        CheckConstraint("min_level >= 1", name="min_level_positive"),
        CheckConstraint("max_level >= min_level", name="max_level_gte_min"),
        CheckConstraint("width >= 1", name="width_positive"),
        CheckConstraint("height >= 1", name="height_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    map_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("maps.id", ondelete="CASCADE"),
        index=True,
    )
    name: Mapped[str | None] = mapped_column(String(100))
    x: Mapped[int] = mapped_column(Integer)
    y: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    height: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    encounter_chance: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    min_level: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    max_level: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    species: Mapped[list["WildSpawnSpecies"]] = relationship(
        back_populates="spawn_zone",
        cascade="all, delete-orphan",
        lazy="noload",
    )


class WildSpawnSpecies(SAModel):
    __tablename__ = "wild_spawn_species"
    __table_args__ = (UniqueConstraint("spawn_zone_id", "species_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    spawn_zone_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("wild_spawn_zones.id", ondelete="CASCADE"),
        index=True,
    )
    species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="RESTRICT"),
        index=True,
    )
    weight: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    min_level_override: Mapped[int | None] = mapped_column(Integer)
    max_level_override: Mapped[int | None] = mapped_column(Integer)
    spawn_time_periods: Mapped[list[str]] = mapped_column(postgresql.JSONB, default=list, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    spawn_zone: Mapped["WildSpawnZone"] = relationship(
        back_populates="species",
        lazy="noload",
    )
    creature_species: Mapped["CreatureSpecies"] = relationship(lazy="noload")


class WildCreatureInstance(SAModel):
    __tablename__ = "wild_creature_instances"
    __table_args__ = (
        CheckConstraint("level >= 1", name="level_positive"),
        CheckConstraint("current_hp >= 0", name="current_hp_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="RESTRICT"),
        index=True,
    )
    level: Mapped[int] = mapped_column(Integer)
    current_hp: Mapped[int] = mapped_column(Integer)
    max_hp: Mapped[int] = mapped_column(Integer)
    attack: Mapped[int] = mapped_column(Integer)
    defense: Mapped[int] = mapped_column(Integer)
    special_attack: Mapped[int] = mapped_column(Integer)
    special_defense: Mapped[int] = mapped_column(Integer)
    speed: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    encounter_battle_id: Mapped[uuid.UUID | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    creature_species: Mapped["CreatureSpecies"] = relationship(lazy="noload")
