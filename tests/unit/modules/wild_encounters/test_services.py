import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.constants import TimePeriod
from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.wild_encounters.dto import WildSpawnZoneCreateDTO, WildSpawnZoneUpdateDTO
from src.modules.wild_encounters.services import encounter_services, species_services, zone_services
from tests.factories.wild_encounters import (
    build_add_species_dto,
    build_creature_instance_read_dto,
    build_species_read_dto,
    build_zone_list_dto,
    build_zone_read_dto,
)

_PATCH_ZONE_REPO = "src.modules.wild_encounters.services.zone_services.WildSpawnZoneRepository"
_PATCH_MAP_REPO = "src.modules.wild_encounters.services.zone_services.MapRepository"
_PATCH_SPECIES_REPO = "src.modules.wild_encounters.services.species_services.WildSpawnSpeciesRepository"
_PATCH_ZONE_REPO_SP = "src.modules.wild_encounters.services.species_services.WildSpawnZoneRepository"
_PATCH_CS_REPO_SP = "src.modules.wild_encounters.services.species_services.CreatureSpeciesRepository"
_PATCH_CHAR_REPO = "src.modules.wild_encounters.services.encounter_services.PlayerCharacterRepository"
_PATCH_ZONE_REPO_ENC = "src.modules.wild_encounters.services.encounter_services.WildSpawnZoneRepository"
_PATCH_CS_REPO_ENC = "src.modules.wild_encounters.services.encounter_services.CreatureSpeciesRepository"
_PATCH_INSTANCE_REPO = "src.modules.wild_encounters.services.encounter_services.WildCreatureInstanceRepository"
_PATCH_TIME_PERIOD = "src.modules.wild_encounters.services.encounter_services.get_current_time_period"
_PATCH_RANDOM = "src.modules.wild_encounters.services.encounter_services.random"


