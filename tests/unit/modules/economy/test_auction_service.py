import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.economy.constants import AuctionListingStatus
from src.modules.economy.dto import AuctionListingCreateDTO, PlaceBidRequestDTO
from src.modules.economy.services.auction_service import (
    _settle_listing,
    buyout_listing,
    cancel_listing,
    create_listing,
    get_listing_detail,
    get_my_bids,
    get_my_listings,
    list_active_listings,
    place_bid,
    settle_expired,
)

_PATCH_LISTING_REPO = "src.modules.economy.services.auction_service.AuctionListingRepository"
_PATCH_BID_REPO = "src.modules.economy.services.auction_service.AuctionBidRepository"
_PATCH_ITEM_REPO = "src.modules.economy.services.auction_service.ItemTemplateRepository"


def _make_listing(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "seller_character_id": uuid.uuid4(),
        "item_template_id": uuid.uuid4(),
        "quantity": 1,
        "item_name": "Potion",
        "starting_price": 100,
        "buyout_price": 500,
        "current_bid": 0,
        "bid_increment": 10,
        "duration_hours": 24,
        "end_time": datetime.now(UTC) + timedelta(hours=24),
        "status": AuctionListingStatus.ACTIVE,
        "winner_character_id": None,
        "winning_bid": None,
        "settled_at": None,
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
        "bids": [],
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_bid(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "listing_id": uuid.uuid4(),
        "bidder_character_id": uuid.uuid4(),
        "amount": 100,
        "is_buyout": False,
        "is_winning": True,
        "is_refunded": False,
        "refunded_at": None,
        "created_at": datetime.now(UTC),
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_mock_session() -> AsyncMock:
    """Create a mock session with a refresh that fills in DB-generated defaults."""
    now = datetime.now(UTC)
    _defaults: dict[str, object] = {
        "id": uuid.uuid4,
        "created_at": lambda: now,
        "updated_at": lambda: now,
        "is_buyout": lambda: False,
        "is_winning": lambda: False,
        "is_refunded": lambda: False,
        "current_bid": lambda: 0,
        "bid_increment": lambda: 1,
        "status": lambda: "active",
    }

    async def _refresh(obj: object) -> None:
        for attr, factory in _defaults.items():
            if hasattr(obj, attr) and getattr(obj, attr) is None and callable(factory):
                setattr(obj, attr, factory())

    session = AsyncMock()
    session.refresh = AsyncMock(side_effect=_refresh)
    return session


def _make_item_template(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "name": "Potion",
        "is_tradeable": True,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# ── create_listing tests ─────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.remove_from_inventory", new_callable=AsyncMock)
@patch(_PATCH_ITEM_REPO)
async def test_create_listing_escrows_item(
    mock_item_repo_cls: MagicMock,
    mock_remove_inv: AsyncMock,
) -> None:
    session = _make_mock_session()
    character_id = uuid.uuid4()
    item_template_id = uuid.uuid4()
    item_template = _make_item_template(id=item_template_id)

    mock_item_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=item_template)

    data = AuctionListingCreateDTO(
        item_template_id=item_template_id,
        quantity=1,
        starting_price=100,
        duration_hours=24,
    )
    await create_listing(session, character_id, data)

    mock_remove_inv.assert_awaited_once_with(session, character_id, item_template_id, 1)
    session.add.assert_called_once()


@pytest.mark.asyncio
@patch(_PATCH_ITEM_REPO)
async def test_create_listing_validates_duration(mock_item_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    item_template = _make_item_template()
    mock_item_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=item_template)

    data = AuctionListingCreateDTO.model_construct(
        item_template_id=uuid.uuid4(),
        quantity=1,
        starting_price=100,
        buyout_price=None,
        bid_increment=1,
        duration_hours=6,  # Below minimum
    )
    with pytest.raises(AppValidationError, match="at least"):
        await create_listing(session, uuid.uuid4(), data)


@pytest.mark.asyncio
@patch(_PATCH_ITEM_REPO)
async def test_create_listing_validates_max_duration(mock_item_repo_cls: MagicMock) -> None:
    """Lines 86-87: duration exceeds max raises ValidationError."""
    session = AsyncMock()

    data = AuctionListingCreateDTO.model_construct(
        item_template_id=uuid.uuid4(),
        quantity=1,
        starting_price=100,
        buyout_price=None,
        bid_increment=1,
        duration_hours=9999,  # Above maximum
    )
    with pytest.raises(AppValidationError, match="at most"):
        await create_listing(session, uuid.uuid4(), data)


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.remove_from_inventory", new_callable=AsyncMock)
@patch(_PATCH_ITEM_REPO)
async def test_create_listing_validates_tradeable(
    mock_item_repo_cls: MagicMock,
    mock_remove_inv: AsyncMock,
) -> None:
    session = AsyncMock()
    item_template = _make_item_template(is_tradeable=False)
    mock_item_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=item_template)

    data = AuctionListingCreateDTO(
        item_template_id=uuid.uuid4(),
        quantity=1,
        starting_price=100,
        duration_hours=24,
    )
    with pytest.raises(AppValidationError, match="not tradeable"):
        await create_listing(session, uuid.uuid4(), data)


# ── cancel_listing tests ─────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.add_to_inventory", new_callable=AsyncMock)
@patch(_PATCH_LISTING_REPO)
async def test_cancel_no_bids(
    mock_repo_cls: MagicMock,
    mock_add_inv: AsyncMock,
) -> None:
    session = AsyncMock()
    character_id = uuid.uuid4()
    listing = _make_listing(seller_character_id=character_id, current_bid=0)

    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)

    await cancel_listing(session, character_id, listing.id)

    assert listing.status == AuctionListingStatus.CANCELLED
    mock_add_inv.assert_awaited_once()


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_cancel_with_bids_raises(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    character_id = uuid.uuid4()
    listing = _make_listing(seller_character_id=character_id, current_bid=150)

    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)

    with pytest.raises(AppValidationError, match="existing bids"):
        await cancel_listing(session, character_id, listing.id)


