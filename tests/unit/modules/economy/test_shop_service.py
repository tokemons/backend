import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.economy.dto import (
    BuyRequestDTO,
    SellRequestDTO,
    ShopCreateDTO,
    ShopItemCreateDTO,
    ShopUpdateDTO,
)
from src.modules.economy.services.shop_service import (
    add_shop_item,
    buy_item,
    create_shop,
    delete_shop,
    get_shop_by_slug,
    list_shops,
    remove_shop_item,
    sell_item,
    update_shop,
)

_PATCH_SHOP_REPO = "src.modules.economy.services.shop_service.ShopRepository"
_PATCH_SHOP_ITEM_REPO = "src.modules.economy.services.shop_service.ShopItemRepository"
_PATCH_ITEM_TEMPLATE_REPO = "src.modules.economy.services.shop_service.ItemTemplateRepository"


def _make_shop(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": "general-store",
        "name": "General Store",
        "map_id": None,
        "x": 0,
        "y": 0,
        "items": [],
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_shop_item(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "shop_id": uuid.uuid4(),
        "item_template_id": uuid.uuid4(),
        "price_override": None,
        "stock_limit": None,
        "current_stock": None,
        "item_template": _make_item_template(),
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_item_template(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": "potion",
        "name": "Potion",
        "base_buy_price": 100,
        "base_sell_price": 50,
        "is_tradeable": True,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# ── buy_item tests ────────────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.shop_service.get_balance", new_callable=AsyncMock, return_value=900)
@patch("src.modules.economy.services.shop_service.add_to_inventory", new_callable=AsyncMock)
@patch("src.modules.economy.services.shop_service.debit", new_callable=AsyncMock)
@patch(_PATCH_SHOP_ITEM_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_buy_success(
    mock_shop_repo_cls: MagicMock,
    mock_si_repo_cls: MagicMock,
    mock_debit: AsyncMock,
    mock_add_inv: AsyncMock,
    mock_get_balance: AsyncMock,
) -> None:
    session = AsyncMock()
    event_bus = AsyncMock()
    character_id = uuid.uuid4()
    item_template_id = uuid.uuid4()
    item_template = _make_item_template(id=item_template_id, base_buy_price=100)
    shop = _make_shop()
    shop_item = _make_shop_item(item_template_id=item_template_id, item_template=item_template)

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)
    mock_si_repo_cls.return_value.get_by_shop_and_template = AsyncMock(return_value=shop_item)

    data = BuyRequestDTO(item_template_id=item_template_id, quantity=2)
    result = await buy_item(session, event_bus, character_id, "general-store", data)

    assert result.quantity == 2
    assert result.total_price == 200
    mock_debit.assert_awaited_once()
    mock_add_inv.assert_awaited_once()


@pytest.mark.asyncio
@patch(_PATCH_SHOP_ITEM_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_buy_out_of_stock(
    mock_shop_repo_cls: MagicMock,
    mock_si_repo_cls: MagicMock,
) -> None:
    session = AsyncMock()
    event_bus = AsyncMock()
    item_template_id = uuid.uuid4()
    shop = _make_shop()
    shop_item = _make_shop_item(
        item_template_id=item_template_id,
        stock_limit=5,
        current_stock=1,
    )

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)
    mock_si_repo_cls.return_value.get_by_shop_and_template = AsyncMock(return_value=shop_item)

    data = BuyRequestDTO(item_template_id=item_template_id, quantity=3)
    with pytest.raises(AppValidationError, match="Insufficient stock"):
        await buy_item(session, event_bus, uuid.uuid4(), "general-store", data)


@pytest.mark.asyncio
@patch("src.modules.economy.services.shop_service.get_balance", new_callable=AsyncMock, return_value=700)
@patch("src.modules.economy.services.shop_service.add_to_inventory", new_callable=AsyncMock)
@patch("src.modules.economy.services.shop_service.debit", new_callable=AsyncMock)
@patch(_PATCH_SHOP_ITEM_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_buy_price_override(
    mock_shop_repo_cls: MagicMock,
    mock_si_repo_cls: MagicMock,
    mock_debit: AsyncMock,
    mock_add_inv: AsyncMock,
    mock_get_balance: AsyncMock,
) -> None:
    session = AsyncMock()
    event_bus = AsyncMock()
    item_template_id = uuid.uuid4()
    item_template = _make_item_template(id=item_template_id, base_buy_price=100)
    shop = _make_shop()
    shop_item = _make_shop_item(
        item_template_id=item_template_id,
        price_override=150,
        item_template=item_template,
    )

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)
    mock_si_repo_cls.return_value.get_by_shop_and_template = AsyncMock(return_value=shop_item)

    data = BuyRequestDTO(item_template_id=item_template_id, quantity=2)
    result = await buy_item(session, event_bus, uuid.uuid4(), "general-store", data)

    assert result.total_price == 300  # 150 * 2


@pytest.mark.asyncio
@patch("src.modules.economy.services.shop_service.debit", new_callable=AsyncMock)
@patch(_PATCH_SHOP_ITEM_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_buy_insufficient_funds(
    mock_shop_repo_cls: MagicMock,
    mock_si_repo_cls: MagicMock,
    mock_debit: AsyncMock,
) -> None:
    session = AsyncMock()
    event_bus = AsyncMock()
    item_template_id = uuid.uuid4()
    shop = _make_shop()
    shop_item = _make_shop_item(item_template_id=item_template_id)

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)
    mock_si_repo_cls.return_value.get_by_shop_and_template = AsyncMock(return_value=shop_item)
    mock_debit.side_effect = AppValidationError("Insufficient funds")

    data = BuyRequestDTO(item_template_id=item_template_id, quantity=1)
    with pytest.raises(AppValidationError, match="Insufficient funds"):
        await buy_item(session, event_bus, uuid.uuid4(), "general-store", data)


@pytest.mark.asyncio
@patch("src.modules.economy.services.shop_service.get_balance", new_callable=AsyncMock, return_value=900)
@patch("src.modules.economy.services.shop_service.add_to_inventory", new_callable=AsyncMock)
@patch("src.modules.economy.services.shop_service.debit", new_callable=AsyncMock)
@patch(_PATCH_SHOP_ITEM_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_buy_stock_decrement(
    mock_shop_repo_cls: MagicMock,
    mock_si_repo_cls: MagicMock,
    mock_debit: AsyncMock,
    mock_add_inv: AsyncMock,
    mock_get_balance: AsyncMock,
) -> None:
    session = AsyncMock()
    event_bus = AsyncMock()
    item_template_id = uuid.uuid4()
    item_template = _make_item_template(id=item_template_id)
    shop = _make_shop()
    shop_item = _make_shop_item(
        item_template_id=item_template_id,
        stock_limit=10,
        current_stock=5,
        item_template=item_template,
    )

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)
    mock_si_repo_cls.return_value.get_by_shop_and_template = AsyncMock(return_value=shop_item)

    data = BuyRequestDTO(item_template_id=item_template_id, quantity=2)
    await buy_item(session, event_bus, uuid.uuid4(), "general-store", data)

    assert shop_item.current_stock == 3


@pytest.mark.asyncio
@patch(_PATCH_SHOP_ITEM_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_buy_item_not_in_shop(
    mock_shop_repo_cls: MagicMock,
    mock_si_repo_cls: MagicMock,
) -> None:
    session = AsyncMock()
    event_bus = AsyncMock()
    shop = _make_shop()

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)
    mock_si_repo_cls.return_value.get_by_shop_and_template = AsyncMock(return_value=None)

    data = BuyRequestDTO(item_template_id=uuid.uuid4(), quantity=1)
    with pytest.raises(NotFoundError, match="Item not available"):
        await buy_item(session, event_bus, uuid.uuid4(), "general-store", data)


# ── sell_item tests ───────────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.shop_service.get_balance", new_callable=AsyncMock, return_value=550)
@patch("src.modules.economy.services.shop_service.credit", new_callable=AsyncMock)
@patch("src.modules.economy.services.shop_service.remove_from_inventory", new_callable=AsyncMock)
@patch(_PATCH_ITEM_TEMPLATE_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_sell_success(
    mock_shop_repo_cls: MagicMock,
    mock_item_repo_cls: MagicMock,
    mock_remove_inv: AsyncMock,
    mock_credit: AsyncMock,
    mock_get_balance: AsyncMock,
) -> None:
    session = AsyncMock()
    character_id = uuid.uuid4()
    item_template_id = uuid.uuid4()
    shop = _make_shop()
    item_template = _make_item_template(id=item_template_id, base_sell_price=50, is_tradeable=True)

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)
    mock_item_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=item_template)

    data = SellRequestDTO(item_template_id=item_template_id, quantity=3)
    result = await sell_item(session, character_id, "general-store", data)

    assert result.total_price == 150  # 50 * 3
    mock_remove_inv.assert_awaited_once()
    mock_credit.assert_awaited_once()


@pytest.mark.asyncio
@patch(_PATCH_ITEM_TEMPLATE_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_sell_not_tradeable(
    mock_shop_repo_cls: MagicMock,
    mock_item_repo_cls: MagicMock,
) -> None:
    session = AsyncMock()
    item_template = _make_item_template(is_tradeable=False)
    shop = _make_shop()

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)
    mock_item_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=item_template)

    data = SellRequestDTO(item_template_id=uuid.uuid4(), quantity=1)
    with pytest.raises(AppValidationError, match="not tradeable"):
        await sell_item(session, uuid.uuid4(), "general-store", data)


@pytest.mark.asyncio
@patch("src.modules.economy.services.shop_service.remove_from_inventory", new_callable=AsyncMock)
@patch(_PATCH_ITEM_TEMPLATE_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_sell_insufficient_quantity(
    mock_shop_repo_cls: MagicMock,
    mock_item_repo_cls: MagicMock,
    mock_remove_inv: AsyncMock,
) -> None:
    session = AsyncMock()
    item_template = _make_item_template(is_tradeable=True)
    shop = _make_shop()

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)
    mock_item_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=item_template)
    mock_remove_inv.side_effect = AppValidationError("Insufficient quantity")

    data = SellRequestDTO(item_template_id=uuid.uuid4(), quantity=99)
    with pytest.raises(AppValidationError, match="Insufficient quantity"):
        await sell_item(session, uuid.uuid4(), "general-store", data)


