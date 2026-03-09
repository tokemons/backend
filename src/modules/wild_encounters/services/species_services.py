from typing import TYPE_CHECKING

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.creature_species.repositories import CreatureSpeciesRepository
from src.modules.wild_encounters.constants import TimePeriod
from src.modules.wild_encounters.models import WildSpawnSpecies
from src.modules.wild_encounters.repositories import WildSpawnSpeciesRepository, WildSpawnZoneRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.modules.wild_encounters.dto import AddSpeciesToZoneDTO, UpdateSpeciesEntryDTO, WildSpawnSpeciesReadDTO


def _validate_time_periods(periods: list[str]) -> None:
    valid = {p.value for p in TimePeriod}
    for p in periods:
        if p not in valid:
            msg = f"Invalid time period: {p}. Valid: {', '.join(sorted(valid))}"
            raise AppValidationError(msg)


async def add_species_to_zone(
    session: "AsyncSession",
    zone_id: "uuid.UUID",
    data: AddSpeciesToZoneDTO,
) -> WildSpawnSpeciesReadDTO:
    zone_repo = WildSpawnZoneRepository(session)
    await zone_repo.get_by_id_or_raise(zone_id, "Spawn zone not found")

    species_repo = CreatureSpeciesRepository(session)
    await species_repo.get_by_id_or_raise(data.species_id, "Creature species not found")

    spawn_species_repo = WildSpawnSpeciesRepository(session)
    existing = await spawn_species_repo.get_by_zone_and_species(zone_id, data.species_id)
    if existing is not None:
        msg = "Species already exists in this zone"
        raise ConflictError(msg)

    if data.spawn_time_periods:
        _validate_time_periods(data.spawn_time_periods)

    entry = WildSpawnSpecies(
        spawn_zone_id=zone_id,
        species_id=data.species_id,
        weight=data.weight,
        min_level_override=data.min_level_override,
        max_level_override=data.max_level_override,
        spawn_time_periods=data.spawn_time_periods,
    )
    return await spawn_species_repo.save(entry)


async def update_species_entry(
    session: "AsyncSession",
    entry_id: "uuid.UUID",
    data: UpdateSpeciesEntryDTO,
) -> WildSpawnSpeciesReadDTO:
    repo = WildSpawnSpeciesRepository(session)
    instance = await repo.get_by_id_or_raise(entry_id)

    update_data = data.model_dump(exclude_unset=True)

    if "spawn_time_periods" in update_data and update_data["spawn_time_periods"] is not None:
        _validate_time_periods(update_data["spawn_time_periods"])

    for field, value in update_data.items():
        setattr(instance, field, value)

    return await repo.save(instance)


async def remove_species_from_zone(
    session: "AsyncSession",
    entry_id: "uuid.UUID",
) -> None:
    repo = WildSpawnSpeciesRepository(session)
    instance = await repo.get_by_id(entry_id)
    if instance is None:
        msg = "Species entry not found"
        raise NotFoundError(msg)
    await repo.delete(instance)