# ── place_bid tests ──────────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.debit", new_callable=AsyncMock)
@patch(_PATCH_BID_REPO)
@patch(_PATCH_LISTING_REPO)
async def test_place_first_bid(
    mock_repo_cls: MagicMock,
    mock_bid_repo_cls: MagicMock,
    mock_debit: AsyncMock,
) -> None:
    session = _make_mock_session()
    character_id = uuid.uuid4()
    listing = _make_listing(current_bid=0, starting_price=100)

    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)
    mock_bid_repo_cls.return_value.get_winning_bid = AsyncMock(return_value=None)

    data = PlaceBidRequestDTO(amount=100)
    await place_bid(session, character_id, listing.id, data)

    mock_debit.assert_awaited_once()
    assert listing.current_bid == 100


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_place_bid_below_starting_price(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    listing = _make_listing(current_bid=0, starting_price=100)

    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)

    data = PlaceBidRequestDTO(amount=50)
    with pytest.raises(AppValidationError, match="at least"):
        await place_bid(session, uuid.uuid4(), listing.id, data)


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_place_bid_below_increment(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    listing = _make_listing(current_bid=100, bid_increment=10)

    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)

    data = PlaceBidRequestDTO(amount=105)
    with pytest.raises(AppValidationError, match="at least"):
        await place_bid(session, uuid.uuid4(), listing.id, data)


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.credit", new_callable=AsyncMock)
@patch("src.modules.economy.services.auction_service.debit", new_callable=AsyncMock)
@patch(_PATCH_BID_REPO)
@patch(_PATCH_LISTING_REPO)
async def test_place_bid_outbid_refund(
    mock_repo_cls: MagicMock,
    mock_bid_repo_cls: MagicMock,
    mock_debit: AsyncMock,
    mock_credit: AsyncMock,
) -> None:
    session = _make_mock_session()
    character_id = uuid.uuid4()
    prev_bidder = uuid.uuid4()
    prev_bid = _make_bid(bidder_character_id=prev_bidder, amount=100, is_winning=True)
    listing = _make_listing(current_bid=100, bid_increment=10)

    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)
    mock_bid_repo_cls.return_value.get_winning_bid = AsyncMock(return_value=prev_bid)

    data = PlaceBidRequestDTO(amount=120)
    await place_bid(session, character_id, listing.id, data)

    mock_credit.assert_awaited_once()  # refund
    assert prev_bid.is_winning is False
    assert prev_bid.is_refunded is True


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_place_bid_own_listing(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    seller_id = uuid.uuid4()
    listing = _make_listing(seller_character_id=seller_id)

    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)

    data = PlaceBidRequestDTO(amount=200)
    with pytest.raises(AppValidationError, match="own listing"):
        await place_bid(session, seller_id, listing.id, data)