def _make_map(**kwargs: object) -> AsyncMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "width": 100,
        "height": 100,
    }
    defaults.update(kwargs)
    mock = AsyncMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_zone(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "map_id": uuid.uuid4(),
        "name": "Test Zone",
        "x": 5,
        "y": 5,
        "width": 3,
        "height": 3,
        "encounter_chance": 50,
        "min_level": 1,
        "max_level": 10,
        "is_active": True,
        "species": [],
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_spawn_species(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "spawn_zone_id": uuid.uuid4(),
        "species_id": uuid.uuid4(),
        "weight": 100,
        "min_level_override": None,
        "max_level_override": None,
        "spawn_time_periods": [],
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_creature_species(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "base_hp": 45,
        "base_attack": 49,
        "base_defense": 49,
        "base_special_attack": 65,
        "base_special_defense": 65,
        "base_speed": 45,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_character(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "current_map_id": uuid.uuid4(),
        "x": 6,
        "y": 6,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# ── Zone Services ────────────────────────────────────────


class TestCreateSpawnZone:
    async def test_success(self) -> None:
        session = AsyncMock()
        map_mock = _make_map(width=100, height=100)
        map_repo = AsyncMock()
        map_repo.get_by_id.return_value = map_mock
        zone_repo = AsyncMock()
        expected = build_zone_read_dto()
        zone_repo.save.return_value = expected

        data = WildSpawnZoneCreateDTO(
            map_id=map_mock.id,
            name="Zone A",
            x=5,
            y=5,
            width=3,
            height=3,
            encounter_chance=50,
            min_level=1,
            max_level=10,
        )

        with (
            patch(_PATCH_MAP_REPO, return_value=map_repo),
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
        ):
            result = await zone_services.create_spawn_zone(session, data)

        assert result == expected

    async def test_map_not_found(self) -> None:
        session = AsyncMock()
        map_repo = AsyncMock()
        map_repo.get_by_id.return_value = None

        data = WildSpawnZoneCreateDTO(
            map_id=uuid.uuid4(),
            x=0,
            y=0,
            width=1,
            height=1,
        )

        with (
            patch(_PATCH_MAP_REPO, return_value=map_repo),
            pytest.raises(NotFoundError, match="Map not found"),
        ):
            await zone_services.create_spawn_zone(session, data)

    async def test_out_of_bounds(self) -> None:
        session = AsyncMock()
        map_mock = _make_map(width=10, height=10)
        map_repo = AsyncMock()
        map_repo.get_by_id.return_value = map_mock

        data = WildSpawnZoneCreateDTO(
            map_id=map_mock.id,
            x=15,
            y=15,
            width=1,
            height=1,
        )

        with (
            patch(_PATCH_MAP_REPO, return_value=map_repo),
            pytest.raises(AppValidationError, match="out of map bounds"),
        ):
            await zone_services.create_spawn_zone(session, data)

    async def test_extends_beyond_bounds(self) -> None:
        session = AsyncMock()
        map_mock = _make_map(width=10, height=10)
        map_repo = AsyncMock()
        map_repo.get_by_id.return_value = map_mock

        data = WildSpawnZoneCreateDTO(
            map_id=map_mock.id,
            x=8,
            y=8,
            width=5,
            height=5,
        )

        with (
            patch(_PATCH_MAP_REPO, return_value=map_repo),
            pytest.raises(AppValidationError, match="extends beyond map bounds"),
        ):
            await zone_services.create_spawn_zone(session, data)

    async def test_invalid_level_range(self) -> None:
        session = AsyncMock()

        data = WildSpawnZoneCreateDTO(
            map_id=uuid.uuid4(),
            x=0,
            y=0,
            width=1,
            height=1,
            min_level=10,
            max_level=5,
        )

        with pytest.raises(AppValidationError, match="max_level must be >= min_level"):
            await zone_services.create_spawn_zone(session, data)


class TestListSpawnZones:
    async def test_delegates_to_repo(self) -> None:
        session = AsyncMock()
        zone_repo = AsyncMock()
        map_id = uuid.uuid4()
        items = [build_zone_list_dto(), build_zone_list_dto()]
        paginated = PaginatedResult(items=items, total=2)
        zone_repo.get_zones_for_map_paginated.return_value = paginated

        with patch(_PATCH_ZONE_REPO, return_value=zone_repo):
            result = await zone_services.list_spawn_zones(session, map_id, limit=20, offset=0)

        assert result.total == 2
        assert len(result.items) == 2


class TestUpdateSpawnZone:
    async def test_success(self) -> None:
        session = AsyncMock()
        zone_repo = AsyncMock()
        instance = _make_zone()
        zone_repo.get_by_id_with_species.return_value = instance
        expected = build_zone_read_dto()
        zone_repo.save.return_value = expected

        map_repo = AsyncMock()
        map_repo.get_by_id.return_value = _make_map(width=100, height=100)

        data = WildSpawnZoneUpdateDTO(encounter_chance=75)

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            patch(_PATCH_MAP_REPO, return_value=map_repo),
        ):
            result = await zone_services.update_spawn_zone(session, instance.id, data)

        assert result == expected

    async def test_not_found(self) -> None:
        session = AsyncMock()
        zone_repo = AsyncMock()
        zone_repo.get_by_id_with_species.return_value = None

        data = WildSpawnZoneUpdateDTO(encounter_chance=75)

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            pytest.raises(NotFoundError, match="Spawn zone not found"),
        ):
            await zone_services.update_spawn_zone(session, uuid.uuid4(), data)

    async def test_invalid_level_range_update(self) -> None:
        session = AsyncMock()
        zone_repo = AsyncMock()
        instance = _make_zone(min_level=5, max_level=10)
        zone_repo.get_by_id_with_species.return_value = instance

        data = WildSpawnZoneUpdateDTO(max_level=3)

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            pytest.raises(AppValidationError, match="max_level must be >= min_level"),
        ):
            await zone_services.update_spawn_zone(session, instance.id, data)

    async def test_position_out_of_bounds(self) -> None:
        session = AsyncMock()
        zone_repo = AsyncMock()
        instance = _make_zone(x=5, y=5, width=3, height=3)
        zone_repo.get_by_id_with_species.return_value = instance

        map_repo = AsyncMock()
        map_repo.get_by_id.return_value = _make_map(width=10, height=10)

        data = WildSpawnZoneUpdateDTO(x=15, y=15)

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            patch(_PATCH_MAP_REPO, return_value=map_repo),
            pytest.raises(AppValidationError, match="out of map bounds"),
        ):
            await zone_services.update_spawn_zone(session, instance.id, data)

    async def test_extends_beyond_bounds(self) -> None:
        session = AsyncMock()
        zone_repo = AsyncMock()
        instance = _make_zone(x=5, y=5, width=3, height=3)
        zone_repo.get_by_id_with_species.return_value = instance

        map_repo = AsyncMock()
        map_repo.get_by_id.return_value = _make_map(width=10, height=10)

        data = WildSpawnZoneUpdateDTO(width=8)

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            patch(_PATCH_MAP_REPO, return_value=map_repo),
            pytest.raises(AppValidationError, match="extends beyond map bounds"),
        ):
            await zone_services.update_spawn_zone(session, instance.id, data)


