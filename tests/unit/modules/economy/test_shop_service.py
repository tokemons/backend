import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.economy.dto import BuyRequestDTO, SellRequestDTO
from src.modules.economy.services.shop_service import buy_item, sell_item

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
