# Shops, Trading & Auctions

## Overview

Three interconnected economic systems: NPC shops (buy/sell items for GOLD currency), player-to-player trading (WebSocket-based real-time item and currency swaps with mutual confirmation), and auction house (time-limited bidding with currency escrow and batch settlement). All systems validate item tradeability and currency balances before transactions.

## Domain Entities

### Shop

**Table**: `shops`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| slug | String(50) | UNIQUE, indexed |
| name | String(100) | NOT NULL |
| map_id | UUID | FK(maps.id) ON DELETE SET NULL, nullable |
| x | Integer | nullable |
| y | Integer | nullable |
| created_at | DateTime | default=now |
| updated_at | DateTime | default=now, onupdate=now |

### ShopItem

**Table**: `shop_items`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| shop_id | UUID | FK(shops.id) ON DELETE CASCADE, indexed |
| item_template_id | UUID | FK(item_templates.id) ON DELETE CASCADE, indexed |
| price_override | Integer | nullable (null = use template base_buy_price) |
| stock_limit | Integer | nullable (null = infinite stock) |
| current_stock | Integer | nullable (null = infinite) |
| created_at | DateTime | default=now |
| updated_at | DateTime | default=now, onupdate=now |

**Constraints**:
- UNIQUE(shop_id, item_template_id) named `shop_items_shop_item_key`

### Trade

**Table**: `trades`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| status | TradeStatus | default=PENDING (enum with create_constraint) |
| initiator_character_id | UUID | FK(player_characters.id) ON DELETE CASCADE, indexed |
| partner_character_id | UUID | FK(player_characters.id) ON DELETE CASCADE, indexed |
| initiator_currency_offer | Integer | default=0 |
| partner_currency_offer | Integer | default=0 |
| initiator_confirmed | Boolean | default=False |
| partner_confirmed | Boolean | default=False |
| created_at | DateTime | default=now |
| updated_at | DateTime | default=now, onupdate=now |

### TradeItem

**Table**: `trade_items`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| trade_id | UUID | FK(trades.id) ON DELETE CASCADE, indexed |
| from_character_id | UUID | FK(player_characters.id) ON DELETE CASCADE |
| item_template_id | UUID | FK(item_templates.id) ON DELETE CASCADE |
| quantity | Integer | default=1 |
| item_name | String(100) | NOT NULL (snapshot at trade time) |
| created_at | DateTime | default=now |

### TradeStatus enum

`pending`, `active`, `cancelled`, `completed`, `expired`

### AuctionListing

**Table**: `auction_listings`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| seller_character_id | UUID | FK(player_characters.id) ON DELETE CASCADE, indexed |
| item_template_id | UUID | FK(item_templates.id) ON DELETE CASCADE, indexed |
| quantity | Integer | default=1, CHECK > 0 |
| item_name | String(100) | NOT NULL (snapshot at listing time) |
| starting_price | Integer | NOT NULL, CHECK > 0 |
| buyout_price | Integer | nullable |
| current_bid | Integer | default=0, CHECK >= 0 |
| bid_increment | Integer | default=1, CHECK > 0 |
| duration_hours | Integer | NOT NULL |
| end_time | DateTime | NOT NULL |
| status | AuctionStatus | default=ACTIVE |
| winner_character_id | UUID | FK(player_characters.id) ON DELETE SET NULL, nullable |
| winning_bid | Integer | nullable |
| created_at | DateTime | default=now |
| updated_at | DateTime | default=now, onupdate=now |
| settled_at | DateTime | nullable |

**Indexes**:
- `ix_auction_listings_status_end_time` on (status, end_time) -- for settlement queries

### AuctionBid

**Table**: `auction_bids`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| listing_id | UUID | FK(auction_listings.id) ON DELETE CASCADE, indexed |
| bidder_character_id | UUID | FK(player_characters.id) ON DELETE CASCADE, indexed |
| amount | Integer | NOT NULL, CHECK > 0 |
| is_buyout | Boolean | default=False |
| is_winning | Boolean | default=False |
| is_refunded | Boolean | default=False |
| created_at | DateTime | default=now |
| refunded_at | DateTime | nullable |

### AuctionStatus enum

`active`, `completed`, `cancelled`, `expired`, `settled`

## Business Rules

### Shops

