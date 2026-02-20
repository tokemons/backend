import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import CurrentUser, DBSession, OptionalUser, require_permission
from src.modules.creature_species.dto import (
    CreatureSpeciesCreateDTO,
    CreatureSpeciesReadDTO,
    CreatureSpeciesUpdateDTO,
)
from src.modules.creature_species.factories import create_species_service

router = APIRouter(prefix="/creatures/species", tags=["creature-species"])


@router.get("")
async def list_species(
    _user: OptionalUser,
    session: DBSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[CreatureSpeciesReadDTO]:
    service = create_species_service(session)
    result = await service.get_paginated(limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{species_id}")
async def get_species_by_id(
    species_id: uuid.UUID,
    _user: OptionalUser,
    session: DBSession,
) -> CreatureSpeciesReadDTO:
    service = create_species_service(session)
    return await service.get_by_id(species_id)


@router.get("/slug/{slug}")
async def get_species_by_slug(
    slug: str,
    _user: OptionalUser,
    session: DBSession,
) -> CreatureSpeciesReadDTO:
    service = create_species_service(session)
    return await service.get_by_slug(slug)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_species(
    data: CreatureSpeciesCreateDTO,
    user: CurrentUser,
    session: DBSession,
) -> CreatureSpeciesReadDTO:
    require_permission(user, "species.create")
    service = create_species_service(session)
    result = await service.create(data)
    await session.commit()
    return result


@router.patch("/{species_id}")
async def update_species(
    species_id: uuid.UUID,
    data: CreatureSpeciesUpdateDTO,
    user: CurrentUser,
    session: DBSession,
) -> CreatureSpeciesReadDTO:
    require_permission(user, "species.update")
    service = create_species_service(session)
    result = await service.update(species_id, data)
    await session.commit()
    return result


@router.delete("/{species_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_species(
    species_id: uuid.UUID,
    user: CurrentUser,
    session: DBSession,
) -> None:
    require_permission(user, "species.delete")
    service = create_species_service(session)
    await service.delete(species_id)
    await session.commit()