class TestDeleteSpawnZone:
    async def test_success(self) -> None:
        session = AsyncMock()
        zone_repo = AsyncMock()
        instance = _make_zone()
        zone_repo.get_by_id_or_raise.return_value = instance

        with patch(_PATCH_ZONE_REPO, return_value=zone_repo):
            await zone_services.delete_spawn_zone(session, instance.id)

        zone_repo.delete.assert_awaited_once_with(instance)


# ── Species Services ─────────────────────────────────────


class TestAddSpeciesToZone:
    async def test_success(self) -> None:
        session = AsyncMock()
        zone_repo = AsyncMock()
        zone_repo.get_by_id_or_raise.return_value = _make_zone()

        cs_repo = AsyncMock()
        cs_repo.get_by_id_or_raise.return_value = _make_creature_species()

        sp_repo = AsyncMock()
        sp_repo.get_by_zone_and_species.return_value = None

        expected = build_species_read_dto()
        sp_repo.save.return_value = expected

        data = build_add_species_dto()

        with (
            patch(_PATCH_ZONE_REPO_SP, return_value=zone_repo),
            patch(_PATCH_CS_REPO_SP, return_value=cs_repo),
            patch(_PATCH_SPECIES_REPO, return_value=sp_repo),
        ):
            result = await species_services.add_species_to_zone(session, uuid.uuid4(), data)

        assert result == expected

    async def test_duplicate_species(self) -> None:
        session = AsyncMock()
        zone_repo = AsyncMock()
        zone_repo.get_by_id_or_raise.return_value = _make_zone()

        cs_repo = AsyncMock()
        cs_repo.get_by_id_or_raise.return_value = _make_creature_species()

        sp_repo = AsyncMock()
        sp_repo.get_by_zone_and_species.return_value = _make_spawn_species()

        data = build_add_species_dto()

        with (
            patch(_PATCH_ZONE_REPO_SP, return_value=zone_repo),
            patch(_PATCH_CS_REPO_SP, return_value=cs_repo),
            patch(_PATCH_SPECIES_REPO, return_value=sp_repo),
            pytest.raises(ConflictError, match="Species already exists in this zone"),
        ):
            await species_services.add_species_to_zone(session, uuid.uuid4(), data)


# ── Encounter Services ───────────────────────────────────


