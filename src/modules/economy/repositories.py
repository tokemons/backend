from datetime import UTC
from datetime import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from src.core.exceptions import NotFoundError
from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.economy.dto import (
    AuctionBidReadDTO,
    AuctionListingReadDTO,
    ShopCreateDTO,
    ShopItemCreateDTO,
    ShopItemReadDTO,
    ShopReadDTO,
    ShopSimpleDTO,
)
from src.modules.economy.models import AuctionBid, AuctionListing, Shop, ShopItem

if TYPE_CHECKING:
    import uuid


class ShopRepository(BaseRepository[Shop, ShopCreateDTO, ShopReadDTO]):
    _model = Shop
    _create_dto = ShopCreateDTO
    _read_dto = ShopReadDTO
    _default_order_by = (Shop.created_at,)

    async def get_by_slug(self, slug: str) -> Shop | None:
        query = (
            select(Shop)
            .where(Shop.slug == slug)
            .options(
                selectinload(Shop.items).selectinload(ShopItem.item_template),
            )
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_slug_or_raise(self, slug: str) -> Shop:

        shop = await self.get_by_slug(slug)
        if shop is None:
            msg = "Shop not found"
            raise NotFoundError(msg)
        return shop

    async def get_all_simple(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[ShopSimpleDTO]:
        count_query = select(func.count()).select_from(Shop)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = select(Shop).order_by(Shop.created_at).limit(limit).offset(offset)
        result = await self._session.execute(query)
        items = [ShopSimpleDTO.model_validate(s) for s in result.scalars().all()]

        return PaginatedResult(items=items, total=total)


class ShopItemRepository(BaseRepository[ShopItem, ShopItemCreateDTO, ShopItemReadDTO]):
    _model = ShopItem
    _create_dto = ShopItemCreateDTO
    _read_dto = ShopItemReadDTO

    async def get_by_shop_and_template(
        self,
        shop_id: "uuid.UUID",
        item_template_id: "uuid.UUID",
    ) -> ShopItem | None:
        query = (
            select(ShopItem)
            .where(
                ShopItem.shop_id == shop_id,
                ShopItem.item_template_id == item_template_id,
            )
            .options(selectinload(ShopItem.item_template))
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()


class AuctionListingRepository(
    BaseRepository[AuctionListing, AuctionListingReadDTO, AuctionListingReadDTO],
):
    _model = AuctionListing
    _create_dto = AuctionListingReadDTO
    _read_dto = AuctionListingReadDTO
    _default_order_by = (AuctionListing.created_at.desc(),)

    async def get_active_paginated(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[AuctionListingReadDTO]:
        base_filter = (AuctionListing.status == "active",)

        count_query = select(func.count()).select_from(AuctionListing).where(*base_filter)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(AuctionListing)
            .where(*base_filter)
            .order_by(AuctionListing.end_time.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [AuctionListingReadDTO.model_validate(a) for a in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def get_with_bids(self, listing_id: "uuid.UUID") -> AuctionListing | None:
        query = select(AuctionListing).where(AuctionListing.id == listing_id).options(selectinload(AuctionListing.bids))
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_seller_paginated(
        self,
        seller_character_id: "uuid.UUID",
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[AuctionListingReadDTO]:
        base_filter = (AuctionListing.seller_character_id == seller_character_id,)

        count_query = select(func.count()).select_from(AuctionListing).where(*base_filter)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(AuctionListing)
            .where(*base_filter)
            .order_by(AuctionListing.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [AuctionListingReadDTO.model_validate(a) for a in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def get_expired_active(self, batch_size: int = 100) -> list[AuctionListing]:

        query = (
            select(AuctionListing)
            .where(
                AuctionListing.status == "active",
                AuctionListing.end_time <= dt.now(UTC),
            )
            .order_by(AuctionListing.end_time.asc())
            .limit(batch_size)
            .options(selectinload(AuctionListing.bids))
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())


class AuctionBidRepository(BaseRepository[AuctionBid, AuctionBidReadDTO, AuctionBidReadDTO]):
    _model = AuctionBid
    _create_dto = AuctionBidReadDTO
    _read_dto = AuctionBidReadDTO

    async def get_winning_bid(self, listing_id: "uuid.UUID") -> AuctionBid | None:
        query = select(AuctionBid).where(
            AuctionBid.listing_id == listing_id,
            AuctionBid.is_winning.is_(True),
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_bidder_paginated(
        self,
        bidder_character_id: "uuid.UUID",
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[AuctionBidReadDTO]:
        base_filter = (AuctionBid.bidder_character_id == bidder_character_id,)

        count_query = select(func.count()).select_from(AuctionBid).where(*base_filter)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(AuctionBid).where(*base_filter).order_by(AuctionBid.created_at.desc()).limit(limit).offset(offset)
        )
        result = await self._session.execute(query)
        items = [AuctionBidReadDTO.model_validate(b) for b in result.scalars().all()]

        return PaginatedResult(items=items, total=total)
