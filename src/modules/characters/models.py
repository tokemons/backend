import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel, enum_values
from src.modules.characters.constants import Direction

if TYPE_CHECKING:
    from src.modules.auth.models import User
    from src.modules.maps.models import Map


class PlayerCharacter(SAModel):
    __tablename__ = "player_characters"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.public_key"),
        unique=True,
        index=True,
    )
    display_name: Mapped[str] = mapped_column(String(50), unique=True)
    current_map_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("maps.id"),
        index=True,
    )
    x: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    y: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    direction: Mapped[str] = mapped_column(
        PG_ENUM(*enum_values(Direction), name="direction_type", create_type=False),
        default=Direction.DOWN.value,
        server_default=Direction.DOWN.value,
    )
    last_active_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    user: Mapped["User"] = relationship(
        foreign_keys=[user_id],
        primaryjoin="PlayerCharacter.user_id == User.public_key",
        lazy="noload",
    )
    current_map: Mapped["Map | None"] = relationship(
        foreign_keys=[current_map_id],
        lazy="noload",
    )
    rebate_account: Mapped["RebateAccount | None"] = relationship(
        back_populates="character",
        uselist=False,
        lazy="noload",
    )


class RebateAccount(SAModel):
    __tablename__ = "rebate_accounts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id"),
        unique=True,
        index=True,
    )
    rebate_credits: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    total_failed_catches: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_failed_catch_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    character: Mapped["PlayerCharacter"] = relationship(
        back_populates="rebate_account",
        lazy="noload",
    )
