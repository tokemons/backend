# Game Economy

Игровая экономика управляет двумя валютами, NPC-магазинами, обменом между игроками и аукционом. Каждое движение валюты записывается в append-only audit trail. Все денежные потоки используют одни и те же примитивы `credit`/`debit` из модуля `currency`.

## Currency System

В игре действуют две валюты:

| Валюта | Код | Назначение |
|--------|-----|------------|
| Gold | `GOLD` | Основная soft-валюта. Зарабатывается в gameplay, тратится в магазинах и на аукционе. |
| TokeCoin | `TOKECOIN` | Premium-валюта. Используется для breeding, crafting и специальных транзакций. |

Новые персонажи начинают с 500 GOLD и 500 TOKECOIN (`settings.economy.starting_gold`, `settings.economy.starting_tokecoin`).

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

У каждого персонажа по одному `CurrencyAccount` на каждый currency code. Ограничение `UNIQUE(owner_character_id, currency_code)` предотвращает дубли. `CHECK(balance >= 0)` гарантирует неотрицательный баланс на уровне базы данных.

### Audit Log

Каждое изменение баланса создает запись `CurrencyTransaction`. Поле `amount` положительное для credits и отрицательное для debits.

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

Поле `reason` использует стандартизированные коды. Поля `reference_type` и `reference_id` связывают запись с исходной сущностью (например, trade или auction).

### Credit и Debit

```python
# src/modules/currency/services.py

async def credit(session: AsyncSession, op: CurrencyOperationDTO) -> None:
    account = await account_repo.get_or_create(op.character_id, op.currency_code)
    account.balance += op.amount
    # ... создает CurrencyTransaction с положительным amount

async def debit(session: AsyncSession, op: CurrencyOperationDTO) -> None:
    account = await account_repo.get_account(op.character_id, op.currency_code)
    if account.balance < op.amount:
        raise ValidationError("Insufficient funds")
    account.balance -= op.amount
    # ... создает CurrencyTransaction с отрицательным amount
```

Обе функции проверяют, что amount положительный. `debit` выбрасывает `ValidationError` при недостаточном балансе. `credit` автоматически создает account, если его нет.

### Reason Codes

| Код | Контекст |
|-----|----------|
| `CHARACTER_CREATION` | Начальный баланс |
| `SHOP_BUY` | Покупка в NPC-магазине |
| `SHOP_SELL` | Продажа в NPC-магазин |
| `AUCTION_BID` | Escrow валюты для auction bid |
| `AUCTION_OUTBID_REFUND` | Возврат перебитому bidder |
| `AUCTION_SALE` | Оплата auction seller |
| `BREEDING_OFF_CHAIN` | Off-chain breeding fee |
| `TRANSFER_OUT:<reason>` | Исходящий перевод между игроками |
| `TRANSFER_IN:<reason>` | Входящий перевод между игроками |

### Currency API

| Method | Path | Описание |
|--------|------|----------|
| `GET` | `/v1/currency/balance` | Все балансы текущего персонажа |
| `GET` | `/v1/currency/balance/{currency_code}` | Баланс конкретной валюты |
| `GET` | `/v1/currency/history` | История транзакций (query: `currency_code`, `limit`, `offset`) |

## Shops

NPC-магазины продают и покупают предметы за GOLD. Каждый магазин идентифицируется уникальным `slug` и опционально привязан к карте.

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

`price_override` заменяет `base_buy_price` из item template. `stock_limit = None` означает бесконечный stock.

### Buy Flow

```python
# src/modules/economy/services/shop_service.py (внутри buy_item())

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

Сервис проверяет наличие stock, рассчитывает цену, списывает GOLD и добавляет предмет в inventory. Stock уменьшается, если `stock_limit` задан.

### Sell Flow

```python
# src/modules/economy/services/shop_service.py (внутри sell_item())

sell_price = item_template.base_sell_price * data.quantity
await remove_from_inventory(session, character_id, data.item_template_id, data.quantity)
await credit(session, CurrencyOperationDTO(
    character_id=character_id,
    currency_code="GOLD",
    amount=sell_price,
    reason="SHOP_SELL",
))
```

Продать можно только tradeable предметы (`item_template.is_tradeable`). Цена продажи всегда использует `base_sell_price` из item template.

### Shop API

| Method | Path | Auth | Описание |
|--------|------|------|----------|
| `GET` | `/v1/economy/shops` | Optional | Список всех магазинов |
| `GET` | `/v1/economy/shops/{slug}` | Optional | Магазин с деталями товаров |
| `POST` | `/v1/economy/shops/{slug}/buy` | Required | Покупка в магазине |
| `POST` | `/v1/economy/shops/{slug}/sell` | Required | Продажа в магазин |

## Trading

Обмен между игроками работает через WebSocket. Обе стороны устанавливают свои offers (предметы + валюта), подтверждают, и trade выполняется атомарно.

### Правила Settlement

- Оба игрока должны подтвердить (`initiator_confirmed` и `partner_confirmed`).
- Все предложенные предметы должны быть tradeable, и у игрока должно быть достаточное количество.
- Баланс валюты проверяется перед settlement.
- Финальная валидация повторяется непосредственно перед исполнением transfers для предотвращения race conditions.
- Settlement атомарен: currency transfers и item transfers для обеих сторон происходят в одной database transaction.

### Trade Statuses

| Status | Значение |
|--------|----------|
| `pending` | Trade request отправлен, ожидание ответа partner |
| `active` | Обе стороны подключены, обсуждение offers |
| `completed` | Settlement успешен |
| `cancelled` | Одна сторона отменила |
| `expired` | Trade истек по таймауту |

### WebSocket Message Types

Trading использует четыре типа сообщений через игровое WebSocket-соединение: `TradeRequest`, `UpdateOffer`, `Confirm` и `Cancel`.

## Auctions

Auction house позволяет игрокам выставлять предметы на торги с ограничением по времени. Валюта и предметы находятся в escrow на протяжении всего lifecycle.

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

Составной индекс `(status, end_time)` оптимизирует settlement query, который находит expired active listings.

### Listing Lifecycle

```
CREATE listing  -->  ACTIVE  -->  bids placed  -->  end_time reached  -->  SETTLED (winner exists)
                                                                      -->  EXPIRED (no bids)
                            -->  buyout  -->  COMPLETED (instant settlement)
                            -->  cancel (no bids)  -->  CANCELLED