# ── get_shop_by_slug tests ───────────────────────────


def _make_mock_session() -> AsyncMock:
    """Create a mock session with a refresh that fills in DB-generated defaults."""
    now = datetime.now(UTC)
    _defaults: dict[str, object] = {
        "id": uuid.uuid4,
        "created_at": lambda: now,
        "updated_at": lambda: now,
        "slug": lambda: "new-shop",
        "name": lambda: "New Shop",
        "map_id": lambda: None,
        "x": lambda: 0,
        "y": lambda: 0,
        "shop_id": uuid.uuid4,
        "item_template_id": uuid.uuid4,
        "price_override": lambda: None,
        "stock_limit": lambda: None,
        "current_stock": lambda: None,
    }

    async def _refresh(obj: object) -> None:
        for attr, factory in _defaults.items():
            if hasattr(obj, attr) and getattr(obj, attr) is None and callable(factory):
                setattr(obj, attr, factory())

    session = AsyncMock()
    session.refresh = AsyncMock(side_effect=_refresh)
    return session


@pytest.mark.asyncio
@patch(_PATCH_SHOP_REPO)
async def test_get_shop_by_slug_uses_base_buy_price(
    mock_shop_repo_cls: MagicMock,
) -> None:
    session = AsyncMock()
    item_template = _make_item_template(base_buy_price=100)
    shop_item = _make_shop_item(item_template=item_template, price_override=None)
    shop = _make_shop(
        items=[shop_item],
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)

    result = await get_shop_by_slug(session, "general-store")

    assert result.slug == shop.slug
    assert len(result.items) == 1
    assert result.items[0].price == 100


