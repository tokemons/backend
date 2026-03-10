import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel, enum_values
from src.modules.battles.constants import BattleStatus, BattleType

if TYPE_CHECKING:
    from src.modules.characters.models import PlayerCharacter
    from src.modules.maps.models import Map
    from src.modules.player_creatures.models import PlayerCreature


class Battle(SAModel):
    __tablename__ = "battles"
    __table_args__ = (Index("battles_initiator_character_id_status_idx", "initiator_character_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    initiator_character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="RESTRICT"),
        index=True,
    )
    opponent_character_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("player_characters.id", ondelete="RESTRICT"),
    )
    initiator_creature_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="RESTRICT"),
    )
    opponent_creature_id: Mapped[uuid.UUID] = mapped_column()  # No FK — may be wild creature
    map_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("maps.id", ondelete="SET NULL"),
    )
    status: Mapped[BattleStatus] = mapped_column(
        postgresql.ENUM(BattleStatus, name="battlestatus", create_type=False, values_callable=enum_values),
        default=BattleStatus.ACTIVE,
        server_default=BattleStatus.ACTIVE.value,
    )
    winner_character_id: Mapped[uuid.UUID | None] = mapped_column()
    battle_type: Mapped[BattleType] = mapped_column(
        postgresql.ENUM(BattleType, name="battletype", create_type=False, values_callable=enum_values),
    )
    total_turns: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    # Relationships
    initiator_character: Mapped["PlayerCharacter"] = relationship(
        foreign_keys=[initiator_character_id],
        lazy="noload",
    )
    opponent_character: Mapped["PlayerCharacter | None"] = relationship(
        foreign_keys=[opponent_character_id],
        lazy="noload",
    )
    initiator_creature: Mapped["PlayerCreature"] = relationship(
        foreign_keys=[initiator_creature_id],
        lazy="noload",
    )
    map: Mapped["Map | None"] = relationship(
        foreign_keys=[map_id],
        lazy="noload",
    )
    turns: Mapped[list["BattleTurn"]] = relationship(
        back_populates="battle",
        cascade="all, delete-orphan",
        lazy="noload",
    )


class BattleTurn(SAModel):
    __tablename__ = "battle_turns"
    __table_args__ = (UniqueConstraint("battle_id", "turn_number"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    battle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("battles.id", ondelete="CASCADE"),
        index=True,
    )
    turn_number: Mapped[int] = mapped_column(Integer)
    initiator_action: Mapped[str] = mapped_column(String(20))
    opponent_action: Mapped[str] = mapped_column(String(20))
    initiator_move_id: Mapped[uuid.UUID | None] = mapped_column()
    opponent_move_id: Mapped[uuid.UUID | None] = mapped_column()
    events: Mapped[list[dict[str, object]]] = mapped_column(
        postgresql.JSONB,
        default=list,
        server_default="[]",
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    battle: Mapped["Battle"] = relationship(
        back_populates="turns",
        lazy="noload",
    )
