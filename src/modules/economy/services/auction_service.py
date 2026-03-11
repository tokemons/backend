from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from src.config import settings
from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.currency.dto import CurrencyOperationDTO
from src.modules.currency.services import credit, debit
from src.modules.economy.constants import AuctionListingStatus
from src.modules.economy.dto import (
    AuctionBidReadDTO,
    AuctionListingDetailDTO,
    AuctionListingReadDTO,
    AuctionSettlementResultDTO,
)
from src.modules.economy.models import AuctionBid, AuctionListing
from src.modules.economy.repositories import AuctionBidRepository, AuctionListingRepository
from src.modules.inventory.services import add_to_inventory, remove_from_inventory
from src.modules.items.repositories import ItemTemplateRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.types.repositories import PaginatedResult
    from src.modules.economy.dto import AuctionListingCreateDTO, PlaceBidRequestDTO


# ── Public ────────────────────────────────────────────


async def list_active_listings(
    session: "AsyncSession",
    limit: int = 20,
    offset: int = 0,
) -> "PaginatedResult[AuctionListingReadDTO]":
    repo = AuctionListingRepository(session)
    return await repo.get_active_paginated(limit=limit, offset=offset)


async def get_listing_detail(
    session: "AsyncSession",
    listing_id: "uuid.UUID",
) -> AuctionListingDetailDTO:
    repo = AuctionListingRepository(session)
    listing = await repo.get_with_bids(listing_id)
    if listing is None:
        msg = "Listing not found"
        raise NotFoundError(msg)
    bids = [AuctionBidReadDTO.model_validate(b) for b in listing.bids]
    return AuctionListingDetailDTO(
        id=listing.id,
        seller_character_id=listing.seller_character_id,
        item_template_id=listing.item_template_id,
        quantity=listing.quantity,
        item_name=listing.item_name,
        starting_price=listing.starting_price,
        buyout_price=listing.buyout_price,
        current_bid=listing.current_bid,
        bid_increment=listing.bid_increment,
        duration_hours=listing.duration_hours,
        end_time=listing.end_time,
        status=listing.status,
        winner_character_id=listing.winner_character_id,
        winning_bid=listing.winning_bid,
        settled_at=listing.settled_at,
        created_at=listing.created_at,
        updated_at=listing.updated_at,
        bids=bids,
    )


# ── Player ────────────────────────────────────────────


async def create_listing(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    data: "AuctionListingCreateDTO",
) -> AuctionListingReadDTO:
    if data.duration_hours < settings.game.auction_min_duration_hours:
        msg = f"Duration must be at least {settings.game.auction_min_duration_hours} hours"
        raise AppValidationError(msg)
    if data.duration_hours > settings.game.auction_max_duration_hours:
        msg = f"Duration must be at most {settings.game.auction_max_duration_hours} hours"
        raise AppValidationError(msg)

    if data.buyout_price is not None and data.buyout_price <= data.starting_price:
        msg = "Buyout price must be greater than starting price"
        raise AppValidationError(msg)

    item_repo = ItemTemplateRepository(session)
    item_template = await item_repo.get_by_id_or_raise(data.item_template_id, "Item template not found")

    if not item_template.is_tradeable:
        msg = "Item is not tradeable"
        raise AppValidationError(msg)

    # Escrow: remove from inventory
    await remove_from_inventory(session, character_id, data.item_template_id, data.quantity)

    end_time = datetime.now(UTC) + timedelta(hours=data.duration_hours)

    listing = AuctionListing(
        seller_character_id=character_id,
        item_template_id=data.item_template_id,
        quantity=data.quantity,
        item_name=item_template.name,
        starting_price=data.starting_price,
        buyout_price=data.buyout_price,
        bid_increment=data.bid_increment,
        duration_hours=data.duration_hours,
        end_time=end_time,
    )
    session.add(listing)
    await session.flush()
    await session.refresh(listing)

    return AuctionListingReadDTO.model_validate(listing)