@pytest.mark.asyncio
@patch(_PATCH_SHOP_REPO)
async def test_get_shop_by_slug_uses_price_override(
    mock_shop_repo_cls: MagicMock,
) -> None:
    session = AsyncMock()
    item_template = _make_item_template(base_buy_price=100)
    shop_item = _make_shop_item(item_template=item_template, price_override=250)
    shop = _make_shop(
        items=[shop_item],
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    mock_shop_repo_cls.return_value.get_by_slug_or_raise = AsyncMock(return_value=shop)

    result = await get_shop_by_slug(session, "general-store")

    assert result.items[0].price == 250


# ── list_shops tests ─────────────────────────────────


@pytest.mark.asyncio
@patch(_PATCH_SHOP_REPO)
async def test_list_shops_delegates_to_repo(
    mock_shop_repo_cls: MagicMock,
) -> None:
    session = AsyncMock()
    sentinel = MagicMock()
    mock_shop_repo_cls.return_value.get_all_simple = AsyncMock(return_value=sentinel)

    result = await list_shops(session, limit=10, offset=5)

    assert result is sentinel
    mock_shop_repo_cls.return_value.get_all_simple.assert_awaited_once_with(limit=10, offset=5)


# ── create_shop tests ────────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.shop_service.Shop")
async def test_create_shop_success(
    mock_shop_model: MagicMock,
) -> None:
    session = _make_mock_session()
    shop_instance = MagicMock()
    shop_instance.id = uuid.uuid4()
    shop_instance.slug = "my-shop"
    shop_instance.name = "My Shop"
    shop_instance.map_id = None
    shop_instance.x = 0
    shop_instance.y = 0
    shop_instance.created_at = datetime.now(UTC)
    shop_instance.updated_at = datetime.now(UTC)
    mock_shop_model.return_value = shop_instance

    data = ShopCreateDTO(slug="my-shop", name="My Shop")
    result = await create_shop(session, data)

    session.add.assert_called_once_with(shop_instance)
    session.flush.assert_awaited_once()
    session.refresh.assert_awaited_once_with(shop_instance)
    assert result.slug == "my-shop"
    assert result.name == "My Shop"
    assert result.items == []


# ── update_shop tests ────────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.shop_service.apply_update")
@patch(_PATCH_SHOP_REPO)
async def test_update_shop_success(
    mock_shop_repo_cls: MagicMock,
    mock_apply_update: MagicMock,
) -> None:
    session = _make_mock_session()
    shop = _make_shop(
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    shop_id = shop.id

    mock_shop_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=shop)

    data = ShopUpdateDTO(name="Updated Shop")
    result = await update_shop(session, shop_id, data)

    mock_apply_update.assert_called_once_with(shop, data)
    session.flush.assert_awaited_once()
    assert result.id == shop_id


# ── delete_shop tests ────────────────────────────────


@pytest.mark.asyncio
@patch(_PATCH_SHOP_REPO)
async def test_delete_shop_success(
    mock_shop_repo_cls: MagicMock,
) -> None:
    session = AsyncMock()
    shop = _make_shop()
    shop_id = shop.id

    mock_shop_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=shop)
    mock_shop_repo_cls.return_value.delete = AsyncMock()

    await delete_shop(session, shop_id)

    mock_shop_repo_cls.return_value.get_by_id_or_raise.assert_awaited_once_with(shop_id, "Shop not found")
    mock_shop_repo_cls.return_value.delete.assert_awaited_once_with(shop)


