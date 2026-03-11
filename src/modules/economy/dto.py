import uuid
from datetime import datetime

from pydantic import Field

from src.core.types.dto import BaseDTO

# ── Shop DTOs ─────────────────────────────────────────


class ShopCreateDTO(BaseDTO):
    slug: str = Field(max_length=50)
    name: str = Field(max_length=100)
    map_id: uuid.UUID | None = None
    x: int = 0
    y: int = 0


class ShopUpdateDTO(BaseDTO):
    slug: str | None = Field(default=None, max_length=50)
    name: str | None = Field(default=None, max_length=100)
    map_id: uuid.UUID | None = None
    x: int | None = None
    y: int | None = None


class ShopSimpleDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str


class ShopItemReadDTO(BaseDTO):
    id: uuid.UUID
    shop_id: uuid.UUID
    item_template_id: uuid.UUID
    item_name: str
    price: int
    stock_limit: int | None
    current_stock: int | None


class ShopReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    map_id: uuid.UUID | None
    x: int
    y: int
    created_at: datetime
    updated_at: datetime
    items: list[ShopItemReadDTO] = Field(default_factory=list)


class ShopItemCreateDTO(BaseDTO):
    item_template_id: uuid.UUID
    price_override: int | None = None
    stock_limit: int | None = None


class BuyRequestDTO(BaseDTO):
    item_template_id: uuid.UUID
    quantity: int = Field(ge=1)


class SellRequestDTO(BaseDTO):
    item_template_id: uuid.UUID
    quantity: int = Field(ge=1)


class ShopTransactionResultDTO(BaseDTO):
    item_template_id: uuid.UUID
    quantity: int
    total_price: int
    new_balance: int


# ── Auction DTOs ──────────────────────────────────────


class AuctionListingCreateDTO(BaseDTO):
    item_template_id: uuid.UUID
    quantity: int = Field(ge=1)
    starting_price: int = Field(ge=1)
    buyout_price: int | None = None
    bid_increment: int = Field(default=1, ge=1)
    duration_hours: int = Field(ge=12, le=48)


class AuctionListingReadDTO(BaseDTO):
    id: uuid.UUID
    seller_character_id: uuid.UUID
    item_template_id: uuid.UUID
    quantity: int
    item_name: str
    starting_price: int
    buyout_price: int | None
    current_bid: int
    bid_increment: int
    duration_hours: int
    end_time: datetime
    status: str
    winner_character_id: uuid.UUID | None
    winning_bid: int | None
    settled_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AuctionBidReadDTO(BaseDTO):
    id: uuid.UUID
    listing_id: uuid.UUID
    bidder_character_id: uuid.UUID
    amount: int
    is_buyout: bool
    is_winning: bool
    is_refunded: bool
    refunded_at: datetime | None
    created_at: datetime


class AuctionListingDetailDTO(BaseDTO):
    id: uuid.UUID
    seller_character_id: uuid.UUID
    item_template_id: uuid.UUID
    quantity: int
    item_name: str
    starting_price: int
    buyout_price: int | None
    current_bid: int
    bid_increment: int
    duration_hours: int
    end_time: datetime
    status: str
    winner_character_id: uuid.UUID | None
    winning_bid: int | None
    settled_at: datetime | None
    created_at: datetime
    updated_at: datetime
    bids: list[AuctionBidReadDTO] = Field(default_factory=list)


class PlaceBidRequestDTO(BaseDTO):
    amount: int = Field(ge=1)


class AuctionSettlementResultDTO(BaseDTO):
    settled_count: int
