import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.economy.dto import (
    AuctionBidReadDTO,
    AuctionListingCreateDTO,
    AuctionListingDetailDTO,
    AuctionListingReadDTO,
    PlaceBidRequestDTO,
)
from src.modules.economy.services import auction_service

auctions_router = APIRouter(
    prefix="/economy/auction",
    tags=["economy / auction"],
    route_class=AuthAwareDishkaRoute,
)


@auctions_router.get("/listings")
async def list_active_listings(
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[AuctionListingReadDTO]:
    result = await auction_service.list_active_listings(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@auctions_router.get("/listings/{listing_id}")
async def get_listing_detail(
    listing_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> AuctionListingDetailDTO:
    return await auction_service.get_listing_detail(session, listing_id)


@auctions_router.post("/listings", status_code=status.HTTP_201_CREATED)
async def create_listing(
    data: AuctionListingCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> AuctionListingReadDTO:
    character = await get_character_for_user(session, user)
    result = await auction_service.create_listing(session, character.id, data)
    await session.commit()
    return result


@auctions_router.delete("/listings/{listing_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_listing(
    listing_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    character = await get_character_for_user(session, user)
    await auction_service.cancel_listing(session, character.id, listing_id)
    await session.commit()


@auctions_router.post("/listings/{listing_id}/bid")
async def place_bid(
    listing_id: uuid.UUID,
    data: PlaceBidRequestDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> AuctionBidReadDTO:
    character = await get_character_for_user(session, user)
    result = await auction_service.place_bid(session, character.id, listing_id, data)
    await session.commit()
    return result


@auctions_router.post("/listings/{listing_id}/buyout")
async def buyout_listing(
    listing_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> AuctionListingReadDTO:
    character = await get_character_for_user(session, user)
    result = await auction_service.buyout_listing(session, character.id, listing_id)
    await session.commit()
    return result


@auctions_router.get("/my/listings")
async def get_my_listings(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[AuctionListingReadDTO]:
    character = await get_character_for_user(session, user)
    result = await auction_service.get_my_listings(session, character.id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@auctions_router.get("/my/bids")
async def get_my_bids(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[AuctionBidReadDTO]:
    character = await get_character_for_user(session, user)
    result = await auction_service.get_my_bids(session, character.id, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )
