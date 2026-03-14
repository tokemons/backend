# Game Economy

The game economy handles two currencies, NPC shops, player-to-player trading, and an auction house. Every currency movement is logged in an append-only audit trail. All money flows use the same `credit`/`debit` primitives from the `currency` module.

## Currency System

Two currencies operate in the game:

| Currency | Code | Purpose |
|----------|------|---------|
| Gold | `GOLD` | Primary soft currency. Earned through gameplay, spent in shops and auctions. |
| TokeCoin | `TOKECOIN` | Premium currency. Used for breeding, crafting, and special transactions. |

New characters start with 500 GOLD and 500 TOKECOIN (`settings.economy.starting_gold`, `settings.economy.starting_tokecoin`).

### Currency Accounts

```python
# src/modules/currency/models.py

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
```

Each character has one `CurrencyAccount` per currency code. The `UNIQUE(owner_character_id, currency_code)` constraint prevents duplicates. The `CHECK(balance >= 0)` constraint enforces non-negative balances at the database level.

### Audit Log

Every balance change creates a `CurrencyTransaction` record. The `amount` is positive for credits and negative for debits.

```python
# src/modules/currency/models.py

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
```

The `reason` field uses standardized codes. The `reference_type` and `reference_id` fields link back to the source entity (e.g., a trade or auction).

### Credit and Debit

```python
# src/modules/currency/services.py

async def credit(session: AsyncSession, op: CurrencyOperationDTO) -> None:
    account = await account_repo.get_or_create(op.character_id, op.currency_code)
    account.balance += op.amount
    # ... creates CurrencyTransaction with positive amount

async def debit(session: AsyncSession, op: CurrencyOperationDTO) -> None:
    account = await account_repo.get_account(op.character_id, op.currency_code)
    if account.balance < op.amount:
        raise ValidationError("Insufficient funds")
    account.balance -= op.amount
    # ... creates CurrencyTransaction with negative amount
```

Both functions validate the amount is positive before proceeding. `debit` raises `ValidationError` when balance is insufficient. `credit` auto-creates the account if it does not exist yet.

### Reason Codes

| Code | Context |
|------|---------|
| `CHARACTER_CREATION` | Starting balance grant |
| `SHOP_BUY` | Buying from NPC shop |
| `SHOP_SELL` | Selling to NPC shop |
| `AUCTION_BID` | Currency escrowed for auction bid |
| `AUCTION_OUTBID_REFUND` | Refund to outbid bidder |
| `AUCTION_SALE` | Payment to auction seller |
| `BREEDING_OFF_CHAIN` | Off-chain breeding fee |
| `TRANSFER_OUT:<reason>` | Outgoing player-to-player transfer |
| `TRANSFER_IN:<reason>` | Incoming player-to-player transfer |

### Currency API

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/v1/currency/balance` | All balances for current character |
| `GET` | `/v1/currency/balance/{currency_code}` | Balance for a specific currency |
| `GET` | `/v1/currency/history` | Paginated transaction history (query: `currency_code`, `limit`, `offset`) |

## Shops

NPC shops sell and buy items for GOLD. Each shop is identified by a unique `slug` and optionally placed on a map.

### Shop Model

```python
# src/modules/economy/models.py

class ShopItem(SAModel):
    __tablename__ = "shop_items"
    __table_args__ = (UniqueConstraint("shop_id", "item_template_id"),)

    shop_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"))
    item_template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("item_templates.id", ondelete="CASCADE"))
    price_override: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stock_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_stock: Mapped[int | None] = mapped_column(Integer, nullable=True)
```

`price_override` replaces the item template's `base_buy_price` when set. `stock_limit = None` means infinite stock.

### Buy Flow

```python
# src/modules/economy/services/shop_service.py (inside buy_item())

price = shop_item.price_override if shop_item.price_override is not None else shop_item.item_template.base_buy_price
total_price = price * data.quantity

await debit(session, CurrencyOperationDTO(
    character_id=character_id,
    currency_code="GOLD",
    amount=total_price,
    reason="SHOP_BUY",
))

await add_to_inventory(session, character_id, data.item_template_id, data.quantity)
```

The service checks stock availability, calculates the price, debits GOLD, and adds the item to inventory. Stock is decremented if `stock_limit` is set.

### Sell Flow

```python
# src/modules/economy/services/shop_service.py (inside sell_item())

