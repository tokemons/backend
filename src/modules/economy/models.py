import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel

if TYPE_CHECKING:
    from src.modules.items.models import ItemTemplate


class Shop(SAModel):
    __tablename__ = "shops"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    map_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("maps.id", ondelete="SET NULL"),
        nullable=True,
    )
    x: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    y: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    items: Mapped[list["ShopItem"]] = relationship(
        back_populates="shop",
        lazy="noload",
        cascade="all, delete-orphan",
    )


class ShopItem(SAModel):
    __tablename__ = "shop_items"
    __table_args__ = (UniqueConstraint("shop_id", "item_template_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    shop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("shops.id", ondelete="CASCADE"),
        index=True,
    )
    item_template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("item_templates.id", ondelete="CASCADE"),
        index=True,
    )
    price_override: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stock_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_stock: Mapped[int | None] = mapped_column(Integer, nullable=True)

    shop: Mapped["Shop"] = relationship(
        back_populates="items",
        lazy="noload",
    )
    item_template: Mapped["ItemTemplate"] = relationship(lazy="noload")


class AuctionListing(SAModel):
    __tablename__ = "auction_listings"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_auction_listings_quantity_positive"),
        CheckConstraint("starting_price > 0", name="ck_auction_listings_starting_price_positive"),
        CheckConstraint("current_bid >= 0", name="ck_auction_listings_current_bid_non_negative"),
        CheckConstraint("bid_increment > 0", name="ck_auction_listings_bid_increment_positive"),
        Index("ix_auction_listings_status_end_time", "status", "end_time"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    seller_character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="CASCADE"),
        index=True,
    )
    item_template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("item_templates.id", ondelete="CASCADE"),
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer)
    item_name: Mapped[str] = mapped_column(String(100))
    starting_price: Mapped[int] = mapped_column(Integer)
    buyout_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_bid: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    bid_increment: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    duration_hours: Mapped[int] = mapped_column(Integer)
    end_time: Mapped[datetime] = mapped_column()
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    winner_character_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("player_characters.id", ondelete="SET NULL"),
        nullable=True,
    )
    winning_bid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    bids: Mapped[list["AuctionBid"]] = relationship(
        back_populates="listing",
        lazy="noload",
        cascade="all, delete-orphan",
    )


class AuctionBid(SAModel):
    __tablename__ = "auction_bids"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_auction_bids_amount_positive"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("auction_listings.id", ondelete="CASCADE"),
        index=True,
    )
    bidder_character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="CASCADE"),
        index=True,
    )
    amount: Mapped[int] = mapped_column(Integer)
    is_buyout: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_winning: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_refunded: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    refunded_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    listing: Mapped["AuctionListing"] = relationship(
        back_populates="bids",
        lazy="noload",
    )