# ── add_shop_item tests ──────────────────────────────


@pytest.mark.asyncio
@patch("src.modules.economy.services.shop_service.ShopItem")
@patch(_PATCH_ITEM_TEMPLATE_REPO)
@patch(_PATCH_SHOP_ITEM_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_add_shop_item_success(
    mock_shop_repo_cls: MagicMock,
    mock_si_repo_cls: MagicMock,
    mock_item_repo_cls: MagicMock,
    mock_shop_item_model: MagicMock,
) -> None:
    session = _make_mock_session()
    shop_id = uuid.uuid4()
    item_template_id = uuid.uuid4()
    item_template = _make_item_template(id=item_template_id, base_buy_price=200)

    shop_item_instance = MagicMock()
    shop_item_instance.id = uuid.uuid4()
    shop_item_instance.shop_id = shop_id
    shop_item_instance.item_template_id = item_template_id
    shop_item_instance.price_override = None
    shop_item_instance.stock_limit = None
    shop_item_instance.current_stock = None
    mock_shop_item_model.return_value = shop_item_instance

    mock_shop_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=_make_shop(id=shop_id))
    mock_item_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=item_template)
    mock_si_repo_cls.return_value.get_by_shop_and_template = AsyncMock(return_value=None)

    data = ShopItemCreateDTO(item_template_id=item_template_id)
    result = await add_shop_item(session, shop_id, data)

    session.add.assert_called_once_with(shop_item_instance)
    assert result.price == 200  # falls back to base_buy_price
    assert result.item_name == item_template.name


@pytest.mark.asyncio
@patch(_PATCH_ITEM_TEMPLATE_REPO)
@patch(_PATCH_SHOP_ITEM_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_add_shop_item_already_exists_raises(
    mock_shop_repo_cls: MagicMock,
    mock_si_repo_cls: MagicMock,
    mock_item_repo_cls: MagicMock,
) -> None:
    session = AsyncMock()
    shop_id = uuid.uuid4()
    item_template_id = uuid.uuid4()

    mock_shop_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=_make_shop(id=shop_id))
    mock_item_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=_make_item_template())
    mock_si_repo_cls.return_value.get_by_shop_and_template = AsyncMock(return_value=_make_shop_item())

    data = ShopItemCreateDTO(item_template_id=item_template_id)
    with pytest.raises(ConflictError, match="already exists"):
        await add_shop_item(session, shop_id, data)


# ── remove_shop_item tests ───────────────────────────


@pytest.mark.asyncio
@patch(_PATCH_SHOP_ITEM_REPO)
@patch(_PATCH_SHOP_REPO)
async def test_remove_shop_item_success(
    mock_shop_repo_cls: MagicMock,
    mock_si_repo_cls: MagicMock,
) -> None:
    session = AsyncMock()
    shop_id = uuid.uuid4()
    item_id = uuid.uuid4()
    shop_item = _make_shop_item(id=item_id)

    mock_shop_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=_make_shop(id=shop_id))
    mock_si_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=shop_item)
    mock_si_repo_cls.return_value.delete = AsyncMock()

    await remove_shop_item(session, shop_id, item_id)

    mock_si_repo_cls.return_value.get_by_id_or_raise.assert_awaited_once_with(item_id, "Shop item not found")
    mock_si_repo_cls.return_value.delete.assert_awaited_once_with(shop_item)
