import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import CurrentUser, DBSession, require_permission
from src.modules.characters import services
from src.modules.characters.dto import (
    PlayerCharacterCreateDTO,
    PlayerCharacterPublicDTO,
    PlayerCharacterReadDTO,
    PlayerCharacterUpdateDTO,
)

router = APIRouter(prefix="/characters", tags=["characters"])


def _require_public_key(user: CurrentUser) -> str:
    if user.public_key is None:
        msg = "Wallet authentication required to manage characters"
        raise AppValidationError(msg)
    return user.public_key


@router.get("/me")
async def get_my_character(
    user: CurrentUser,
    session: DBSession,
) -> PlayerCharacterReadDTO:
    public_key = _require_public_key(user)
    return await services.get_my_character(session, public_key)


@router.post("/me", status_code=status.HTTP_201_CREATED)
async def create_character(
    data: PlayerCharacterCreateDTO,
    user: CurrentUser,
    session: DBSession,
) -> PlayerCharacterReadDTO:
    public_key = _require_public_key(user)
    result = await services.create_character(session, public_key, data)
    await session.commit()
    return result


@router.patch("/me")
async def update_character(
    data: PlayerCharacterUpdateDTO,
    user: CurrentUser,
    session: DBSession,
) -> PlayerCharacterReadDTO:
    public_key = _require_public_key(user)
    result = await services.update_character(session, public_key, data)
    await session.commit()
    return result


@router.get("")
async def list_characters(
    user: CurrentUser,
    session: DBSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[PlayerCharacterReadDTO]:
    require_permission(user, "characters.list")
    result = await services.get_characters_paginated(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{character_id}/public")
async def get_public_profile(
    character_id: uuid.UUID,
    _user: CurrentUser,
    session: DBSession,
) -> PlayerCharacterPublicDTO:
    return await services.get_public_profile(session, character_id)


@router.get("/{character_id}")
async def get_character_by_id(
    character_id: uuid.UUID,
    user: CurrentUser,
    session: DBSession,
) -> PlayerCharacterReadDTO:
    require_permission(user, "characters.read")
    return await services.get_character_by_id(session, character_id)
