import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.inventory import services
from src.modules.items.constants import EffectType, ItemType
from tests.factories.inventory import build_inventory_read_dto
from tests.factories.items import build_item_read_dto

_PATCH_INV_REPO = "src.modules.inventory.services.PlayerInventoryRepository"
_PATCH_ITEM_REPO = "src.modules.inventory.services.ItemTemplateRepository"


def _make_item_template(**kwargs: object) -> AsyncMock:
    defaults = {
        "id": uuid.uuid4(),
        "slug": "potion",
        "name": "Potion",
        "item_type": ItemType.CONSUMABLE,
        "stackable": True,
        "max_stack": 99,
        "effect_type": EffectType.HEAL_HP,
        "effect_value": 20,
    }
    defaults.update(kwargs)
    mock = AsyncMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_inventory_instance(**kwargs: object) -> AsyncMock:

    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "character_id": uuid.uuid4(),
        "item_template_id": uuid.uuid4(),
        "quantity": 5,
        "item_template": build_item_read_dto(),
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(kwargs)
    mock = AsyncMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


class TestGetInventoryPaginated:
    async def test_delegates_to_repo(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        character_id = uuid.uuid4()
        items = [build_inventory_read_dto(), build_inventory_read_dto()]
        paginated = PaginatedResult(items=items, total=2)
        inv_repo.get_by_character_paginated.return_value = paginated

        with patch(_PATCH_INV_REPO, return_value=inv_repo):
            result = await services.get_inventory_paginated(session, character_id, limit=20, offset=0)

        assert result.total == 2
        assert len(result.items) == 2


class TestGetInventoryItem:
    async def test_found(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        character_id = uuid.uuid4()
        item_template_id = uuid.uuid4()
        instance = _make_inventory_instance(character_id=character_id, item_template_id=item_template_id)
        inv_repo.get_by_character_and_item.return_value = instance

        with patch(_PATCH_INV_REPO, return_value=inv_repo):
            result = await services.get_inventory_item(session, character_id, item_template_id)

        assert result.character_id == character_id

    async def test_not_found(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        inv_repo.get_by_character_and_item.return_value = None

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            pytest.raises(NotFoundError, match="Item not found in inventory"),
        ):
            await services.get_inventory_item(session, uuid.uuid4(), uuid.uuid4())


class TestAddToInventory:
    async def test_stackable_new(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item = _make_item_template(stackable=True, max_stack=99)
        item_repo.get_by_id_or_raise.return_value = item
        inv_repo.get_by_character_and_item.return_value = None
        expected = build_inventory_read_dto(quantity=3)
        inv_repo.save.return_value = expected

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
        ):
            result = await services.add_to_inventory(session, uuid.uuid4(), item.id, quantity=3)

        assert result.quantity == 3

    async def test_stackable_existing(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item = _make_item_template(stackable=True, max_stack=99)
        item_repo.get_by_id_or_raise.return_value = item
        existing = _make_inventory_instance(quantity=5)
        inv_repo.get_by_character_and_item.return_value = existing
        expected = build_inventory_read_dto(quantity=8)
        inv_repo.save.return_value = expected

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
        ):
            result = await services.add_to_inventory(session, uuid.uuid4(), item.id, quantity=3)

        assert existing.quantity == 8
        assert result.quantity == 8

    async def test_exceeds_max_stack(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item = _make_item_template(stackable=True, max_stack=10)
        item_repo.get_by_id_or_raise.return_value = item
        existing = _make_inventory_instance(quantity=8)
        inv_repo.get_by_character_and_item.return_value = existing

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
            pytest.raises(AppValidationError, match="Exceeds max stack"),
        ):
            await services.add_to_inventory(session, uuid.uuid4(), item.id, quantity=5)

    async def test_non_stackable_new(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item = _make_item_template(stackable=False)
        item_repo.get_by_id_or_raise.return_value = item
        inv_repo.get_by_character_and_item.return_value = None
        expected = build_inventory_read_dto(quantity=1)
        inv_repo.save.return_value = expected

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
        ):
            result = await services.add_to_inventory(session, uuid.uuid4(), item.id, quantity=1)

        assert result.quantity == 1

    async def test_non_stackable_duplicate(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item = _make_item_template(stackable=False)
        item_repo.get_by_id_or_raise.return_value = item
        inv_repo.get_by_character_and_item.return_value = _make_inventory_instance(quantity=1)

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
            pytest.raises(ConflictError, match="Non-stackable item already in inventory"),
        ):
            await services.add_to_inventory(session, uuid.uuid4(), item.id, quantity=1)


class TestRemoveFromInventory:
    async def test_partial_remove(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        existing = _make_inventory_instance(quantity=5)
        inv_repo.get_by_character_and_item.return_value = existing

        with patch(_PATCH_INV_REPO, return_value=inv_repo):
            await services.remove_from_inventory(session, uuid.uuid4(), uuid.uuid4(), quantity=3)

        assert existing.quantity == 2
        inv_repo.delete.assert_not_awaited()

    async def test_full_delete(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        existing = _make_inventory_instance(quantity=3)
        inv_repo.get_by_character_and_item.return_value = existing

        with patch(_PATCH_INV_REPO, return_value=inv_repo):
            await services.remove_from_inventory(session, uuid.uuid4(), uuid.uuid4(), quantity=3)

        inv_repo.delete.assert_awaited_once_with(existing)

    async def test_insufficient_quantity(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        existing = _make_inventory_instance(quantity=2)
        inv_repo.get_by_character_and_item.return_value = existing

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            pytest.raises(AppValidationError, match="Insufficient quantity"),
        ):
            await services.remove_from_inventory(session, uuid.uuid4(), uuid.uuid4(), quantity=5)

    async def test_not_found(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        inv_repo.get_by_character_and_item.return_value = None

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            pytest.raises(NotFoundError, match="Item not found in inventory"),
        ):
            await services.remove_from_inventory(session, uuid.uuid4(), uuid.uuid4(), quantity=1)


class TestConsumeItemNoEffect:
    async def test_consume_item_no_effect(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item_template_id = uuid.uuid4()
        instance = _make_inventory_instance(quantity=1, item_template_id=item_template_id)
        inv_repo.get_by_character_and_item.return_value = instance
        item = _make_item_template(
            id=item_template_id,
            item_type=ItemType.CONSUMABLE,
            effect_type=EffectType.NONE,
        )
        item_repo.get_by_id_or_raise.return_value = item

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
            pytest.raises(AppValidationError, match="no effect"),
        ):
            await services.consume_item(session, uuid.uuid4(), item_template_id)


class TestAddStackableEdgeCases:
    async def test_add_stackable_no_max_stack(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item = _make_item_template(stackable=True, max_stack=None)
        item_repo.get_by_id_or_raise.return_value = item
        inv_repo.get_by_character_and_item.return_value = None
        expected = build_inventory_read_dto(quantity=50)
        inv_repo.save.return_value = expected

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
        ):
            result = await services.add_to_inventory(session, uuid.uuid4(), item.id, quantity=50)

        assert result.quantity == 50

    async def test_add_new_exceeds_max_stack(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item = _make_item_template(stackable=True, max_stack=10)
        item_repo.get_by_id_or_raise.return_value = item
        inv_repo.get_by_character_and_item.return_value = None

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
            pytest.raises(AppValidationError, match="Exceeds max stack"),
        ):
            await services.add_to_inventory(session, uuid.uuid4(), item.id, quantity=15)


class TestRemoveExactQuantity:
    async def test_remove_exact_quantity(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        existing = _make_inventory_instance(quantity=5)
        inv_repo.get_by_character_and_item.return_value = existing

        with patch(_PATCH_INV_REPO, return_value=inv_repo):
            await services.remove_from_inventory(session, uuid.uuid4(), uuid.uuid4(), quantity=5)

        inv_repo.delete.assert_awaited_once_with(existing)


class TestConsumeItem:
    async def test_success(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item_template_id = uuid.uuid4()
        instance = _make_inventory_instance(quantity=5, item_template_id=item_template_id)
        inv_repo.get_by_character_and_item.return_value = instance
        item = _make_item_template(
            id=item_template_id,
            item_type=ItemType.CONSUMABLE,
            effect_type=EffectType.HEAL_HP,
            effect_value=20,
        )
        item_repo.get_by_id_or_raise.return_value = item

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
        ):
            result = await services.consume_item(session, uuid.uuid4(), item_template_id)

        assert result.remaining_quantity == 4
        assert result.effect_type == EffectType.HEAL_HP
        assert result.effect_value == 20
        assert instance.quantity == 4

    async def test_last_quantity_deletes(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item_template_id = uuid.uuid4()
        instance = _make_inventory_instance(quantity=1, item_template_id=item_template_id)
        inv_repo.get_by_character_and_item.return_value = instance
        item = _make_item_template(
            id=item_template_id,
            item_type=ItemType.CONSUMABLE,
            effect_type=EffectType.HEAL_HP,
            effect_value=20,
        )
        item_repo.get_by_id_or_raise.return_value = item

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
        ):
            result = await services.consume_item(session, uuid.uuid4(), item_template_id)

        assert result.remaining_quantity == 0
        inv_repo.delete.assert_awaited_once_with(instance)

    async def test_not_consumable(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        item_repo = AsyncMock()
        item_template_id = uuid.uuid4()
        instance = _make_inventory_instance(quantity=1, item_template_id=item_template_id)
        inv_repo.get_by_character_and_item.return_value = instance
        item = _make_item_template(id=item_template_id, item_type=ItemType.EQUIPMENT)
        item_repo.get_by_id_or_raise.return_value = item

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            patch(_PATCH_ITEM_REPO, return_value=item_repo),
            pytest.raises(AppValidationError, match="Only consumable items"),
        ):
            await services.consume_item(session, uuid.uuid4(), item_template_id)

    async def test_not_in_inventory(self) -> None:
        session = AsyncMock()
        inv_repo = AsyncMock()
        inv_repo.get_by_character_and_item.return_value = None

        with (
            patch(_PATCH_INV_REPO, return_value=inv_repo),
            pytest.raises(NotFoundError, match="Item not found in inventory"),
        ):
            await services.consume_item(session, uuid.uuid4(), uuid.uuid4())
