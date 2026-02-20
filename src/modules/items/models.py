import uuid
from datetime import datetime

from sqlalchemy import Boolean, Integer, String, Text, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import SAModel


class ItemTemplate(SAModel):
    __tablename__ = "item_templates"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    item_type: Mapped[str] = mapped_column(String(20), default="misc", server_default="misc")
    stackable: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    max_stack: Mapped[int | None] = mapped_column(Integer, nullable=True)
    base_buy_price: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    base_sell_price: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    effect_type: Mapped[str] = mapped_column(String(30), default="none", server_default="none")
    effect_value: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_tradeable: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    item_metadata: Mapped[dict[str, object] | None] = mapped_column(postgresql.JSONB, nullable=True)
    external_asset_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    external_asset_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