| ID | Rule |
|----|------|
| BR-SHOP-001 | Buy: check stock availability, calculate price (price_override or template base_buy_price), deduct GOLD from buyer, add item to inventory |
| BR-SHOP-002 | Sell: item must be tradeable (template.is_tradeable), calculate sell price (template.base_sell_price * quantity), remove from inventory, add GOLD |
| BR-SHOP-003 | Stock decremented on buy if stock_limit is set; current_stock tracked separately from stock_limit |
| BR-SHOP-004 | No duplicate items in same shop (UNIQUE constraint on shop_id + item_template_id) |
| BR-SHOP-005 | Quantity must be positive (> 0) for buy and sell operations |

### Trading

| ID | Rule |
|----|------|
| BR-TRADE-001 | Validate currency balance >= offer amount before settlement |
| BR-TRADE-002 | All offered items must be tradeable (template.is_tradeable) and player must have sufficient quantity |
| BR-TRADE-003 | Settlement is atomic: currency transfers and item transfers for both sides in single transaction |
| BR-TRADE-004 | Both players must confirm (initiator_confirmed + partner_confirmed) before settlement proceeds |
| BR-TRADE-005 | Final validation re-runs before settlement to prevent race conditions |
| BR-TRADE-006 | Cancelled and expired trades recorded in database with appropriate status |

### Auctions

| ID | Rule |
|----|------|
| BR-AUC-001 | Duration must be between 12 and 48 hours (AUCTION_MIN_DURATION_HOURS, AUCTION_MAX_DURATION_HOURS) |
| BR-AUC-002 | Item escrowed from seller on listing creation (removed from inventory) |
| BR-AUC-003 | Cancel only if no bids placed (current_bid == 0); item returned to seller |
| BR-AUC-004 | First bid must be >= starting_price; subsequent bids must be >= current_bid + bid_increment |
| BR-AUC-005 | Bidder currency escrowed on bid (subtracted from balance via AUCTION_BID reason) |
| BR-AUC-006 | Previous highest bidder refunded on outbid (AUCTION_OUTBID_REFUND reason); bid marked is_refunded=True, is_winning=False |
| BR-AUC-007 | Buyout: if buyout_price set, buyer pays buyout_price; listing immediately set to COMPLETED and settled |
| BR-AUC-008 | Settlement: item transferred to winner + currency to seller; no bids (expired): item returned to seller; status set to SETTLED |
| BR-AUC-009 | Cannot bid on own listing (seller_character_id == bidder_id check) |
| BR-AUC-010 | Buyout price must be greater than starting price if set |
| BR-AUC-011 | Item must be tradeable (template.is_tradeable) to be listed |
| BR-AUC-012 | Cannot bid on ended auctions (end_time < now check) |
| BR-AUC-013 | Settlement batch processing: AUCTION_SETTLEMENT_BATCH_SIZE = 100 per admin trigger |

## User Stories

| ID | Story | Notes |
|----|-------|-------|
| US-SHOP-001 | As a player, I want to buy items from NPC shops | Stock and balance checked, price from override or template |
| US-SHOP-002 | As a player, I want to sell items to NPC shops | Item must be tradeable, sell price from template |
| US-SHOP-003 | As a player, I want to browse shop inventories | Public endpoint, no auth required |
| US-TRADE-001 | As a player, I want to trade items and currency with another player in real-time | WebSocket-based with offer updates |
| US-TRADE-002 | As a player, I want both parties to confirm before trade executes | Mutual confirmation required |
| US-TRADE-003 | As a player, I want to view my trade history | Completed and cancelled trades |
| US-AUC-001 | As a player, I want to list items for auction with starting price and optional buyout | Item escrowed from inventory |
| US-AUC-002 | As a player, I want to bid on auctions with automatic outbid refunds | Currency escrowed, previous bidder refunded |
| US-AUC-003 | As a player, I want to buy out an auction immediately at the buyout price | Instant settlement |
| US-AUC-004 | As a player, I want to cancel my listing before any bids are placed | Item returned to inventory |
| US-AUC-005 | As a player, I want to view my active listings and bid history | Filtered and paginated |
| US-AUC-006 | As an admin, I want to trigger batch settlement of expired auctions | Processes up to 100 per batch |

## API Endpoints

### Shops

