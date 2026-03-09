import uuid

from dishka import FromDishka
from fastapi import APIRouter, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.wild_encounters import services
from src.modules.wild_encounters.dto import (
    AddSpeciesToZoneDTO,
    UpdateSpeciesEntryDTO,
    WildSpawnSpeciesReadDTO,
)

spawn_species_router = APIRouter(
    prefix="/wild/spawn-zones",
    tags=["wild / spawn species"],
    route_class=AuthAwareDishkaRoute,
)


@spawn_species_router.post("/{zone_id}/species", status_code=status.HTTP_201_CREATED)
async def add_species_to_zone(
    zone_id: uuid.UUID,
    data: AddSpeciesToZoneDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> WildSpawnSpeciesReadDTO:
    require_permission(user, "wild.manage")
    result = await services.add_species_to_zone(session, zone_id, data)
    await session.commit()
    return result


@spawn_species_router.patch("/species/{entry_id}")
async def update_species_entry(
    entry_id: uuid.UUID,
    data: UpdateSpeciesEntryDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> WildSpawnSpeciesReadDTO:
    require_permission(user, "wild.manage")
    result = await services.update_species_entry(session, entry_id, data)
    await session.commit()
    return result


@spawn_species_router.delete("/species/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_species_from_zone(
    entry_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "wild.manage")
    await services.remove_species_from_zone(session, entry_id)
    await session.commit()