async def cancel_listing(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    listing_id: "uuid.UUID",
) -> None:
    repo = AuctionListingRepository(session)
    listing = await repo.get_by_id_or_raise(listing_id, "Listing not found")

    if listing.seller_character_id != character_id:
        msg = "Not your listing"
        raise AppValidationError(msg)

    if listing.status != AuctionListingStatus.ACTIVE:
        msg = "Listing is not active"
        raise AppValidationError(msg)

    if listing.current_bid > 0:
        msg = "Cannot cancel listing with existing bids"
        raise AppValidationError(msg)

    # Return item to seller
    await add_to_inventory(session, character_id, listing.item_template_id, listing.quantity)

    listing.status = AuctionListingStatus.CANCELLED
    await session.flush()


async def place_bid(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    listing_id: "uuid.UUID",
    data: "PlaceBidRequestDTO",
) -> AuctionBidReadDTO:
    repo = AuctionListingRepository(session)
    listing = await repo.get_by_id_or_raise(listing_id, "Listing not found")

    if listing.status != AuctionListingStatus.ACTIVE:
        msg = "Listing is not active"
        raise AppValidationError(msg)

    if listing.end_time <= datetime.now(UTC):
        msg = "Auction has ended"
        raise AppValidationError(msg)

    if listing.seller_character_id == character_id:
        msg = "Cannot bid on own listing"
        raise AppValidationError(msg)

    # Validate bid amount
    if listing.current_bid == 0:
        if data.amount < listing.starting_price:
            msg = f"First bid must be at least {listing.starting_price}"
            raise AppValidationError(msg)
    else:
        min_bid = listing.current_bid + listing.bid_increment
        if data.amount < min_bid:
            msg = f"Bid must be at least {min_bid}"
            raise AppValidationError(msg)

    # Escrow bid amount
    await debit(
        session,
        CurrencyOperationDTO(
            character_id=character_id,
            currency_code="GOLD",
            amount=data.amount,
            reason="AUCTION_BID",
        ),
    )

    # Refund previous winning bidder
    bid_repo = AuctionBidRepository(session)
    prev_winner = await bid_repo.get_winning_bid(listing_id)
    if prev_winner is not None:
        await credit(
            session,
            CurrencyOperationDTO(
                character_id=prev_winner.bidder_character_id,
                currency_code="GOLD",
                amount=prev_winner.amount,
                reason="AUCTION_OUTBID_REFUND",
            ),
        )
        prev_winner.is_winning = False
        prev_winner.is_refunded = True
        prev_winner.refunded_at = datetime.now(UTC)

    # Create new bid
    new_bid = AuctionBid(
        listing_id=listing_id,
        bidder_character_id=character_id,
        amount=data.amount,
        is_winning=True,
    )
    session.add(new_bid)

    listing.current_bid = data.amount
    await session.flush()
    await session.refresh(new_bid)

    return AuctionBidReadDTO.model_validate(new_bid)


async def buyout_listing(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    listing_id: "uuid.UUID",
) -> AuctionListingReadDTO:
    repo = AuctionListingRepository(session)
    listing = await repo.get_with_bids(listing_id)
    if listing is None:
        msg = "Listing not found"
        raise NotFoundError(msg)

    if listing.buyout_price is None:
        msg = "Listing does not have a buyout price"
        raise AppValidationError(msg)

    if listing.status != AuctionListingStatus.ACTIVE:
        msg = "Listing is not active"
        raise AppValidationError(msg)

    if listing.seller_character_id == character_id:
        msg = "Cannot buyout own listing"
        raise AppValidationError(msg)

    # Escrow buyout price
    await debit(
        session,
        CurrencyOperationDTO(
            character_id=character_id,
            currency_code="GOLD",
            amount=listing.buyout_price,
            reason="AUCTION_BID",
        ),
    )

    # Refund all previous bidders
    for bid in listing.bids:
        if bid.is_winning and not bid.is_refunded:
            await credit(
                session,
                CurrencyOperationDTO(
                    character_id=bid.bidder_character_id,
                    currency_code="GOLD",
                    amount=bid.amount,
                    reason="AUCTION_OUTBID_REFUND",
                ),
            )
            bid.is_winning = False
            bid.is_refunded = True
            bid.refunded_at = datetime.now(UTC)

    # Create buyout bid
    buyout_bid = AuctionBid(
        listing_id=listing_id,
        bidder_character_id=character_id,
        amount=listing.buyout_price,
        is_buyout=True,
        is_winning=True,
    )
    session.add(buyout_bid)

    # Settle immediately
    await _settle_listing(session, listing, character_id, listing.buyout_price)
    listing.status = AuctionListingStatus.COMPLETED
    await session.flush()
    await session.refresh(listing)

    return AuctionListingReadDTO.model_validate(listing)


