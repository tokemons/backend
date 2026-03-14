import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.exceptions import NotFoundError
from src.modules.economy.repositories import (
    AuctionBidRepository,
    AuctionListingRepository,
    ShopItemRepository,
    ShopRepository,
)
from tests.mimic.repo_helpers import make_count_result, make_scalar_result, make_scalars_result


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


def _make_shop_simple_mock() -> MagicMock:
    mock = MagicMock(
        id=uuid.uuid4(),
        slug="potions",
    )
    mock.name = "Potions Shop"
    return mock


def _make_auction_listing_mock() -> MagicMock:
    now = datetime.now(UTC)
    return MagicMock(
        id=uuid.uuid4(),
        seller_character_id=uuid.uuid4(),
        item_template_id=uuid.uuid4(),
        quantity=1,
        item_name="Potion",
        starting_price=100,
        buyout_price=None,
        current_bid=100,
        bid_increment=10,
        duration_hours=24,
        end_time=now,
        status="active",
        winner_character_id=None,
        winning_bid=None,
        settled_at=None,
        created_at=now,
        updated_at=now,
    )


def _make_auction_bid_mock() -> MagicMock:
    now = datetime.now(UTC)
    return MagicMock(
        id=uuid.uuid4(),
        listing_id=uuid.uuid4(),
        bidder_character_id=uuid.uuid4(),
        amount=150,
        is_buyout=False,
        is_winning=True,
        is_refunded=False,
        refunded_at=None,
        created_at=now,
    )


# ---------------------------------------------------------------------------
# ShopRepository
# ---------------------------------------------------------------------------


class TestShopRepository:
    async def test_get_by_slug(self, mock_session: AsyncMock) -> None:
        shop = MagicMock(slug="potions")
        mock_session.execute.return_value = make_scalar_result(shop)

        repo = ShopRepository(mock_session)
        result = await repo.get_by_slug("potions")

        assert result is shop
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slug_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = ShopRepository(mock_session)
        result = await repo.get_by_slug("nonexistent")

        assert result is None

    async def test_get_by_slug_or_raise_found(self, mock_session: AsyncMock) -> None:
        shop = MagicMock(slug="potions")
        mock_session.execute.return_value = make_scalar_result(shop)

        repo = ShopRepository(mock_session)
        result = await repo.get_by_slug_or_raise("potions")

        assert result is shop

    async def test_get_by_slug_or_raise_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = ShopRepository(mock_session)
        with pytest.raises(NotFoundError):
            await repo.get_by_slug_or_raise("nonexistent")

    async def test_get_all_simple(self, mock_session: AsyncMock) -> None:
        shop = _make_shop_simple_mock()
        mock_session.execute.side_effect = [
            make_count_result(1),
            make_scalars_result([shop]),
        ]

        repo = ShopRepository(mock_session)
        result = await repo.get_all_simple()

        assert result.total == 1
        assert len(result.items) == 1
        assert mock_session.execute.await_count == 2

    async def test_get_all_simple_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = ShopRepository(mock_session)
        result = await repo.get_all_simple()

        assert result.total == 0
        assert result.items == []


# ---------------------------------------------------------------------------
# ShopItemRepository
# ---------------------------------------------------------------------------


class TestShopItemRepository:
    async def test_get_by_shop_and_template(self, mock_session: AsyncMock) -> None:
        item = MagicMock()
        mock_session.execute.return_value = make_scalar_result(item)

        repo = ShopItemRepository(mock_session)
        result = await repo.get_by_shop_and_template(uuid.uuid4(), uuid.uuid4())

        assert result is item
        mock_session.execute.assert_awaited_once()

    async def test_get_by_shop_and_template_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = ShopItemRepository(mock_session)
        result = await repo.get_by_shop_and_template(uuid.uuid4(), uuid.uuid4())

        assert result is None


# ---------------------------------------------------------------------------
# AuctionListingRepository
# ---------------------------------------------------------------------------


class TestAuctionListingRepository:
    async def test_get_active_paginated(self, mock_session: AsyncMock) -> None:
        listing = _make_auction_listing_mock()
        mock_session.execute.side_effect = [
            make_count_result(1),
            make_scalars_result([listing]),
        ]

        repo = AuctionListingRepository(mock_session)
        result = await repo.get_active_paginated()

        assert result.total == 1
        assert len(result.items) == 1
        assert mock_session.execute.await_count == 2

    async def test_get_active_paginated_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = AuctionListingRepository(mock_session)
        result = await repo.get_active_paginated()

        assert result.total == 0
        assert result.items == []

    async def test_get_with_bids(self, mock_session: AsyncMock) -> None:
        listing = MagicMock(id=uuid.uuid4())
        mock_session.execute.return_value = make_scalar_result(listing)

        repo = AuctionListingRepository(mock_session)
        result = await repo.get_with_bids(listing.id)

        assert result is listing
        mock_session.execute.assert_awaited_once()

    async def test_get_with_bids_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = AuctionListingRepository(mock_session)
        result = await repo.get_with_bids(uuid.uuid4())

        assert result is None

    async def test_get_by_seller_paginated(self, mock_session: AsyncMock) -> None:
        listing = _make_auction_listing_mock()
        mock_session.execute.side_effect = [
            make_count_result(2),
            make_scalars_result([listing, _make_auction_listing_mock()]),
        ]

        repo = AuctionListingRepository(mock_session)
        result = await repo.get_by_seller_paginated(uuid.uuid4())

        assert result.total == 2
        assert len(result.items) == 2

    async def test_get_expired_active(self, mock_session: AsyncMock) -> None:
        listing = MagicMock()
        mock_session.execute.return_value = make_scalars_result([listing])

        repo = AuctionListingRepository(mock_session)
        result = await repo.get_expired_active()

        assert len(result) == 1
        assert result[0] is listing
        mock_session.execute.assert_awaited_once()

    async def test_get_expired_active_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result([])

        repo = AuctionListingRepository(mock_session)
        result = await repo.get_expired_active()

        assert result == []


# ---------------------------------------------------------------------------
# AuctionBidRepository
# ---------------------------------------------------------------------------


class TestAuctionBidRepository:
    async def test_get_winning_bid(self, mock_session: AsyncMock) -> None:
        bid = MagicMock()
        mock_session.execute.return_value = make_scalar_result(bid)

        repo = AuctionBidRepository(mock_session)
        result = await repo.get_winning_bid(uuid.uuid4())

        assert result is bid
        mock_session.execute.assert_awaited_once()

    async def test_get_winning_bid_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = AuctionBidRepository(mock_session)
        result = await repo.get_winning_bid(uuid.uuid4())

        assert result is None

    async def test_get_by_bidder_paginated(self, mock_session: AsyncMock) -> None:
        bid = _make_auction_bid_mock()
        mock_session.execute.side_effect = [
            make_count_result(1),
            make_scalars_result([bid]),
        ]

        repo = AuctionBidRepository(mock_session)
        result = await repo.get_by_bidder_paginated(uuid.uuid4())

        assert result.total == 1
        assert len(result.items) == 1
        assert mock_session.execute.await_count == 2

    async def test_get_by_bidder_paginated_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = AuctionBidRepository(mock_session)
        result = await repo.get_by_bidder_paginated(uuid.uuid4())

        assert result.total == 0
        assert result.items == []
