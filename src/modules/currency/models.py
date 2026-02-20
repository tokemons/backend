import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel

if TYPE_CHECKING:
    from src.modules.characters.models import PlayerCharacter


class CurrencyAccount(SAModel):
    __tablename__ = "currency_accounts"
    __table_args__ = (
        UniqueConstraint("owner_character_id", "currency_code"),
        CheckConstraint("balance >= 0", name="balance_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="CASCADE"),
        index=True,
    )
    currency_code: Mapped[str] = mapped_column(String(16))
    balance: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    owner_character: Mapped["PlayerCharacter"] = relationship(
        foreign_keys=[owner_character_id],
        lazy="noload",
    )
    transactions: Mapped[list["CurrencyTransaction"]] = relationship(
        back_populates="account",
        lazy="noload",
    )


class CurrencyTransaction(SAModel):
    __tablename__ = "currency_transactions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("currency_accounts.id", ondelete="CASCADE"),
        index=True,
    )
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(50))
    reference_type: Mapped[str | None] = mapped_column(String(50))
    reference_id: Mapped[uuid.UUID | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    account: Mapped["CurrencyAccount"] = relationship(
        back_populates="transactions",
        lazy="noload",
    )
