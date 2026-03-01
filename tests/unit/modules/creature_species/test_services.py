import uuid
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.modules.creature_species import services
from src.modules.creature_species.dto import CreatureSpeciesUpdateDTO
from src.modules.creature_species.models import CreatureSpecies
from src.modules.creature_species.services import StatCalculator
from tests.factories.species import build_species_create_dto, build_species_read_dto


class TestStatCalculator:
    def test_calculate_stat(self) -> None:
        # base=80, iv=31, ev=252, level=50, modifier=1.1
        # floor(((2*80+31+63)*50/100+5)*1.1) = floor(132*1.1) = 145
        result = StatCalculator.calculate_stat(80, 31, 252, 50, 1.1)
        assert result == 145

    def test_calculate_stat_no_nature_boost(self) -> None:
        # floor(((2*80+31+63)*50/100+5)*1.0) = 132
        result = StatCalculator.calculate_stat(80, 31, 252, 50, 1.0)
        assert result == 132

    def test_calculate_max_hp(self) -> None:
        # floor((2*80+31+63)*50/100)+50+10 = 127+60 = 187
        result = StatCalculator.calculate_max_hp(80, 31, 252, 50)
        assert result == 187

    def test_get_nature_modifier_boost(self) -> None:
        assert StatCalculator.get_nature_modifier("adamant", "attack") == 1.1

    def test_get_nature_modifier_drop(self) -> None:
        assert StatCalculator.get_nature_modifier("adamant", "special_attack") == 0.9

    def test_get_nature_modifier_neutral(self) -> None:
        assert StatCalculator.get_nature_modifier("hardy", "attack") == 1.0

    def test_get_nature_modifier_hp_always_neutral(self) -> None:
        assert StatCalculator.get_nature_modifier("adamant", "hp") == 1.0
        assert StatCalculator.get_nature_modifier("modest", "hp") == 1.0


class TestCreatureSpeciesServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.species_repo = AsyncMock()

    async def test_create_validates_unique_slug(self) -> None:
        self.species_repo.get_by_slug.return_value = CreatureSpecies(slug="bulbasaur")
        data = build_species_create_dto()
        with (
            patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo),
            pytest.raises(ConflictError, match="slug"),
        ):
            await services.create_species(self.session, data)

    async def test_create_validates_unique_pokedex(self) -> None:
        self.species_repo.get_by_slug.return_value = None
        self.species_repo.get_by_pokedex_number.return_value = CreatureSpecies(pokedex_number=1)
        data = build_species_create_dto()
        with (
            patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo),
            pytest.raises(ConflictError, match="pokedex number"),
        ):
            await services.create_species(self.session, data)

    async def test_create_success(self) -> None:
        self.species_repo.get_by_slug.return_value = None
        self.species_repo.get_by_pokedex_number.return_value = None
        expected = build_species_read_dto()
        self.species_repo.save.return_value = expected

        data = build_species_create_dto()
        with patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo):
            result = await services.create_species(self.session, data)

        assert result == expected
        self.species_repo.save.assert_awaited_once_with(data)

    async def test_get_by_id_success(self) -> None:
        from datetime import UTC, datetime

        species_id = uuid.uuid4()
        species = CreatureSpecies(
            id=species_id,
            slug="bulbasaur",
            name="Bulbasaur",
            pokedex_number=1,
            description=None,
            base_hp=45,
            base_attack=49,
            base_defense=49,
            base_special_attack=65,
            base_special_defense=65,
            base_speed=45,
            base_experience_yield=64,
            ev_hp=0,
            ev_attack=0,
            ev_defense=0,
            ev_special_attack=1,
            ev_special_defense=0,
            ev_speed=0,
            primary_type="grass",
            secondary_type="poison",
            catch_rate=45,
            egg_groups=["monster", "grass"],
            gender_ratio=87,
            hatch_steps=5120,
            sprite_front=None,
            sprite_back=None,
            sprite_front_shiny=None,
            sprite_back_shiny=None,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        self.species_repo.get_by_id_or_raise.return_value = species

        with patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo):
            result = await services.get_species_by_id(self.session, species_id)

        assert result.slug == "bulbasaur"
        self.species_repo.get_by_id_or_raise.assert_awaited_once_with(species_id, "Species not found")

    async def test_get_by_id_not_found(self) -> None:
        self.species_repo.get_by_id_or_raise.side_effect = NotFoundError("Species not found")
        with (
            patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_species_by_id(self.session, uuid.uuid4())

    async def test_get_by_slug_not_found(self) -> None:
        self.species_repo.get_by_slug.return_value = None
        with (
            patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_species_by_slug(self.session, "nonexistent")

    async def test_get_paginated(self) -> None:
        from src.core.types.repositories import PaginatedResult

        items = [build_species_read_dto(slug="bulbasaur"), build_species_read_dto(slug="charmander")]
        paginated = PaginatedResult(items=items, total=2)
        self.species_repo.get_paginated.return_value = paginated

        with patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo):
            result = await services.get_species_paginated(self.session, limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2
        self.species_repo.get_paginated.assert_awaited_once_with(limit=10, offset=0)

    async def test_update_success(self) -> None:
        species = CreatureSpecies(id=uuid.uuid4(), slug="bulbasaur", name="Bulbasaur", base_hp=45)
        self.species_repo.get_by_id_or_raise.return_value = species
        updated = build_species_read_dto(name="Bulbasaur Updated", base_hp=50)
        self.species_repo.save.return_value = updated

        data = CreatureSpeciesUpdateDTO(name="Bulbasaur Updated", base_hp=50)
        with patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo):
            result = await services.update_species(self.session, species.id, data)

        assert result.name == "Bulbasaur Updated"
        assert result.base_hp == 50
        self.species_repo.save.assert_awaited_once()

    async def test_update_not_found(self) -> None:
        self.species_repo.get_by_id_or_raise.side_effect = NotFoundError("Species not found")
        data = CreatureSpeciesUpdateDTO(name="Updated")
        with (
            patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo),
            pytest.raises(NotFoundError),
        ):
            await services.update_species(self.session, uuid.uuid4(), data)

    async def test_delete_not_found(self) -> None:
        self.species_repo.get_by_id_or_raise.side_effect = NotFoundError("Species not found")
        with (
            patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo),
            pytest.raises(NotFoundError),
        ):
            await services.delete_species(self.session, uuid.uuid4())