sell_price = item_template.base_sell_price * data.quantity
await remove_from_inventory(session, character_id, data.item_template_id, data.quantity)
await credit(session, CurrencyOperationDTO(
    character_id=character_id,
    currency_code="GOLD",
    amount=sell_price,
    reason="SHOP_SELL",
))
```

Only tradeable items (`item_template.is_tradeable`) can be sold. The sell price always uses `base_sell_price` from the item template.

### Shop API

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/v1/economy/shops` | Optional | List all shops |
| `GET` | `/v1/economy/shops/{slug}` | Optional | Get shop with item details |
| `POST` | `/v1/economy/shops/{slug}/buy` | Required | Buy item from shop |
| `POST` | `/v1/economy/shops/{slug}/sell` | Required | Sell item to shop |

## Trading

Player-to-player trading operates via WebSocket. Both parties set their offers (items + currency), confirm, and the trade settles atomically.

### Settlement Rules

- Both players must confirm (`initiator_confirmed` and `partner_confirmed`).
- All offered items must be tradeable and the player must have sufficient quantity.
- Currency balance is validated before settlement.
- Final validation re-runs immediately before executing transfers to prevent race conditions.
- Settlement is atomic: currency transfers and item transfers for both sides happen in a single database transaction.

### Trade Statuses

| Status | Meaning |
|--------|---------|
| `pending` | Trade request sent, awaiting partner response |
| `active` | Both parties connected, offers being negotiated |
| `completed` | Settlement successful |
| `cancelled` | One party cancelled |
| `expired` | Trade timed out |

### WebSocket Message Types

Trading uses four message types through the game WebSocket connection: `TradeRequest`, `UpdateOffer`, `Confirm`, and `Cancel`.

## Auctions

The auction house allows players to list items for time-limited bidding. Currency and items are escrowed throughout the auction lifecycle.

### Auction Listing

```python
# src/modules/economy/models.py

class AuctionListing(SAModel):
    __tablename__ = "auction_listings"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_auction_listings_quantity_positive"),
        CheckConstraint("starting_price > 0", name="ck_auction_listings_starting_price_positive"),
        CheckConstraint("current_bid >= 0", name="ck_auction_listings_current_bid_non_negative"),
        CheckConstraint("bid_increment > 0", name="ck_auction_listings_bid_increment_positive"),
        Index("ix_auction_listings_status_end_time", "status", "end_time"),
    )

    seller_character_id: Mapped[uuid.UUID] = mapped_column(...)
    item_template_id: Mapped[uuid.UUID] = mapped_column(...)
    quantity: Mapped[int] = mapped_column(Integer)
    starting_price: Mapped[int] = mapped_column(Integer)
    buyout_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_bid: Mapped[int] = mapped_column(Integer, default=0)
    bid_increment: Mapped[int] = mapped_column(Integer, default=1)
    duration_hours: Mapped[int] = mapped_column(Integer)
    end_time: Mapped[datetime] = mapped_column()
    status: Mapped[str] = mapped_column(String(20), default="active")
```

The composite index on `(status, end_time)` optimizes the settlement query that finds expired active listings.

### Listing Lifecycle

```
CREATE listing  -->  ACTIVE  -->  bids placed  -->  end_time reached  -->  SETTLED (winner exists)
                                                                      -->  EXPIRED (no bids)
                            -->  buyout  -->  COMPLETED (instant settlement)
                            -->  cancel (no bids)  -->  CANCELLED
```

### Escrow Pattern

Items and currency are escrowed to prevent double-spending:

1. **Listing creation**: Item removed from seller's inventory.
2. **Bid placement**: GOLD debited from bidder's account.
3. **Outbid**: Previous highest bidder's GOLD is refunded.
4. **Settlement**: Item transferred to winner. Seller receives GOLD minus marketplace fee.
5. **Cancellation** (no bids): Item returned to seller.
6. **Expiration** (no bids): Item returned to seller.

### Bidding Rules

```python
# src/modules/economy/services/auction_service.py (inside place_bid())

if listing.current_bid == 0:
    if data.amount < listing.starting_price:
        raise AppValidationError(f"First bid must be at least {listing.starting_price}")
else:
    min_bid = listing.current_bid + listing.bid_increment
    if data.amount < min_bid:
        raise AppValidationError(f"Bid must be at least {min_bid}")
```

| Rule | Details |
|------|---------|
| First bid | Must be >= `starting_price` |
| Subsequent bids | Must be >= `current_bid + bid_increment` |
| Self-bidding | Cannot bid on own listing |
| Ended auctions | Cannot bid after `end_time` |

### Buyout

When `buyout_price` is set, a buyer can pay that price to settle immediately. All existing bidders are refunded.

```python
# src/modules/economy/services/auction_service.py (inside buyout_listing())

# Refund all previous bidders
for bid in listing.bids:
    if bid.is_winning and not bid.is_refunded:
        await credit(session, CurrencyOperationDTO(
            character_id=bid.bidder_character_id,
            currency_code="GOLD",
            amount=bid.amount,
            reason="AUCTION_OUTBID_REFUND",
        ))

# Settle immediately
await _settle_listing(session, listing, character_id, listing.buyout_price)
listing.status = AuctionListingStatus.COMPLETED
```

