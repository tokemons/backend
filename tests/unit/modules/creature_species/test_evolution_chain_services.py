import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import NotFoundError
from src.modules.creature_species import services
from src.modules.creature_species.models import CreatureSpecies
from src.modules.evolution.models import EvolutionTrigger


def _make_species(
    species_id: uuid.UUID | None = None,
    slug: str = "bulbasaur",
    name: str = "Bulbasaur",
    pokedex_number: int = 1,
) -> CreatureSpecies:
    return CreatureSpecies(
        id=species_id or uuid.uuid4(),
        slug=slug,
        name=name,
        pokedex_number=pokedex_number,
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


def _make_trigger(
    from_id: uuid.UUID,
    to_id: uuid.UUID,
    trigger_type: str = "level",
    trigger_value: int | None = 16,
) -> EvolutionTrigger:
    return EvolutionTrigger(
        id=uuid.uuid4(),
        from_species_id=from_id,
        to_species_id=to_id,
        trigger_type=trigger_type,
        trigger_value=trigger_value,
        trigger_item_slug=None,
        time_period=None,
        created_at=datetime.now(tz=UTC),
        updated_at=datetime.now(tz=UTC),
    )


class TestGetEvolutionChain:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.species_repo = AsyncMock()
        self.trigger_repo = AsyncMock()

    async def test_species_not_found(self) -> None:
        self.species_repo.get_by_id_or_raise.side_effect = NotFoundError("Species not found")
        with (
            patch(
                "src.modules.creature_species.services.CreatureSpeciesRepository",
                return_value=self.species_repo,
            ),
            patch(
                "src.modules.evolution.repositories.EvolutionTriggerRepository",
                return_value=self.trigger_repo,
            ),
            pytest.raises(NotFoundError),
        ):
            await services.get_evolution_chain(self.session, uuid.uuid4())

    async def test_single_species_no_evolutions(self) -> None:
        species_id = uuid.uuid4()
        species = _make_species(species_id=species_id, slug="ditto", name="Ditto", pokedex_number=132)

        self.species_repo.get_by_id_or_raise.return_value = species
        self.trigger_repo.get_triggers_to_species.return_value = []
        self.trigger_repo.get_triggers_by_species_ids.return_value = []
        self.species_repo.get_by_ids.return_value = [species]

        with (
            patch(
                "src.modules.creature_species.services.CreatureSpeciesRepository",
                return_value=self.species_repo,
            ),
            patch(
                "src.modules.evolution.repositories.EvolutionTriggerRepository",
                return_value=self.trigger_repo,
            ),
        ):
            result = await services.get_evolution_chain(self.session, species_id)

        assert result.root.species_id == species_id
        assert result.root.is_queried is True
        assert result.root.trigger is None
        assert result.root.evolutions == []
        assert result.root.slug == "ditto"

    async def test_linear_chain_queried_from_base(self) -> None:
        bulba_id = uuid.uuid4()
        ivy_id = uuid.uuid4()
        venu_id = uuid.uuid4()

        bulba = _make_species(species_id=bulba_id, slug="bulbasaur", name="Bulbasaur", pokedex_number=1)
        ivy = _make_species(species_id=ivy_id, slug="ivysaur", name="Ivysaur", pokedex_number=2)
        venu = _make_species(species_id=venu_id, slug="venusaur", name="Venusaur", pokedex_number=3)

        trigger_1 = _make_trigger(bulba_id, ivy_id, trigger_value=16)
        trigger_2 = _make_trigger(ivy_id, venu_id, trigger_value=32)

        self.species_repo.get_by_id_or_raise.return_value = bulba
        self.trigger_repo.get_triggers_to_species.return_value = []
        self.trigger_repo.get_triggers_by_species_ids.side_effect = [
            [trigger_1],
            [trigger_2],
            [],
        ]
        self.species_repo.get_by_ids.return_value = [bulba, ivy, venu]

        with (
            patch(
                "src.modules.creature_species.services.CreatureSpeciesRepository",
                return_value=self.species_repo,
            ),
            patch(
                "src.modules.evolution.repositories.EvolutionTriggerRepository",
                return_value=self.trigger_repo,
            ),
        ):
            result = await services.get_evolution_chain(self.session, bulba_id)

        assert result.root.slug == "bulbasaur"
        assert result.root.is_queried is True
        assert len(result.root.evolutions) == 1
        assert result.root.evolutions[0].slug == "ivysaur"
        assert result.root.evolutions[0].trigger is not None
        assert result.root.evolutions[0].trigger.trigger_value == 16
        assert len(result.root.evolutions[0].evolutions) == 1
        assert result.root.evolutions[0].evolutions[0].slug == "venusaur"
        assert result.root.evolutions[0].evolutions[0].trigger is not None
        assert result.root.evolutions[0].evolutions[0].trigger.trigger_value == 32
        assert result.root.evolutions[0].evolutions[0].evolutions == []

    async def test_linear_chain_queried_from_middle(self) -> None:
        bulba_id = uuid.uuid4()
        ivy_id = uuid.uuid4()
        venu_id = uuid.uuid4()

        bulba = _make_species(species_id=bulba_id, slug="bulbasaur", name="Bulbasaur", pokedex_number=1)
        ivy = _make_species(species_id=ivy_id, slug="ivysaur", name="Ivysaur", pokedex_number=2)
        venu = _make_species(species_id=venu_id, slug="venusaur", name="Venusaur", pokedex_number=3)

        trigger_1 = _make_trigger(bulba_id, ivy_id, trigger_value=16)
        trigger_2 = _make_trigger(ivy_id, venu_id, trigger_value=32)

        # Queried from Ivysaur (middle)
        self.species_repo.get_by_id_or_raise.return_value = ivy

        # Walk back: ivy -> bulba (one predecessor), then bulba -> none
        self.trigger_repo.get_triggers_to_species.side_effect = [
            [_make_trigger(bulba_id, ivy_id)],
            [],
        ]

        # BFS forward from bulba
        self.trigger_repo.get_triggers_by_species_ids.side_effect = [
            [trigger_1],
            [trigger_2],
            [],
        ]
        self.species_repo.get_by_ids.return_value = [bulba, ivy, venu]

        with (
            patch(
                "src.modules.creature_species.services.CreatureSpeciesRepository",
                return_value=self.species_repo,
            ),
            patch(
                "src.modules.evolution.repositories.EvolutionTriggerRepository",
                return_value=self.trigger_repo,
            ),
        ):
            result = await services.get_evolution_chain(self.session, ivy_id)

        assert result.root.slug == "bulbasaur"
        assert result.root.is_queried is False
        assert result.root.evolutions[0].slug == "ivysaur"
        assert result.root.evolutions[0].is_queried is True
        assert result.root.evolutions[0].evolutions[0].slug == "venusaur"
        assert result.root.evolutions[0].evolutions[0].is_queried is False

    async def test_branching_chain_eevee_pattern(self) -> None:
        eevee_id = uuid.uuid4()
        vaporeon_id = uuid.uuid4()
        jolteon_id = uuid.uuid4()
        flareon_id = uuid.uuid4()

        eevee = _make_species(species_id=eevee_id, slug="eevee", name="Eevee", pokedex_number=133)
        vaporeon = _make_species(species_id=vaporeon_id, slug="vaporeon", name="Vaporeon", pokedex_number=134)
        jolteon = _make_species(species_id=jolteon_id, slug="jolteon", name="Jolteon", pokedex_number=135)
        flareon = _make_species(species_id=flareon_id, slug="flareon", name="Flareon", pokedex_number=136)

        trigger_vap = _make_trigger(eevee_id, vaporeon_id, trigger_type="item")
        trigger_jol = _make_trigger(eevee_id, jolteon_id, trigger_type="item")
        trigger_fla = _make_trigger(eevee_id, flareon_id, trigger_type="item")

        self.species_repo.get_by_id_or_raise.return_value = eevee
        self.trigger_repo.get_triggers_to_species.return_value = []
        self.trigger_repo.get_triggers_by_species_ids.side_effect = [
            [trigger_vap, trigger_jol, trigger_fla],
            [],
        ]
        self.species_repo.get_by_ids.return_value = [eevee, vaporeon, jolteon, flareon]

        with (
            patch(
                "src.modules.creature_species.services.CreatureSpeciesRepository",
                return_value=self.species_repo,
            ),
            patch(
                "src.modules.evolution.repositories.EvolutionTriggerRepository",
                return_value=self.trigger_repo,
            ),
        ):
            result = await services.get_evolution_chain(self.session, eevee_id)

        assert result.root.slug == "eevee"
        assert result.root.is_queried is True
        assert len(result.root.evolutions) == 3
        evo_slugs = {e.slug for e in result.root.evolutions}
        assert evo_slugs == {"vaporeon", "jolteon", "flareon"}
        for evo in result.root.evolutions:
            assert evo.trigger is not None
            assert evo.trigger.trigger_type == "item"
            assert evo.evolutions == []

    async def test_trigger_info_correctly_mapped(self) -> None:
        base_id = uuid.uuid4()
        evo_id = uuid.uuid4()

        base = _make_species(species_id=base_id, slug="base", name="Base", pokedex_number=1)
        evo = _make_species(species_id=evo_id, slug="evo", name="Evo", pokedex_number=2)

        trigger = EvolutionTrigger(
            id=uuid.uuid4(),
            from_species_id=base_id,
            to_species_id=evo_id,
            trigger_type="item",
            trigger_value=None,
            trigger_item_slug="thunder-stone",
            time_period=None,
            created_at=datetime.now(tz=UTC),
            updated_at=datetime.now(tz=UTC),
        )

        self.species_repo.get_by_id_or_raise.return_value = base
        self.trigger_repo.get_triggers_to_species.return_value = []
        self.trigger_repo.get_triggers_by_species_ids.side_effect = [
            [trigger],
            [],
        ]
        self.species_repo.get_by_ids.return_value = [base, evo]

        with (
            patch(
                "src.modules.creature_species.services.CreatureSpeciesRepository",
                return_value=self.species_repo,
            ),
            patch(
                "src.modules.evolution.repositories.EvolutionTriggerRepository",
                return_value=self.trigger_repo,
            ),
        ):
            result = await services.get_evolution_chain(self.session, base_id)

        evo_node = result.root.evolutions[0]
        assert evo_node.trigger is not None
        assert evo_node.trigger.trigger_type == "item"
        assert evo_node.trigger.trigger_value is None
        assert evo_node.trigger.trigger_item_slug == "thunder-stone"
        assert evo_node.trigger.time_period is None
