import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel

if TYPE_CHECKING:
    from src.modules.characters.models import PlayerCharacter
    from src.modules.items.models import ItemTemplate


class PlayerInventory(SAModel):
    __tablename__ = "player_inventory"
    __table_args__ = (
        UniqueConstraint("character_id", "item_template_id"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="CASCADE"),
        index=True,
    )
    item_template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("item_templates.id", ondelete="CASCADE"),
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    character: Mapped["PlayerCharacter"] = relationship(lazy="noload", foreign_keys=[character_id])
    item_template: Mapped["ItemTemplate"] = relationship(lazy="noload", foreign_keys=[item_template_id])
