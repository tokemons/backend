from typing import TYPE_CHECKING

from src.core.events.events import ItemAcquired
from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.repositories import apply_update
from src.modules.currency.dto import CurrencyOperationDTO
from src.modules.currency.services import credit, debit, get_balance
from src.modules.economy.dto import (
    ShopCreateDTO,
    ShopItemCreateDTO,
    ShopItemReadDTO,
    ShopReadDTO,
    ShopTransactionResultDTO,
    ShopUpdateDTO,
)
from src.modules.economy.models import Shop, ShopItem
from src.modules.economy.repositories import ShopItemRepository, ShopRepository
from src.modules.inventory.services import add_to_inventory, remove_from_inventory
from src.modules.items.repositories import ItemTemplateRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.events.bus import EventBus
    from src.core.types.repositories import PaginatedResult
    from src.modules.economy.dto import BuyRequestDTO, SellRequestDTO, ShopSimpleDTO


# ── Public ────────────────────────────────────────────


async def list_shops(
    session: "AsyncSession",
    limit: int = 20,
    offset: int = 0,
) -> "PaginatedResult[ShopSimpleDTO]":
    repo = ShopRepository(session)
    return await repo.get_all_simple(limit=limit, offset=offset)


async def get_shop_by_slug(session: "AsyncSession", slug: str) -> ShopReadDTO:
    repo = ShopRepository(session)
    shop = await repo.get_by_slug_or_raise(slug)
    items = []
    for si in shop.items:
        price = si.price_override if si.price_override is not None else si.item_template.base_buy_price
        items.append(
            ShopItemReadDTO(
                id=si.id,
                shop_id=si.shop_id,
                item_template_id=si.item_template_id,
                item_name=si.item_template.name,
                price=price,
                stock_limit=si.stock_limit,
                current_stock=si.current_stock,
            )
        )
    return ShopReadDTO(
        id=shop.id,
        slug=shop.slug,
        name=shop.name,
        map_id=shop.map_id,
        x=shop.x,
        y=shop.y,
        created_at=shop.created_at,
        updated_at=shop.updated_at,
        items=items,
    )


# ── Player ────────────────────────────────────────────


async def buy_item(
    session: "AsyncSession",
    event_bus: "EventBus",
    character_id: "uuid.UUID",
    shop_slug: str,
    data: "BuyRequestDTO",
) -> ShopTransactionResultDTO:
    shop_repo = ShopRepository(session)
    shop = await shop_repo.get_by_slug_or_raise(shop_slug)

    shop_item_repo = ShopItemRepository(session)
    shop_item = await shop_item_repo.get_by_shop_and_template(shop.id, data.item_template_id)
    if shop_item is None:
        msg = "Item not available in this shop"
        raise NotFoundError(msg)

    if shop_item.stock_limit is not None and (
        shop_item.current_stock is None or shop_item.current_stock < data.quantity
    ):
        msg = "Insufficient stock"
        raise AppValidationError(msg)

    price = shop_item.price_override if shop_item.price_override is not None else shop_item.item_template.base_buy_price
    total_price = price * data.quantity

    await debit(
        session,
        CurrencyOperationDTO(
            character_id=character_id,
            currency_code="GOLD",
            amount=total_price,
            reason="SHOP_BUY",
        ),
    )

    await add_to_inventory(session, character_id, data.item_template_id, data.quantity)

    if shop_item.stock_limit is not None and shop_item.current_stock is not None:
        shop_item.current_stock -= data.quantity

    await event_bus.emit(
        ItemAcquired(
            character_id=character_id,
            item_template_id=data.item_template_id,
            quantity=data.quantity,
            source="shop",
        ),
        session,
    )

    new_balance = await get_balance(session, character_id, "GOLD")

    return ShopTransactionResultDTO(
        item_template_id=data.item_template_id,
        quantity=data.quantity,
        total_price=total_price,
        new_balance=new_balance,
    )