| Method | Path | Auth | Description | Response |
|--------|------|------|-------------|----------|
| GET | `/v1/economy/shops` | Optional | List all shops | list[ShopReadDTO] |
| GET | `/v1/economy/shops/{slug}` | Optional | Get shop by slug with item details | ShopDetailDTO |
| POST | `/v1/economy/shops/{slug}/buy` | Required | Buy item from shop | ShopTransactionResponseDTO |
| POST | `/v1/economy/shops/{slug}/sell` | Required | Sell item to shop | ShopTransactionResponseDTO |
| POST | `/v1/economy/shops` | Admin | Create a new shop | ShopReadDTO (201) |
| PATCH | `/v1/economy/shops/{shop_id}` | Admin | Update shop | ShopReadDTO |
| DELETE | `/v1/economy/shops/{shop_id}` | Admin | Delete shop | 204 No Content |
| POST | `/v1/economy/shops/{shop_id}/items` | Admin | Add item to shop inventory | ShopItemReadDTO (201) |
| DELETE | `/v1/economy/shops/{shop_id}/items/{item_template_id}` | Admin | Remove item from shop | 204 No Content |

### Trading

Trading operates via WebSocket messages through the game WebSocket connection. The `TradingService` handles settlement and `TradeHandler` manages real-time WebSocket messages.

**WebSocket message types**: TradeRequest, UpdateOffer, Confirm, Cancel

### Auctions

| Method | Path | Auth | Description | Response |
|--------|------|------|-------------|----------|
| GET | `/v1/economy/auction/listings` | Optional | Search active listings (filters: item_template_id, min_price, max_price, sort_by, sort_order) | PaginatedResponse[AuctionListingReadDTO] |
| GET | `/v1/economy/auction/listings/{listing_id}` | Optional | Get listing details with bid history | AuctionListingDetailDTO |
| POST | `/v1/economy/auction/listings` | Required | Create auction listing | AuctionListingReadDTO (201) |
| DELETE | `/v1/economy/auction/listings/{listing_id}` | Required | Cancel listing (no bids only) | 204 No Content |
| POST | `/v1/economy/auction/listings/{listing_id}/bid` | Required | Place a bid | PlaceBidResponseDTO |
| POST | `/v1/economy/auction/listings/{listing_id}/buyout` | Required | Buy at buyout price | PlaceBidResponseDTO |
| GET | `/v1/economy/auction/my/listings` | Required | Get player's listings (filter: status) | PaginatedResponse[AuctionListingReadDTO] |
| GET | `/v1/economy/auction/my/bids` | Required | Get player's bid history | PaginatedResponse[AuctionBidReadDTO] |
| POST | `/v1/economy/auction/admin/settle` | Admin | Trigger batch settlement of expired auctions | {settled_count: int} |

## Dependencies

- **Depends on**: `core-06-items-inventory`, `core-07-currency`, `core-02-characters`
- **Integration**: `InventoryService` for item add/remove/transfer, `CurrencyService` for GOLD add/subtract/transfer
- **Integration**: Item templates via `ItemTemplateRepository` for price lookups and tradeability checks

## Implementation Hints

- **Shop service**: `ShopService` handles all shop CRUD, buy, sell operations
- **Trading services**: `TradingService` (settlement + validation), `TradeHandler` (WebSocket message handling), `ActiveTrade` manager (in-memory trade session tracking)
- **Auction services**: `AuctionService` (listing/bidding/buyout/settlement), `AuctionSettlementService` (batch processing of expired auctions)
- **Escrow pattern**: Items removed from seller inventory on listing creation; currency removed from bidder on bid placement. On settlement or cancellation, assets are transferred to their final destination or returned.
- **Currency operations** use reason codes for audit trail: `SHOP_PURCHASE`, `SHOP_SALE`, `TRADE`, `AUCTION_BID`, `AUCTION_OUTBID_REFUND`, `AUCTION_SALE`
- **Auction settlement** can be triggered manually by admin or scheduled as background task; processes up to `AUCTION_SETTLEMENT_BATCH_SIZE` (100) expired listings per invocation
- **Default bid increment**: `AUCTION_DEFAULT_BID_INCREMENT` = 1 (from constants)
- **Trade settlement** re-validates both offers immediately before executing transfers to prevent race conditions where items/currency were spent after offer was set
