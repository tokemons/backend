import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import ValidationError as AppValidationError
from src.modules.economy.constants import AuctionListingStatus
from src.modules.economy.dto import AuctionListingCreateDTO, PlaceBidRequestDTO
from src.modules.economy.services.auction_service import (
    _settle_listing,
    buyout_listing,
    cancel_listing,
    create_listing,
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