# ── My listings / bids ────────────────────────────────


async def get_my_listings(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    limit: int = 20,
    offset: int = 0,
) -> "PaginatedResult[AuctionListingReadDTO]":
    repo = AuctionListingRepository(session)
    return await repo.get_by_seller_paginated(character_id, limit=limit, offset=offset)


async def get_my_bids(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    limit: int = 20,
    offset: int = 0,
) -> "PaginatedResult[AuctionBidReadDTO]":
    repo = AuctionBidRepository(session)
    return await repo.get_by_bidder_paginated(character_id, limit=limit, offset=offset)


# ── Admin settle ──────────────────────────────────────


async def settle_expired(session: "AsyncSession") -> AuctionSettlementResultDTO:
    repo = AuctionListingRepository(session)
    batch_size = settings.game.auction_settlement_batch_size
    expired = await repo.get_expired_active(batch_size)

    settled_count = 0
    for listing in expired:
        winning_bid = _find_winning_bid(listing.bids)

        if winning_bid is not None:
            await _settle_listing(
                session,
                listing,
                winning_bid.bidder_character_id,
                winning_bid.amount,
            )
            listing.status = AuctionListingStatus.SETTLED

            # Refund unrefunded losing bids
            for bid in listing.bids:
                if not bid.is_winning and not bid.is_refunded:
                    await credit(
                        session,
                        CurrencyOperationDTO(
                            character_id=bid.bidder_character_id,
                            currency_code="GOLD",
                            amount=bid.amount,
                            reason="AUCTION_OUTBID_REFUND",
                        ),
                    )
                    bid.is_refunded = True
                    bid.refunded_at = datetime.now(UTC)
        else:
            # No bids — return item to seller
            await add_to_inventory(
                session,
                listing.seller_character_id,
                listing.item_template_id,
                listing.quantity,
            )
            listing.status = AuctionListingStatus.EXPIRED

        settled_count += 1

    await session.flush()
    return AuctionSettlementResultDTO(settled_count=settled_count)


# ── Internal helpers ──────────────────────────────────


def _find_winning_bid(bids: list[AuctionBid]) -> AuctionBid | None:
    for bid in bids:
        if bid.is_winning:
            return bid
    return None


async def _settle_listing(
    session: "AsyncSession",
    listing: AuctionListing,
    winner_character_id: "uuid.UUID",
    winning_bid: int,
) -> None:
    # Transfer item to winner
    await add_to_inventory(session, winner_character_id, listing.item_template_id, listing.quantity)

    # Calculate fee and pay seller
    fee = max(1, winning_bid * settings.economy.cost.marketplace_fee_percent // 100)
    seller_amount = winning_bid - fee

    if seller_amount > 0:
        await credit(
            session,
            CurrencyOperationDTO(
                character_id=listing.seller_character_id,
                currency_code="GOLD",
                amount=seller_amount,
                reason="AUCTION_SALE",
            ),
        )

    listing.winner_character_id = winner_character_id
    listing.winning_bid = winning_bid
    listing.settled_at = datetime.now(UTC)
