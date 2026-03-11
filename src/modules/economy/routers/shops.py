from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.economy.dto import (
    BuyRequestDTO,
    SellRequestDTO,
    ShopReadDTO,
    ShopSimpleDTO,
    ShopTransactionResultDTO,
)
from src.modules.economy.services import shop_service

shops_router = APIRouter(prefix="/economy/shops", tags=["economy / shops"], route_class=AuthAwareDishkaRoute)


@shops_router.get("")
async def list_shops(
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[ShopSimpleDTO]:
    result = await shop_service.list_shops(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@shops_router.get("/{slug}")
async def get_shop(
    slug: str,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> ShopReadDTO:
    return await shop_service.get_shop_by_slug(session, slug)


@shops_router.post("/{slug}/buy")
async def buy_item(
    slug: str,
    data: BuyRequestDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    request: Request,
) -> ShopTransactionResultDTO:
    character = await get_character_for_user(session, user)
    event_bus = request.app.state.event_bus
    result = await shop_service.buy_item(session, event_bus, character.id, slug, data)
    await session.commit()
    return result


@shops_router.post("/{slug}/sell")
async def sell_item(
    slug: str,
    data: SellRequestDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> ShopTransactionResultDTO:
    character = await get_character_for_user(session, user)
    result = await shop_service.sell_item(session, character.id, slug, data)
    await session.commit()
    return result
