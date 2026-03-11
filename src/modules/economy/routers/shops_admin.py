import uuid

from dishka import FromDishka
from fastapi import APIRouter, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.economy.dto import ShopCreateDTO, ShopItemCreateDTO, ShopItemReadDTO, ShopReadDTO, ShopUpdateDTO
from src.modules.economy.services import shop_service

shops_admin_router = APIRouter(
    prefix="/economy/shops",
    tags=["economy / shops / admin"],
    route_class=AuthAwareDishkaRoute,
)


@shops_admin_router.post("", status_code=status.HTTP_201_CREATED)
async def create_shop(
    data: ShopCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> ShopReadDTO:
    require_permission(user, "economy.create")
    result = await shop_service.create_shop(session, data)
    await session.commit()
    return result


@shops_admin_router.patch("/{shop_id}")
async def update_shop(
    shop_id: uuid.UUID,
    data: ShopUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> ShopReadDTO:
    require_permission(user, "economy.update")
    result = await shop_service.update_shop(session, shop_id, data)
    await session.commit()
    return result


@shops_admin_router.delete("/{shop_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_shop(
    shop_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "economy.delete")
    await shop_service.delete_shop(session, shop_id)
    await session.commit()


@shops_admin_router.post("/{shop_id}/items", status_code=status.HTTP_201_CREATED)
async def add_shop_item(
    shop_id: uuid.UUID,
    data: ShopItemCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> ShopItemReadDTO:
    require_permission(user, "economy.create")
    result = await shop_service.add_shop_item(session, shop_id, data)
    await session.commit()
    return result


@shops_admin_router.delete("/{shop_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_shop_item(
    shop_id: uuid.UUID,
    item_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "economy.delete")
    await shop_service.remove_shop_item(session, shop_id, item_id)
    await session.commit()
