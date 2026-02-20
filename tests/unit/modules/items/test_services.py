import uuid
from unittest.mock import AsyncMock

import pytest

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.items.dto import ItemTemplateUpdateDTO
from src.modules.items.models import ItemTemplate
from src.modules.items.services import ItemTemplateService
from tests.factories.items import build_item_create_dto, build_item_read_dto


class TestItemTemplateService:
    def setup_method(self) -> None:
        self.item_repo = AsyncMock()
        self.service = ItemTemplateService(item_repo=self.item_repo)

    async def test_create_item_valid(self) -> None:
        self.item_repo.get_by_slug.return_value = None
        expected = build_item_read_dto()
        self.item_repo.save.return_value = expected

        data = build_item_create_dto()
        result = await self.service.create(data)

        assert result == expected
        self.item_repo.save.assert_awaited_once_with(data)

    async def test_create_item_duplicate_slug(self) -> None:
        self.item_repo.get_by_slug.return_value = ItemTemplate(slug="potion")
        data = build_item_create_dto()
        with pytest.raises(ConflictError, match="slug"):
            await self.service.create(data)

    async def test_create_item_negative_price(self) -> None:
        data = build_item_create_dto()
        data.model_config["validate_assignment"] = False
        object.__setattr__(data, "base_buy_price", -1)
        with pytest.raises(ValidationError, match="non-negative"):
            await self.service.create(data)

    async def test_create_item_max_stack_zero(self) -> None:
        data = build_item_create_dto(max_stack=0)
        with pytest.raises(ValidationError, match="max_stack"):
            await self.service.create(data)

    async def test_create_item_invalid_slug_pattern(self) -> None:
        data = build_item_create_dto(slug="Invalid_Slug!")
        with pytest.raises(ValidationError, match="slug"):
            await self.service.create(data)

    async def test_update_item_partial(self) -> None:
        item = ItemTemplate(
            id=uuid.uuid4(),
            slug="potion",
            name="Potion",
            base_buy_price=300,
            base_sell_price=150,
            max_stack=99,
        )
        self.item_repo.get_by_id.return_value = item
        updated = build_item_read_dto(name="Super Potion", base_buy_price=700)
        self.item_repo.save.return_value = updated

        data = ItemTemplateUpdateDTO(name="Super Potion", base_buy_price=700)
        result = await self.service.update(item.id, data)

        assert result.name == "Super Potion"
        assert result.base_buy_price == 700
        self.item_repo.save.assert_awaited_once()

    async def test_get_item_not_found(self) -> None:
        self.item_repo.get_by_id.return_value = None
        with pytest.raises(NotFoundError):
            await self.service.get_by_id(uuid.uuid4())

    async def test_get_by_slug(self) -> None:
        from datetime import UTC, datetime

        item = ItemTemplate(
            id=uuid.uuid4(),
            slug="potion",
            name="Potion",
            description="Restores 20 HP",
            item_type="consumable",
            stackable=True,
            max_stack=99,
            base_buy_price=300,
            base_sell_price=150,
            effect_type="heal_hp",
            effect_value=20,
            is_tradeable=True,
            item_metadata=None,
            external_asset_type=None,
            external_asset_id=None,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        self.item_repo.get_by_slug.return_value = item

        result = await self.service.get_by_slug("potion")

        assert result.slug == "potion"
        self.item_repo.get_by_slug.assert_awaited_once_with("potion")

    async def test_get_paginated(self) -> None:
        from src.core.types.repositories import PaginatedResult

        items = [build_item_read_dto(slug="potion"), build_item_read_dto(slug="antidote")]
        paginated = PaginatedResult(items=items, total=2)
        self.item_repo.get_paginated.return_value = paginated

        result = await self.service.get_paginated(limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2
        self.item_repo.get_paginated.assert_awaited_once_with(limit=10, offset=0)

    async def test_delete_not_found(self) -> None:
        self.item_repo.get_by_id.return_value = None
        with pytest.raises(NotFoundError):
            await self.service.delete(uuid.uuid4())