async def sell_item(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    shop_slug: str,
    data: "SellRequestDTO",
) -> ShopTransactionResultDTO:
    shop_repo = ShopRepository(session)
    await shop_repo.get_by_slug_or_raise(shop_slug)

    item_repo = ItemTemplateRepository(session)
    item_template = await item_repo.get_by_id_or_raise(data.item_template_id, "Item template not found")

    if not item_template.is_tradeable:
        msg = "Item is not tradeable"
        raise AppValidationError(msg)

    sell_price = item_template.base_sell_price * data.quantity

    await remove_from_inventory(session, character_id, data.item_template_id, data.quantity)

    await credit(
        session,
        CurrencyOperationDTO(
            character_id=character_id,
            currency_code="GOLD",
            amount=sell_price,
            reason="SHOP_SELL",
        ),
    )

    new_balance = await get_balance(session, character_id, "GOLD")

    return ShopTransactionResultDTO(
        item_template_id=data.item_template_id,
        quantity=data.quantity,
        total_price=sell_price,
        new_balance=new_balance,
    )


# ── Admin ─────────────────────────────────────────────


async def create_shop(session: "AsyncSession", data: ShopCreateDTO) -> ShopReadDTO:
    shop = Shop(**data.model_dump())
    session.add(shop)
    await session.flush()
    await session.refresh(shop)
    return ShopReadDTO(
        id=shop.id,
        slug=shop.slug,
        name=shop.name,
        map_id=shop.map_id,
        x=shop.x,
        y=shop.y,
        created_at=shop.created_at,
        updated_at=shop.updated_at,
        items=[],
    )


async def update_shop(
    session: "AsyncSession",
    shop_id: "uuid.UUID",
    data: ShopUpdateDTO,
) -> ShopReadDTO:
    repo = ShopRepository(session)
    shop = await repo.get_by_id_or_raise(shop_id, "Shop not found")
    apply_update(shop, data)
    await session.flush()
    await session.refresh(shop)
    return ShopReadDTO(
        id=shop.id,
        slug=shop.slug,
        name=shop.name,
        map_id=shop.map_id,
        x=shop.x,
        y=shop.y,
        created_at=shop.created_at,
        updated_at=shop.updated_at,
        items=[],
    )


async def delete_shop(session: "AsyncSession", shop_id: "uuid.UUID") -> None:
    repo = ShopRepository(session)
    shop = await repo.get_by_id_or_raise(shop_id, "Shop not found")
    await repo.delete(shop)


async def add_shop_item(
    session: "AsyncSession",
    shop_id: "uuid.UUID",
    data: ShopItemCreateDTO,
) -> ShopItemReadDTO:
    shop_repo = ShopRepository(session)
    await shop_repo.get_by_id_or_raise(shop_id, "Shop not found")

    item_repo = ItemTemplateRepository(session)
    item_template = await item_repo.get_by_id_or_raise(data.item_template_id, "Item template not found")

    shop_item_repo = ShopItemRepository(session)
    existing = await shop_item_repo.get_by_shop_and_template(shop_id, data.item_template_id)
    if existing is not None:
        msg = "Item already exists in this shop"
        raise ConflictError(msg)

    current_stock = data.stock_limit if data.stock_limit is not None else None
    shop_item = ShopItem(
        shop_id=shop_id,
        item_template_id=data.item_template_id,
        price_override=data.price_override,
        stock_limit=data.stock_limit,
        current_stock=current_stock,
    )
    session.add(shop_item)
    await session.flush()
    await session.refresh(shop_item)

    price = data.price_override if data.price_override is not None else item_template.base_buy_price
    return ShopItemReadDTO(
        id=shop_item.id,
        shop_id=shop_item.shop_id,
        item_template_id=shop_item.item_template_id,
        item_name=item_template.name,
        price=price,
        stock_limit=shop_item.stock_limit,
        current_stock=shop_item.current_stock,
    )


async def remove_shop_item(
    session: "AsyncSession",
    shop_id: "uuid.UUID",
    item_id: "uuid.UUID",
) -> None:
    shop_repo = ShopRepository(session)
    await shop_repo.get_by_id_or_raise(shop_id, "Shop not found")

    shop_item_repo = ShopItemRepository(session)
    shop_item = await shop_item_repo.get_by_id_or_raise(item_id, "Shop item not found")
    await shop_item_repo.delete(shop_item)
