import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.wild_encounters.dto import AddSpeciesToZoneDTO, UpdateSpeciesEntryDTO
from src.modules.wild_encounters.services import species_services
from tests.factories.wild_encounters import build_species_read_dto

_PATCH_SPECIES_REPO = "src.modules.wild_encounters.services.species_services.WildSpawnSpeciesRepository"
_PATCH_ZONE_REPO = "src.modules.wild_encounters.services.species_services.WildSpawnZoneRepository"
_PATCH_CS_REPO = "src.modules.wild_encounters.services.species_services.CreatureSpeciesRepository"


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


class TestAddSpeciesToZone:
    async def test_success(self) -> None:
        session = AsyncMock()
        zone_id = uuid.uuid4()
        zone_repo = AsyncMock()
        zone_repo.get_by_id_or_raise.return_value = MagicMock()

        cs_repo = AsyncMock()
        cs_repo.get_by_id_or_raise.return_value = MagicMock()

        sp_repo = AsyncMock()
        sp_repo.get_by_zone_and_species.return_value = None
        expected = build_species_read_dto()
        sp_repo.save.return_value = expected

        data = AddSpeciesToZoneDTO(species_id=uuid.uuid4(), weight=50)

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            patch(_PATCH_CS_REPO, return_value=cs_repo),
            patch(_PATCH_SPECIES_REPO, return_value=sp_repo),
        ):
            result = await species_services.add_species_to_zone(session, zone_id, data)

        assert result == expected
        sp_repo.save.assert_awaited_once()

    async def test_already_exists_raises_conflict(self) -> None:
        session = AsyncMock()
        zone_id = uuid.uuid4()
        zone_repo = AsyncMock()
        zone_repo.get_by_id_or_raise.return_value = MagicMock()

        cs_repo = AsyncMock()
        cs_repo.get_by_id_or_raise.return_value = MagicMock()

        sp_repo = AsyncMock()
        sp_repo.get_by_zone_and_species.return_value = _make_spawn_species()

        data = AddSpeciesToZoneDTO(species_id=uuid.uuid4(), weight=50)

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            patch(_PATCH_CS_REPO, return_value=cs_repo),
            patch(_PATCH_SPECIES_REPO, return_value=sp_repo),
            pytest.raises(ConflictError, match="Species already exists"),
        ):
            await species_services.add_species_to_zone(session, zone_id, data)

    async def test_invalid_time_periods(self) -> None:
        session = AsyncMock()
        zone_id = uuid.uuid4()
        zone_repo = AsyncMock()
        zone_repo.get_by_id_or_raise.return_value = MagicMock()

        cs_repo = AsyncMock()
        cs_repo.get_by_id_or_raise.return_value = MagicMock()

        sp_repo = AsyncMock()
        sp_repo.get_by_zone_and_species.return_value = None

        data = AddSpeciesToZoneDTO(
            species_id=uuid.uuid4(),
            weight=50,
            spawn_time_periods=["invalid_period"],
        )

        with (
            patch(_PATCH_ZONE_REPO, return_value=zone_repo),
            patch(_PATCH_CS_REPO, return_value=cs_repo),
            patch(_PATCH_SPECIES_REPO, return_value=sp_repo),
            pytest.raises(AppValidationError, match="Invalid time period"),
        ):
            await species_services.add_species_to_zone(session, zone_id, data)


class TestUpdateSpeciesEntry:
    async def test_success(self) -> None:
        session = AsyncMock()
        entry_id = uuid.uuid4()
        instance = _make_spawn_species(id=entry_id)

        sp_repo = AsyncMock()
        sp_repo.get_by_id_or_raise.return_value = instance
        expected = build_species_read_dto()
        sp_repo.save.return_value = expected

        data = UpdateSpeciesEntryDTO(weight=200)

        with patch(_PATCH_SPECIES_REPO, return_value=sp_repo):
            result = await species_services.update_species_entry(session, entry_id, data)

        assert result == expected
        sp_repo.save.assert_awaited_once()

    async def test_validates_periods(self) -> None:
        session = AsyncMock()
        entry_id = uuid.uuid4()
        instance = _make_spawn_species(id=entry_id)

        sp_repo = AsyncMock()
        sp_repo.get_by_id_or_raise.return_value = instance

        data = UpdateSpeciesEntryDTO(spawn_time_periods=["bad_period"])

        with (
            patch(_PATCH_SPECIES_REPO, return_value=sp_repo),
            pytest.raises(AppValidationError, match="Invalid time period"),
        ):
            await species_services.update_species_entry(session, entry_id, data)


class TestRemoveSpeciesFromZone:
    async def test_success(self) -> None:
        session = AsyncMock()
        entry_id = uuid.uuid4()
        instance = _make_spawn_species(id=entry_id)

        sp_repo = AsyncMock()
        sp_repo.get_by_id.return_value = instance

        with patch(_PATCH_SPECIES_REPO, return_value=sp_repo):
            await species_services.remove_species_from_zone(session, entry_id)

        sp_repo.delete.assert_awaited_once_with(instance)

    async def test_not_found_raises(self) -> None:
        session = AsyncMock()
        entry_id = uuid.uuid4()

        sp_repo = AsyncMock()
        sp_repo.get_by_id.return_value = None

        with (
            patch(_PATCH_SPECIES_REPO, return_value=sp_repo),
            pytest.raises(NotFoundError, match="Species entry not found"),
        ):
            await species_services.remove_species_from_zone(session, entry_id)