### Settlement

Settlement transfers the item to the winner and credits the seller after deducting the marketplace fee.

```python
# src/modules/economy/services/auction_service.py

async def _settle_listing(session, listing, winner_character_id, winning_bid):
    await add_to_inventory(session, winner_character_id, listing.item_template_id, listing.quantity)

    fee = max(1, winning_bid * settings.economy.cost.marketplace_fee_percent // 100)
    seller_amount = winning_bid - fee

    if seller_amount > 0:
        await credit(session, CurrencyOperationDTO(
            character_id=listing.seller_character_id,
            currency_code="GOLD",
            amount=seller_amount,
            reason="AUCTION_SALE",
        ))
```

The marketplace fee defaults to 5% (`settings.economy.cost.marketplace_fee_percent`). Minimum fee is 1 GOLD.

### Batch Settlement

Expired auctions are settled via an admin endpoint that processes up to 100 listings per invocation.

```python
# src/modules/economy/services/auction_service.py

async def settle_expired(session) -> AuctionSettlementResultDTO:
    expired = await repo.get_expired_active(batch_size)
    for listing in expired:
        winning_bid = _find_winning_bid(listing.bids)
        if winning_bid is not None:
            await _settle_listing(session, listing, ...)
            listing.status = AuctionListingStatus.SETTLED
        else:
            await add_to_inventory(session, listing.seller_character_id, ...)
            listing.status = AuctionListingStatus.EXPIRED
```

### Auction API

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/v1/economy/auction/listings` | Optional | Browse active listings (paginated) |
| `GET` | `/v1/economy/auction/listings/{id}` | Optional | Listing detail with bid history |
| `POST` | `/v1/economy/auction/listings` | Required | Create auction listing (201) |
| `DELETE` | `/v1/economy/auction/listings/{id}` | Required | Cancel listing (no bids only, 204) |
| `POST` | `/v1/economy/auction/listings/{id}/bid` | Required | Place a bid |
| `POST` | `/v1/economy/auction/listings/{id}/buyout` | Required | Buy at buyout price |
| `GET` | `/v1/economy/auction/my/listings` | Required | My listings (paginated) |
| `GET` | `/v1/economy/auction/my/bids` | Required | My bid history (paginated) |
| `POST` | `/v1/economy/auction/admin/settle` | Admin | Trigger batch settlement |

## Economy Configuration

All costs and rewards are centralized in `src/config.py` and overridable via environment variables.

### Costs

```python
# src/config.py

class EconomyCostSettings(BaseModel):
    breeding_base: int = 100
    evolution_base: int = 50
    tournament_entry: int = 100
    craft_common: int = 10
    craft_uncommon: int = 25
    craft_rare: int = 50
    craft_epic: int = 100
    craft_legendary: int = 250
    marketplace_fee_percent: int = 5
    move_relearn: int = 20
    name_change: int = 50
```

### Rewards

```python
# src/config.py

class EconomyRewardSettings(BaseModel):
    pvp_victory: int = 10
    pve_completion: int = 5
    quest_reward: int = 20
    daily_challenge: int = 15
    weekly_challenge: int = 100
    first_catch_daily: int = 5
    tournament_1st: int = 500
    tournament_2nd: int = 250
    tournament_3rd: int = 125
    tournament_top_8: int = 50
    achievement_bronze: int = 10
    achievement_silver: int = 25
    achievement_gold: int = 50
    achievement_platinum: int = 100
    gym_badge: int = 50
    elite_four_victory: int = 200
```

Override any value with the `ECONOMY__COST__BREEDING_BASE=200` or `ECONOMY__REWARD__PVP_VICTORY=15` environment variable pattern (double-underscore delimiter).

### Game Settings (Auction Limits)

| Setting | Default | Env var |
|---------|---------|---------|
| Auction min duration | 12 hours | `GAME__AUCTION_MIN_DURATION_HOURS` |
| Auction max duration | 48 hours | `GAME__AUCTION_MAX_DURATION_HOURS` |
| Settlement batch size | 100 | `GAME__AUCTION_SETTLEMENT_BATCH_SIZE` |

## See Also

- [Evolution and Breeding](./evolution-and-breeding.md) -- breeding costs and on-chain TON fees
- [Configuration](./configuration.md) -- full environment variable reference
- [Database](./database.md) -- `CheckConstraint` on `balance >= 0`, transaction boundaries
- [Spec: Shops, Trading & Auctions](../../../specs/workflow-07-shops-trading-auctions.md)
