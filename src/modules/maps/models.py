import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import SAModel
from src.modules.maps.constants import Weather


def _enum_values(e: type[enum.Enum]) -> list[str]:
    return [m.value for m in e]


class Map(SAModel):
    __tablename__ = "maps"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    tiled_map_path: Mapped[str] = mapped_column(String(255))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    default_spawn_x: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    default_spawn_y: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    collision_data: Mapped[list[list[int]] | None] = mapped_column(postgresql.JSONB)
    weather: Mapped[Weather] = mapped_column(
        postgresql.ENUM(Weather, name="weather", create_type=False, values_callable=_enum_values),
        default=Weather.CLEAR,
        server_default=Weather.CLEAR.value,
    )
    access_conditions: Mapped[dict[str, Any] | None] = mapped_column(postgresql.JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class MapPortal(SAModel):
    __tablename__ = "map_portals"
    __table_args__ = (
        Index("map_portals_from_map_id_from_x_from_y_idx", "from_map_id", "from_x", "from_y"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    from_map_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("maps.id", ondelete="CASCADE"),
        index=True,
    )
    from_x: Mapped[int] = mapped_column(Integer)
    from_y: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    height: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    to_map_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("maps.id", ondelete="CASCADE"),
        index=True,
    )
    to_x: Mapped[int] = mapped_column(Integer)
    to_y: Mapped[int] = mapped_column(Integer)
    conditions: Mapped[dict[str, Any] | None] = mapped_column(postgresql.JSONB)
    name: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