class TestTriggerEncounter:
    async def test_no_zones_returns_not_encountered(self) -> None:
        session = AsyncMock()
        char_repo = AsyncMock()
        character = _make_character()
        char_repo.get_by_id_or_raise.return_value = character

        zone_repo = AsyncMock()
        zone_repo.get_active_zones_at_position.return_value = []

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_ZONE_REPO_ENC, return_value=zone_repo),
        ):
            result = await encounter_services.trigger_encounter(session, character.id)

        assert result.encountered is False
        assert result.creature is None

    async def test_chance_miss(self) -> None:
        session = AsyncMock()
        char_repo = AsyncMock()
        character = _make_character()
        char_repo.get_by_id_or_raise.return_value = character

        zone = _make_zone(encounter_chance=10)
        zone_repo = AsyncMock()
        zone_repo.get_active_zones_at_position.return_value = [zone]

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_ZONE_REPO_ENC, return_value=zone_repo),
            patch(_PATCH_RANDOM) as mock_random,
        ):
            mock_random.randint.return_value = 99
            result = await encounter_services.trigger_encounter(session, character.id)

        assert result.encountered is False

    async def test_chance_hit_spawns_creature(self) -> None:
        session = AsyncMock()
        char_repo = AsyncMock()
        character = _make_character()
        char_repo.get_by_id_or_raise.return_value = character

        species_id = uuid.uuid4()
        sp = _make_spawn_species(species_id=species_id, weight=100, spawn_time_periods=[])
        zone = _make_zone(encounter_chance=100, species=[sp], min_level=5, max_level=5)
        zone_repo = AsyncMock()
        zone_repo.get_active_zones_at_position.return_value = [zone]

        cs = _make_creature_species(id=species_id)
        cs_repo = AsyncMock()
        cs_repo.get_by_id_or_raise.return_value = cs

        creature_dto = build_creature_instance_read_dto(species_id=species_id, level=5)
        instance_repo = AsyncMock()
        instance_repo.save.return_value = creature_dto

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_ZONE_REPO_ENC, return_value=zone_repo),
            patch(_PATCH_CS_REPO_ENC, return_value=cs_repo),
            patch(_PATCH_INSTANCE_REPO, return_value=instance_repo),
            patch(_PATCH_TIME_PERIOD, return_value=TimePeriod.DAY),
            patch(_PATCH_RANDOM) as mock_random,
        ):
            mock_random.randint.return_value = 1
            mock_random.choices.return_value = [sp]
            result = await encounter_services.trigger_encounter(session, character.id)

        assert result.encountered is True
        assert result.creature is not None
        assert result.creature.species_id == species_id

    async def test_player_not_on_map(self) -> None:
        session = AsyncMock()
        char_repo = AsyncMock()
        character = _make_character(current_map_id=None)
        char_repo.get_by_id_or_raise.return_value = character

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            pytest.raises(AppValidationError, match="Character is not on any map"),
        ):
            await encounter_services.trigger_encounter(session, character.id)

    async def test_time_filtering(self) -> None:
        session = AsyncMock()
        char_repo = AsyncMock()
        character = _make_character()
        char_repo.get_by_id_or_raise.return_value = character

        sp_night = _make_spawn_species(spawn_time_periods=["night"])
        zone = _make_zone(encounter_chance=100, species=[sp_night])
        zone_repo = AsyncMock()
        zone_repo.get_active_zones_at_position.return_value = [zone]

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_ZONE_REPO_ENC, return_value=zone_repo),
            patch(_PATCH_TIME_PERIOD, return_value=TimePeriod.DAY),
            patch(_PATCH_RANDOM) as mock_random,
        ):
            mock_random.randint.return_value = 1
            result = await encounter_services.trigger_encounter(session, character.id)

        assert result.encountered is False

    async def test_level_override(self) -> None:
        session = AsyncMock()
        char_repo = AsyncMock()
        character = _make_character()
        char_repo.get_by_id_or_raise.return_value = character

        species_id = uuid.uuid4()
        sp = _make_spawn_species(
            species_id=species_id,
            weight=100,
            spawn_time_periods=[],
            min_level_override=20,
            max_level_override=20,
        )
        zone = _make_zone(encounter_chance=100, species=[sp], min_level=1, max_level=5)
        zone_repo = AsyncMock()
        zone_repo.get_active_zones_at_position.return_value = [zone]

        cs = _make_creature_species(id=species_id)
        cs_repo = AsyncMock()
        cs_repo.get_by_id_or_raise.return_value = cs

        creature_dto = build_creature_instance_read_dto(species_id=species_id, level=20)
        instance_repo = AsyncMock()
        instance_repo.save.return_value = creature_dto

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_ZONE_REPO_ENC, return_value=zone_repo),
            patch(_PATCH_CS_REPO_ENC, return_value=cs_repo),
            patch(_PATCH_INSTANCE_REPO, return_value=instance_repo),
            patch(_PATCH_TIME_PERIOD, return_value=TimePeriod.DAY),
            patch(_PATCH_RANDOM) as mock_random,
        ):
            mock_random.randint.return_value = 20
            mock_random.choices.return_value = [sp]
            result = await encounter_services.trigger_encounter(session, character.id)

        assert result.encountered is True
        mock_random.randint.assert_any_call(20, 20)

    async def test_weighted_selection(self) -> None:
        session = AsyncMock()
        char_repo = AsyncMock()
        character = _make_character()
        char_repo.get_by_id_or_raise.return_value = character

        sp1 = _make_spawn_species(weight=90, spawn_time_periods=[])
        sp2 = _make_spawn_species(weight=10, spawn_time_periods=[])
        zone = _make_zone(encounter_chance=100, species=[sp1, sp2], min_level=5, max_level=5)
        zone_repo = AsyncMock()
        zone_repo.get_active_zones_at_position.return_value = [zone]

        cs = _make_creature_species(id=sp1.species_id)
        cs_repo = AsyncMock()
        cs_repo.get_by_id_or_raise.return_value = cs

        creature_dto = build_creature_instance_read_dto()
        instance_repo = AsyncMock()
        instance_repo.save.return_value = creature_dto

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_ZONE_REPO_ENC, return_value=zone_repo),
            patch(_PATCH_CS_REPO_ENC, return_value=cs_repo),
            patch(_PATCH_INSTANCE_REPO, return_value=instance_repo),
            patch(_PATCH_TIME_PERIOD, return_value=TimePeriod.DAY),
            patch(_PATCH_RANDOM) as mock_random,
        ):
            mock_random.randint.return_value = 1
            mock_random.choices.return_value = [sp1]
            await encounter_services.trigger_encounter(session, character.id)

        mock_random.choices.assert_called_once()
        call_args = mock_random.choices.call_args
        assert call_args[1]["weights"] == [90, 10]

    async def test_stat_calculation(self) -> None:
        session = AsyncMock()
        char_repo = AsyncMock()
        character = _make_character()
        char_repo.get_by_id_or_raise.return_value = character

        species_id = uuid.uuid4()
        sp = _make_spawn_species(species_id=species_id, weight=100, spawn_time_periods=[])
        zone = _make_zone(encounter_chance=100, species=[sp], min_level=5, max_level=5)
        zone_repo = AsyncMock()
        zone_repo.get_active_zones_at_position.return_value = [zone]

        cs = _make_creature_species(
            id=species_id,
            base_hp=45,
            base_attack=49,
            base_defense=49,
            base_special_attack=65,
            base_special_defense=65,
            base_speed=45,
        )
        cs_repo = AsyncMock()
        cs_repo.get_by_id_or_raise.return_value = cs

        creature_dto = build_creature_instance_read_dto(species_id=species_id, level=5)
        instance_repo = AsyncMock()
        instance_repo.save.return_value = creature_dto

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_ZONE_REPO_ENC, return_value=zone_repo),
            patch(_PATCH_CS_REPO_ENC, return_value=cs_repo),
            patch(_PATCH_INSTANCE_REPO, return_value=instance_repo),
            patch(_PATCH_TIME_PERIOD, return_value=TimePeriod.DAY),
            patch(_PATCH_RANDOM) as mock_random,
        ):
            mock_random.randint.return_value = 5
            mock_random.choices.return_value = [sp]
            await encounter_services.trigger_encounter(session, character.id)

        save_call = instance_repo.save.call_args[0][0]
        assert save_call.max_hp == 70  # 45 + 5*5
        assert save_call.current_hp == 70
        assert save_call.attack == 59  # 49 + 5*2
        assert save_call.defense == 59
        assert save_call.special_attack == 75  # 65 + 5*2
        assert save_call.special_defense == 75
        assert save_call.speed == 55  # 45 + 5*2


# ── get_spawn_zone (lines 49-54) ──


class TestGetSpawnZone:
    async def test_returns_zone(self) -> None:
        """Lines 49-54: returns zone read DTO when found."""
        session = AsyncMock()
        zone_id = uuid.uuid4()
        zone_instance = _make_zone(id=zone_id)
        zone_repo = AsyncMock()
        zone_repo.get_by_id_with_species.return_value = zone_instance

        expected = build_zone_read_dto(id=zone_id)

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            patch(
                "src.modules.wild_encounters.dto.WildSpawnZoneReadDTO.model_validate",
                return_value=expected,
            ),
        ):
            result = await zone_services.get_spawn_zone(session, zone_id)

        assert result == expected
        zone_repo.get_by_id_with_species.assert_awaited_once_with(zone_id)

    async def test_not_found_raises(self) -> None:
        """Lines 51-53: zone not found raises NotFoundError."""
        session = AsyncMock()
        zone_repo = AsyncMock()
        zone_repo.get_by_id_with_species.return_value = None

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            pytest.raises(NotFoundError, match="Spawn zone not found"),
        ):
            await zone_services.get_spawn_zone(session, uuid.uuid4())
