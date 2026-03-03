import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, ClassVar

from sqlalchemy import UUID, DateTime, MetaData
from sqlalchemy.orm import DeclarativeBase

if TYPE_CHECKING:
    import enum


def enum_values(e: type[enum.Enum]) -> list[str]:
    """Extract string values from an Enum for PostgreSQL ENUM columns."""
    return [m.value for m in e]


POSTGRES_NAMING_CONVENTION = {
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "fk": "%(table_name)s_%(column_0_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}


class SAModel(DeclarativeBase):
    __tablename__: str
    metadata = MetaData(naming_convention=POSTGRES_NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[type, Any]] = {
        datetime: DateTime(timezone=True),
        uuid.UUID: UUID,
    }