# ── buyout_listing tests ─────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.add_to_inventory", new_callable=AsyncMock)
@patch("src.modules.economy.services.auction_service.credit", new_callable=AsyncMock)
@patch("src.modules.economy.services.auction_service.debit", new_callable=AsyncMock)
@patch(_PATCH_LISTING_REPO)
async def test_buyout_instant_settlement(
    mock_repo_cls: MagicMock,
    mock_debit: AsyncMock,
    mock_credit: AsyncMock,
    mock_add_inv: AsyncMock,
) -> None:
    session = AsyncMock()
    session.refresh = AsyncMock()
    buyer_id = uuid.uuid4()
    listing = _make_listing(buyout_price=500, bids=[])

    mock_repo_cls.return_value.get_with_bids = AsyncMock(return_value=listing)

    await buyout_listing(session, buyer_id, listing.id)

    mock_debit.assert_awaited_once()
    assert listing.status == AuctionListingStatus.COMPLETED
    assert listing.winner_character_id == buyer_id


# ── settle_expired tests ─────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.add_to_inventory", new_callable=AsyncMock)
@patch("src.modules.economy.services.auction_service.credit", new_callable=AsyncMock)
@patch(_PATCH_LISTING_REPO)
async def test_settle_expired_with_winner(
    mock_repo_cls: MagicMock,
    mock_credit: AsyncMock,
    mock_add_inv: AsyncMock,
) -> None:
    session = AsyncMock()
    winner_id = uuid.uuid4()
    winning_bid = _make_bid(bidder_character_id=winner_id, amount=200, is_winning=True)
    listing = _make_listing(
        bids=[winning_bid],
        end_time=datetime.now(UTC) - timedelta(hours=1),
    )

    mock_repo_cls.return_value.get_expired_active = AsyncMock(return_value=[listing])

    result = await settle_expired(session)

    assert result.settled_count == 1
    assert listing.status == AuctionListingStatus.SETTLED
    mock_add_inv.assert_awaited_once()


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.add_to_inventory", new_callable=AsyncMock)
@patch("src.modules.economy.services.auction_service.credit", new_callable=AsyncMock)
@patch(_PATCH_LISTING_REPO)
async def test_settle_expired_refunds_losing_bids(
    mock_repo_cls: MagicMock,
    mock_credit: AsyncMock,
    mock_add_inv: AsyncMock,
) -> None:
    """Lines 342-352: settle_expired refunds unrefunded losing bids."""
    session = AsyncMock()
    winner_id = uuid.uuid4()
    loser_id = uuid.uuid4()

    winning_bid = _make_bid(bidder_character_id=winner_id, amount=200, is_winning=True, is_refunded=False)
    losing_bid = _make_bid(bidder_character_id=loser_id, amount=100, is_winning=False, is_refunded=False)
    listing = _make_listing(
        bids=[winning_bid, losing_bid],
        end_time=datetime.now(UTC) - timedelta(hours=1),
    )

    mock_repo_cls.return_value.get_expired_active = AsyncMock(return_value=[listing])

    result = await settle_expired(session)

    assert result.settled_count == 1
    assert listing.status == AuctionListingStatus.SETTLED
    # Losing bid should be refunded
    assert losing_bid.is_refunded is True
    assert losing_bid.refunded_at is not None
    # credit called for: seller payout + losing bid refund
    assert mock_credit.await_count >= 2


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.add_to_inventory", new_callable=AsyncMock)
@patch(_PATCH_LISTING_REPO)
async def test_settle_expired_no_bids(
    mock_repo_cls: MagicMock,
    mock_add_inv: AsyncMock,
) -> None:
    session = AsyncMock()
    listing = _make_listing(
        bids=[],
        end_time=datetime.now(UTC) - timedelta(hours=1),
    )

    mock_repo_cls.return_value.get_expired_active = AsyncMock(return_value=[listing])

    result = await settle_expired(session)

    assert result.settled_count == 1
    assert listing.status == AuctionListingStatus.EXPIRED
    mock_add_inv.assert_awaited_once()


