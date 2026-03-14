import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError as PydanticValidationError

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.items import services
from src.modules.items.dto import ItemTemplateUpdateDTO
from src.modules.items.models import ItemTemplate
from tests.factories.items import build_item_create_dto, build_item_read_dto


class TestItemServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.item_repo = AsyncMock()

    async def test_create_item_valid(self) -> None:
        self.item_repo.get_by_slug.return_value = None
        expected = build_item_read_dto()
        self.item_repo.save.return_value = expected

        data = build_item_create_dto()
        with patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo):
            result = await services.create_item(self.session, data)

        assert result == expected
        self.item_repo.save.assert_awaited_once_with(data)

    async def test_create_item_duplicate_slug(self) -> None:
        self.item_repo.get_by_slug.return_value = ItemTemplate(slug="potion")
        data = build_item_create_dto()
        with (
            patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo),
            pytest.raises(ConflictError, match="slug"),
        ):
            await services.create_item(self.session, data)

    async def test_create_item_negative_price(self) -> None:

        with pytest.raises(PydanticValidationError):
            build_item_create_dto(base_buy_price=-1)

    async def test_create_item_max_stack_zero(self) -> None:
        data = build_item_create_dto(max_stack=0)
        with pytest.raises(ValidationError, match="max_stack"):
            await services.create_item(self.session, data)

    async def test_create_item_invalid_slug_pattern(self) -> None:

        with pytest.raises(PydanticValidationError):
            build_item_create_dto(slug="Invalid_Slug!")

    async def test_update_item_partial(self) -> None:
        item = ItemTemplate(
            id=uuid.uuid4(),
            slug="potion",
            name="Potion",
            base_buy_price=300,
            base_sell_price=150,
            max_stack=99,
        )
        self.item_repo.get_by_id_or_raise.return_value = item
        updated = build_item_read_dto(name="Super Potion", base_buy_price=700)
        self.item_repo.save.return_value = updated

        data = ItemTemplateUpdateDTO(name="Super Potion", base_buy_price=700)
        with patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo):
            result = await services.update_item(self.session, item.id, data)

        assert result.name == "Super Potion"
        assert result.base_buy_price == 700
        self.item_repo.save.assert_awaited_once()

    async def test_get_item_not_found(self) -> None:
        self.item_repo.get_by_id_or_raise.side_effect = NotFoundError("Item not found")
        with (
            patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_item_by_id(self.session, uuid.uuid4())

    async def test_get_by_slug(self) -> None:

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

        with patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo):
            result = await services.get_item_by_slug(self.session, "potion")

        assert result.slug == "potion"
        self.item_repo.get_by_slug.assert_awaited_once_with("potion")

    async def test_get_paginated(self) -> None:

        items = [build_item_read_dto(slug="potion"), build_item_read_dto(slug="antidote")]
        paginated = PaginatedResult(items=items, total=2)
        self.item_repo.get_paginated.return_value = paginated

        with patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo):
            result = await services.get_items_paginated(self.session, limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2
        self.item_repo.get_paginated.assert_awaited_once_with(limit=10, offset=0)

    async def test_get_by_slug_not_found(self) -> None:
        self.item_repo.get_by_slug.return_value = None

        with (
            patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo),
            pytest.raises(NotFoundError, match="slug"),
        ):
            await services.get_item_by_slug(self.session, "nonexistent")

    async def test_delete_success(self) -> None:
        item = ItemTemplate(id=uuid.uuid4(), slug="potion")
        self.item_repo.get_by_id_or_raise.return_value = item

        with patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo):
            await services.delete_item(self.session, item.id)

        self.item_repo.delete.assert_awaited_once_with(item)

    async def test_update_max_stack_to_zero(self) -> None:
        item = ItemTemplate(id=uuid.uuid4(), slug="potion", name="Potion", max_stack=99)
        self.item_repo.get_by_id_or_raise.return_value = item

        data = ItemTemplateUpdateDTO(max_stack=0)
        with (
            patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo),
            pytest.raises(ValidationError, match="max_stack"),
        ):
            await services.update_item(self.session, item.id, data)

    async def test_delete_not_found(self) -> None:
        self.item_repo.get_by_id_or_raise.side_effect = NotFoundError("Item not found")
        with (
            patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo),
            pytest.raises(NotFoundError),
        ):
            await services.delete_item(self.session, uuid.uuid4())

    async def test_get_item_by_id_success(self) -> None:
        item = AsyncMock()
        item.id = uuid.uuid4()
        self.item_repo.get_by_id_or_raise.return_value = item
        with (
            patch("src.modules.items.services.ItemTemplateRepository", return_value=self.item_repo),
            patch("src.modules.items.services.ItemTemplateReadDTO") as mock_dto,
        ):
            mock_dto.model_validate.return_value = AsyncMock()
            result = await services.get_item_by_id(self.session, item.id)
        assert result is mock_dto.model_validate.return_value
