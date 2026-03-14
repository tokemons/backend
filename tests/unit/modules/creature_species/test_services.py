import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.types.repositories import PaginatedResult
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

    def test_get_nature_modifier_unknown_nature_returns_neutral(self) -> None:
        """Line 71: unknown nature not in NATURE_MODIFIERS returns 1.0."""
        assert StatCalculator.get_nature_modifier("nonexistent_nature", "attack") == 1.0
        assert StatCalculator.get_nature_modifier("nonexistent_nature", "speed") == 1.0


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

    async def test_create_validates_unique_tokedex(self) -> None:
        self.species_repo.get_by_slug.return_value = None
        self.species_repo.get_by_tokedex_number.return_value = CreatureSpecies(tokedex_number=1)
        data = build_species_create_dto()
        with (
            patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo),
            pytest.raises(ConflictError, match="tokedex number"),
        ):
            await services.create_species(self.session, data)

    async def test_create_success(self) -> None:
        self.species_repo.get_by_slug.return_value = None
        self.species_repo.get_by_tokedex_number.return_value = None
        expected = build_species_read_dto()
        self.species_repo.save.return_value = expected

        data = build_species_create_dto()
        with patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo):
            result = await services.create_species(self.session, data)

        assert result == expected
        self.species_repo.save.assert_awaited_once_with(data)

    async def test_get_by_id_success(self) -> None:

        species_id = uuid.uuid4()
        species = CreatureSpecies(
            id=species_id,
            slug="bulbasaur",
            name="Bulbasaur",
            tokedex_number=1,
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

    async def test_get_by_slug_success(self) -> None:
        """Line 110: get_species_by_slug success path."""
        species = CreatureSpecies(
            id=uuid.uuid4(),
            slug="charmander",
            name="Charmander",
            tokedex_number=4,
            description=None,
            base_hp=39,
            base_attack=52,
            base_defense=43,
            base_special_attack=60,
            base_special_defense=50,
            base_speed=65,
            base_experience_yield=62,
            ev_hp=0,
            ev_attack=0,
            ev_defense=0,
            ev_special_attack=0,
            ev_special_defense=0,
            ev_speed=1,
            primary_type="fire",
            secondary_type=None,
            catch_rate=45,
            egg_groups=["monster"],
            gender_ratio=87,
            hatch_steps=5120,
            sprite_front=None,
            sprite_back=None,
            sprite_front_shiny=None,
            sprite_back_shiny=None,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )
        self.species_repo.get_by_slug.return_value = species
        with patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo):
            result = await services.get_species_by_slug(self.session, "charmander")
        assert result.slug == "charmander"
        assert result.name == "Charmander"

    async def test_get_by_slug_not_found(self) -> None:
        self.species_repo.get_by_slug.return_value = None
        with (
            patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_species_by_slug(self.session, "nonexistent")

    async def test_get_paginated(self) -> None:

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

    async def test_delete_success(self) -> None:
        """Line 136: delete_species success path."""
        species = CreatureSpecies(id=uuid.uuid4(), slug="bulbasaur")
        self.species_repo.get_by_id_or_raise.return_value = species

        with patch("src.modules.creature_species.services.CreatureSpeciesRepository", return_value=self.species_repo):
            await services.delete_species(self.session, species.id)

        self.species_repo.delete.assert_awaited_once_with(species)


# ── Evolution Chain Edge Cases ──────────────────────────


def _make_species_mock(sid: uuid.UUID, name: str, slug: str, tokedex_number: int = 1) -> MagicMock:
    """Lightweight mock of a CreatureSpecies model instance."""
    m = MagicMock()
    m.id = sid
    m.name = name
    m.slug = slug
    m.tokedex_number = tokedex_number
    m.sprite_front = None
    return m


_PATCH_SPECIES = "src.modules.creature_species.services.CreatureSpeciesRepository"
_PATCH_EVO_TRIGGER = "src.modules.evolution.repositories.EvolutionTriggerRepository"


def _patch_evo_trigger_repo(trigger_repo: AsyncMock) -> object:
    """Patch EvolutionTriggerRepository at source so local import picks it up."""
    return patch(_PATCH_EVO_TRIGGER, return_value=trigger_repo)


class TestEvolutionChainNoChain:
    """Species with no evolution triggers at all returns a single-node chain."""

    async def test_no_chain_returns_single_node(self) -> None:
        session = AsyncMock()
        sid = uuid.uuid4()
        species = _make_species_mock(sid, "Eevee", "eevee")

        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.return_value = species
        species_repo.get_by_ids.return_value = [species]

        trigger_repo = AsyncMock()
        trigger_repo.get_triggers_to_species.return_value = []
        trigger_repo.get_triggers_by_species_ids.return_value = []

        with (
            patch(_PATCH_SPECIES, return_value=species_repo),
            patch(_PATCH_EVO_TRIGGER, return_value=trigger_repo),
        ):
            from src.modules.creature_species.services import get_evolution_chain

            result = await get_evolution_chain(session, sid)

        assert result.root.species_id == sid
        assert result.root.is_queried is True
        assert result.root.trigger is None
        assert result.root.evolutions == []


class TestEvolutionChainMultiStage:
    """Multi-stage evolution chain: base -> stage1 -> stage2."""

    async def test_multi_stage_chain(self) -> None:
        session = AsyncMock()

        base_id = uuid.uuid4()
        stage1_id = uuid.uuid4()
        stage2_id = uuid.uuid4()

        base = _make_species_mock(base_id, "Charmander", "charmander", 4)
        stage1 = _make_species_mock(stage1_id, "Charmeleon", "charmeleon", 5)
        stage2 = _make_species_mock(stage2_id, "Charizard", "charizard", 6)

        trigger1 = MagicMock()
        trigger1.from_species_id = base_id
        trigger1.to_species_id = stage1_id
        trigger1.trigger_type = "level"
        trigger1.trigger_value = 16
        trigger1.trigger_item_slug = None
        trigger1.time_period = None

        trigger2 = MagicMock()
        trigger2.from_species_id = stage1_id
        trigger2.to_species_id = stage2_id
        trigger2.trigger_type = "level"
        trigger2.trigger_value = 36
        trigger2.trigger_item_slug = None
        trigger2.time_period = None

        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.return_value = stage1  # queried species is stage1
        species_repo.get_by_ids.return_value = [base, stage1, stage2]

        trigger_repo = AsyncMock()
        # Walking back from stage1 finds base
        trigger_repo.get_triggers_to_species.side_effect = [
            [trigger1],  # predecessors of stage1 -> from base
            [],  # predecessors of base -> none
        ]
        # BFS forward from base
        trigger_repo.get_triggers_by_species_ids.side_effect = [
            [trigger1],  # from {base} -> stage1
            [trigger2],  # from {stage1} -> stage2
            [],  # from {stage2} -> none
        ]

        with (
            patch(_PATCH_SPECIES, return_value=species_repo),
            patch(_PATCH_EVO_TRIGGER, return_value=trigger_repo),
        ):
            from src.modules.creature_species.services import get_evolution_chain

            result = await get_evolution_chain(session, stage1_id)

        # Root should be base (Charmander)
        assert result.root.name == "Charmander"
        assert result.root.is_queried is False
        assert result.root.trigger is None

        # Stage1 (Charmeleon) is the queried species
        assert len(result.root.evolutions) == 1
        evo1 = result.root.evolutions[0]
        assert evo1.name == "Charmeleon"
        assert evo1.is_queried is True
        assert evo1.trigger is not None
        assert evo1.trigger.trigger_type == "level"

        assert len(evo1.evolutions) == 1
        evo2 = evo1.evolutions[0]
        assert evo2.name == "Charizard"
        assert evo2.is_queried is False
        assert evo2.evolutions == []