# ── _settle_listing fee calc ─────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.add_to_inventory", new_callable=AsyncMock)
@patch("src.modules.economy.services.auction_service.credit", new_callable=AsyncMock)
async def test_marketplace_fee_calculation(
    mock_credit: AsyncMock,
    mock_add_inv: AsyncMock,
) -> None:
    session = AsyncMock()
    seller_id = uuid.uuid4()
    winner_id = uuid.uuid4()
    listing = _make_listing(seller_character_id=seller_id)

    await _settle_listing(session, listing, winner_id, 200)

    # Fee = max(1, 200 * 5 // 100) = 10, seller gets 190
    credit_call = mock_credit.call_args
    op = credit_call.args[1]
    assert op.amount == 190


# ── list_active_listings tests ───────────────────────


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_list_active_listings_delegates(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    expected = MagicMock()
    mock_repo_cls.return_value.get_active_paginated = AsyncMock(return_value=expected)

    result = await list_active_listings(session, limit=10, offset=5)

    mock_repo_cls.return_value.get_active_paginated.assert_awaited_once_with(limit=10, offset=5)
    assert result is expected


# ── get_listing_detail tests ─────────────────────────


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_get_listing_detail_success(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    bid = _make_bid()
    listing = _make_listing(bids=[bid])
    mock_repo_cls.return_value.get_with_bids = AsyncMock(return_value=listing)

    result = await get_listing_detail(session, listing.id)

    assert result.id == listing.id
    assert len(result.bids) == 1


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_get_listing_detail_not_found(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    mock_repo_cls.return_value.get_with_bids = AsyncMock(return_value=None)

    with pytest.raises(NotFoundError, match="Listing not found"):
        await get_listing_detail(session, uuid.uuid4())


# ── get_my_listings tests ────────────────────────────


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_get_my_listings_delegates(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    character_id = uuid.uuid4()
    expected = MagicMock()
    mock_repo_cls.return_value.get_by_seller_paginated = AsyncMock(return_value=expected)

    result = await get_my_listings(session, character_id, limit=15, offset=0)

    mock_repo_cls.return_value.get_by_seller_paginated.assert_awaited_once_with(character_id, limit=15, offset=0)
    assert result is expected


# ── get_my_bids tests ────────────────────────────────


@pytest.mark.asyncio
@patch(_PATCH_BID_REPO)
async def test_get_my_bids_delegates(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    character_id = uuid.uuid4()
    expected = MagicMock()
    mock_repo_cls.return_value.get_by_bidder_paginated = AsyncMock(return_value=expected)

    result = await get_my_bids(session, character_id, limit=25, offset=10)

    mock_repo_cls.return_value.get_by_bidder_paginated.assert_awaited_once_with(character_id, limit=25, offset=10)
    assert result is expected


# ── create_listing edge: buyout below starting ───────


@pytest.mark.asyncio
@patch(_PATCH_ITEM_REPO)
async def test_create_listing_buyout_below_starting_raises(mock_item_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    data = AuctionListingCreateDTO.model_construct(
        item_template_id=uuid.uuid4(),
        quantity=1,
        starting_price=100,
        buyout_price=50,
        bid_increment=1,
        duration_hours=24,
    )
    with pytest.raises(AppValidationError, match="Buyout price must be greater"):
        await create_listing(session, uuid.uuid4(), data)


# ── cancel_listing edges ─────────────────────────────


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_cancel_listing_not_owner_raises(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    seller_id = uuid.uuid4()
    other_id = uuid.uuid4()
    listing = _make_listing(seller_character_id=seller_id, current_bid=0)
    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)

    with pytest.raises(AppValidationError, match="Not your listing"):
        await cancel_listing(session, other_id, listing.id)


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_cancel_listing_not_active_raises(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    character_id = uuid.uuid4()
    listing = _make_listing(
        seller_character_id=character_id,
        current_bid=0,
        status=AuctionListingStatus.COMPLETED,
    )
    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)

    with pytest.raises(AppValidationError, match="not active"):
        await cancel_listing(session, character_id, listing.id)


# ── place_bid edges ──────────────────────────────────


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_place_bid_auction_ended_raises(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    listing = _make_listing(end_time=datetime.now(UTC) - timedelta(hours=1))
    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)

    data = PlaceBidRequestDTO(amount=200)
    with pytest.raises(AppValidationError, match="Auction has ended"):
        await place_bid(session, uuid.uuid4(), listing.id, data)


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_place_bid_not_active_raises(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    listing = _make_listing(status=AuctionListingStatus.COMPLETED)
    mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=listing)

    data = PlaceBidRequestDTO(amount=200)
    with pytest.raises(AppValidationError, match="not active"):
        await place_bid(session, uuid.uuid4(), listing.id, data)


# ── buyout_listing edges ─────────────────────────────


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_buyout_listing_not_found_raises(mock_repo_cls: MagicMock) -> None:
    """Lines 234-235: buyout_listing raises NotFoundError when listing is None."""
    session = AsyncMock()
    mock_repo_cls.return_value.get_with_bids = AsyncMock(return_value=None)

    with pytest.raises(NotFoundError, match="Listing not found"):
        await buyout_listing(session, uuid.uuid4(), uuid.uuid4())


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_buyout_no_buyout_price_raises(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    listing = _make_listing(buyout_price=None)
    mock_repo_cls.return_value.get_with_bids = AsyncMock(return_value=listing)

    with pytest.raises(AppValidationError, match="does not have a buyout price"):
        await buyout_listing(session, uuid.uuid4(), listing.id)


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_buyout_not_active_raises(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    listing = _make_listing(
        buyout_price=500,
        status=AuctionListingStatus.SETTLED,
    )
    mock_repo_cls.return_value.get_with_bids = AsyncMock(return_value=listing)

    with pytest.raises(AppValidationError, match="not active"):
        await buyout_listing(session, uuid.uuid4(), listing.id)


@pytest.mark.asyncio
@patch(_PATCH_LISTING_REPO)
async def test_buyout_own_listing_raises(mock_repo_cls: MagicMock) -> None:
    session = AsyncMock()
    seller_id = uuid.uuid4()
    listing = _make_listing(seller_character_id=seller_id, buyout_price=500)
    mock_repo_cls.return_value.get_with_bids = AsyncMock(return_value=listing)

    with pytest.raises(AppValidationError, match="Cannot buyout own listing"):
        await buyout_listing(session, seller_id, listing.id)


@pytest.mark.asyncio
@patch("src.modules.economy.services.auction_service.add_to_inventory", new_callable=AsyncMock)
@patch("src.modules.economy.services.auction_service.credit", new_callable=AsyncMock)
@patch("src.modules.economy.services.auction_service.debit", new_callable=AsyncMock)
@patch(_PATCH_LISTING_REPO)
async def test_buyout_refunds_multiple_bids(
    mock_repo_cls: MagicMock,
    mock_debit: AsyncMock,
    mock_credit: AsyncMock,
    mock_add_inv: AsyncMock,
) -> None:
    session = AsyncMock()
    session.refresh = AsyncMock()
    buyer_id = uuid.uuid4()

    bid1 = _make_bid(
        bidder_character_id=uuid.uuid4(),
        amount=100,
        is_winning=True,
        is_refunded=False,
    )
    bid2 = _make_bid(
        bidder_character_id=uuid.uuid4(),
        amount=150,
        is_winning=True,
        is_refunded=False,
    )
    listing = _make_listing(buyout_price=500, bids=[bid1, bid2])
    mock_repo_cls.return_value.get_with_bids = AsyncMock(return_value=listing)

    await buyout_listing(session, buyer_id, listing.id)

    # Both winning bids should be refunded
    assert bid1.is_refunded is True
    assert bid1.is_winning is False
    assert bid2.is_refunded is True
    assert bid2.is_winning is False
    # credit called for each refund + seller payout
    assert mock_credit.await_count == 3
