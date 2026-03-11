from dishka import FromDishka
from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.economy.dto import AuctionSettlementResultDTO
from src.modules.economy.services import auction_service

auctions_admin_router = APIRouter(
    prefix="/economy/auction/admin",
    tags=["economy / auction / admin"],
    route_class=AuthAwareDishkaRoute,
)


@auctions_admin_router.post("/settle")
async def settle_expired(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> AuctionSettlementResultDTO:
    require_permission(user, "economy.settle")
    result = await auction_service.settle_expired(session)
    await session.commit()
    return result