```

### Escrow Pattern

Предметы и валюта помещаются в escrow для предотвращения double-spending:

1. **Создание listing**: предмет убирается из inventory продавца.
2. **Размещение bid**: GOLD списывается со счета bidder.
3. **Outbid**: GOLD предыдущего highest bidder возвращается.
4. **Settlement**: предмет передается winner. Seller получает GOLD за вычетом marketplace fee.
5. **Отмена** (нет bids): предмет возвращается seller.
6. **Истечение срока** (нет bids): предмет возвращается seller.

### Правила Bidding

```python
# src/modules/economy/services/auction_service.py (внутри place_bid())

if listing.current_bid == 0:
    if data.amount < listing.starting_price:
        raise AppValidationError(f"First bid must be at least {listing.starting_price}")
else:
    min_bid = listing.current_bid + listing.bid_increment
    if data.amount < min_bid:
        raise AppValidationError(f"Bid must be at least {min_bid}")
```

| Правило | Детали |
|---------|--------|
| Первая bid | Должна быть >= `starting_price` |
| Последующие bids | Должны быть >= `current_bid + bid_increment` |
| Self-bidding | Нельзя bid на свой listing |
| Ended auctions | Нельзя bid после `end_time` |

### Buyout

Если `buyout_price` задан, покупатель может заплатить эту цену для немедленного settlement. Все существующие bidders получают refund.

```python
# src/modules/economy/services/auction_service.py (внутри buyout_listing())

# Возврат всем предыдущим bidders
for bid in listing.bids:
    if bid.is_winning and not bid.is_refunded:
        await credit(session, CurrencyOperationDTO(
            character_id=bid.bidder_character_id,
            currency_code="GOLD",
            amount=bid.amount,
            reason="AUCTION_OUTBID_REFUND",
        ))

# Немедленный settlement
await _settle_listing(session, listing, character_id, listing.buyout_price)
listing.status = AuctionListingStatus.COMPLETED
```

### Settlement

Settlement передает предмет winner и начисляет seller оплату за вычетом marketplace fee.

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

Marketplace fee по умолчанию 5% (`settings.economy.cost.marketplace_fee_percent`). Минимальная комиссия -- 1 GOLD.

### Batch Settlement

Expired auctions обрабатываются через admin endpoint, который обрабатывает до 100 listings за вызов.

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

| Method | Path | Auth | Описание |
|--------|------|------|----------|
| `GET` | `/v1/economy/auction/listings` | Optional | Обзор active listings (paginated) |
| `GET` | `/v1/economy/auction/listings/{id}` | Optional | Детали listing с историей bids |
| `POST` | `/v1/economy/auction/listings` | Required | Создать auction listing (201) |
| `DELETE` | `/v1/economy/auction/listings/{id}` | Required | Отменить listing (только без bids, 204) |
| `POST` | `/v1/economy/auction/listings/{id}/bid` | Required | Сделать bid |
| `POST` | `/v1/economy/auction/listings/{id}/buyout` | Required | Купить по buyout price |
| `GET` | `/v1/economy/auction/my/listings` | Required | Мои listings (paginated) |
| `GET` | `/v1/economy/auction/my/bids` | Required | Моя история bids (paginated) |
| `POST` | `/v1/economy/auction/admin/settle` | Admin | Запуск batch settlement |

## Economy Configuration

Все costs и rewards централизованы в `src/config.py` и переопределяемы через environment variables.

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

Любое значение переопределяется через environment variable по шаблону `ECONOMY__COST__BREEDING_BASE=200` или `ECONOMY__REWARD__PVP_VICTORY=15` (разделитель -- двойное подчеркивание).

### Game Settings (Auction Limits)

| Настройка | По умолчанию | Env var |
|-----------|--------------|---------|
| Мин. длительность auction | 12 часов | `GAME__AUCTION_MIN_DURATION_HOURS` |
| Макс. длительность auction | 48 часов | `GAME__AUCTION_MAX_DURATION_HOURS` |
| Размер batch для settlement | 100 | `GAME__AUCTION_SETTLEMENT_BATCH_SIZE` |

## See Also

- [Evolution and Breeding](./evolution-and-breeding.md) -- стоимость breeding и on-chain TON fees
- [Configuration](./configuration.md) -- полный справочник environment variables
- [Database](./database.md) -- `CheckConstraint` на `balance >= 0`, transaction boundaries
- [Spec: Shops, Trading & Auctions](../../../specs/workflow-07-shops-trading-auctions.md)
