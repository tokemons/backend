import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.types.repositories import PaginatedResult
from src.modules.creature_species import services
from src.modules.creature_species.dto import AbilityUpdateDTO
from src.modules.creature_species.models import Ability
from tests.factories.abilities import build_ability_create_dto, build_ability_read_dto

_PATCH_ABILITY = "src.modules.creature_species.services.AbilityRepository"


class TestAbilityServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.ability_repo = AsyncMock()

    async def test_create_ability_unique_slug(self) -> None:
        self.ability_repo.get_by_slug.return_value = Ability(slug="overgrow")
        data = build_ability_create_dto()
        with (
            patch(_PATCH_ABILITY, return_value=self.ability_repo),
            pytest.raises(ConflictError, match="slug"),
        ):
            await services.create_ability(self.session, data)

    async def test_create_ability_success(self) -> None:
        self.ability_repo.get_by_slug.return_value = None
        expected = build_ability_read_dto()
        self.ability_repo.save.return_value = expected

        data = build_ability_create_dto()
        with patch(_PATCH_ABILITY, return_value=self.ability_repo):
            result = await services.create_ability(self.session, data)

        assert result == expected
        self.ability_repo.save.assert_awaited_once_with(data)

    async def test_get_ability_by_id_success(self) -> None:
        """Line 207: get_ability_by_id success path."""
        now = datetime.now(tz=UTC)
        ability = Ability(
            id=uuid.uuid4(),
            slug="overgrow",
            name="Overgrow",
            description="Powers up Grass-type moves when HP is low.",
            effect_type="low_hp_type_boost",
            effect_value=50,
            effect_metadata=None,
            is_hidden=False,
            created_at=now,
            updated_at=now,
        )
        self.ability_repo.get_by_id_or_raise.return_value = ability
        with patch(_PATCH_ABILITY, return_value=self.ability_repo):
            result = await services.get_ability_by_id(self.session, ability.id)
        assert result.slug == "overgrow"
        assert result.name == "Overgrow"

    async def test_get_ability_by_id_not_found(self) -> None:
        self.ability_repo.get_by_id_or_raise.side_effect = NotFoundError("Ability not found")
        with (
            patch(_PATCH_ABILITY, return_value=self.ability_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_ability_by_id(self.session, uuid.uuid4())

    async def test_get_ability_by_slug(self) -> None:
        now = datetime.now(tz=UTC)
        ability = Ability(
            id=uuid.uuid4(),
            slug="overgrow",
            name="Overgrow",
            description="Powers up Grass-type moves when the Tokemon's HP is low.",
            effect_type="low_hp_type_boost",
            effect_value=50,
            effect_metadata=None,
            is_hidden=False,
            created_at=now,
            updated_at=now,
        )
        self.ability_repo.get_by_slug.return_value = ability
        with patch(_PATCH_ABILITY, return_value=self.ability_repo):
            result = await services.get_ability_by_slug(self.session, "overgrow")
        assert result.slug == "overgrow"

    async def test_get_ability_by_slug_not_found(self) -> None:
        self.ability_repo.get_by_slug.return_value = None
        with (
            patch(_PATCH_ABILITY, return_value=self.ability_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_ability_by_slug(self.session, "nonexistent")

    async def test_get_abilities_paginated(self) -> None:
        items = [build_ability_read_dto(slug="overgrow"), build_ability_read_dto(slug="blaze")]
        paginated = PaginatedResult(items=items, total=2)
        self.ability_repo.get_paginated.return_value = paginated

        with patch(_PATCH_ABILITY, return_value=self.ability_repo):
            result = await services.get_abilities_paginated(self.session, limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2

    async def test_update_ability(self) -> None:
        ability = Ability(id=uuid.uuid4(), slug="overgrow", name="Overgrow")
        self.ability_repo.get_by_id_or_raise.return_value = ability
        updated = build_ability_read_dto(name="Overgrow Updated")
        self.ability_repo.save.return_value = updated

        data = AbilityUpdateDTO(name="Overgrow Updated")
        with patch(_PATCH_ABILITY, return_value=self.ability_repo):
            result = await services.update_ability(self.session, ability.id, data)

        assert result.name == "Overgrow Updated"

    async def test_delete_ability(self) -> None:
        ability = Ability(id=uuid.uuid4(), slug="overgrow")
        self.ability_repo.get_by_id_or_raise.return_value = ability

        with patch(_PATCH_ABILITY, return_value=self.ability_repo):
            await services.delete_ability(self.session, ability.id)

        self.ability_repo.delete.assert_awaited_once_with(ability)
