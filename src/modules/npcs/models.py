import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel, enum_values
from src.modules.characters.constants import Direction


class NPC(SAModel):
    __tablename__ = "npcs"
    __table_args__ = (Index("npcs_map_id_x_y_idx", "map_id", "x", "y"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    npc_type: Mapped[str] = mapped_column(String(20), default="generic", server_default="generic")
    map_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("maps.id", ondelete="CASCADE"),
        index=True,
    )
    x: Mapped[int] = mapped_column(Integer)
    y: Mapped[int] = mapped_column(Integer)
    sprite_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    direction: Mapped[str] = mapped_column(
        PG_ENUM(*enum_values(Direction), name="direction_type", create_type=False),
        default=Direction.DOWN.value,
        server_default=Direction.DOWN.value,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    dialogue_nodes: Mapped[list["DialogueNode"]] = relationship(
        back_populates="npc",
        cascade="all, delete-orphan",
        lazy="noload",
    )


class DialogueNode(SAModel):
    __tablename__ = "dialogue_nodes"
    __table_args__ = (UniqueConstraint("npc_id", "node_key"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    npc_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("npcs.id", ondelete="CASCADE"),
        index=True,
    )
    node_key: Mapped[str] = mapped_column(String(50))
    text: Mapped[str] = mapped_column(Text)
    is_root: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    condition: Mapped[dict[str, Any] | None] = mapped_column(postgresql.JSONB, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    npc: Mapped["NPC"] = relationship(back_populates="dialogue_nodes", lazy="noload")
    choices: Mapped[list["DialogueChoice"]] = relationship(
        back_populates="from_node",
        foreign_keys="DialogueChoice.from_node_id",
        cascade="all, delete-orphan",
        lazy="noload",
    )


class DialogueChoice(SAModel):
    __tablename__ = "dialogue_choices"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    from_node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dialogue_nodes.id", ondelete="CASCADE"),
        index=True,
    )
    to_node_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("dialogue_nodes.id"),
        nullable=True,
    )
    label: Mapped[str] = mapped_column(String(200))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    action: Mapped[dict[str, Any] | None] = mapped_column(postgresql.JSONB, nullable=True)

    from_node: Mapped["DialogueNode"] = relationship(
        back_populates="choices",
        foreign_keys=[from_node_id],
        lazy="noload",
    )
