import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from src.config import settings
from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import CurrentUser, DBSession, require_permission
from src.modules.characters.dto import (
    PlayerCharacterCreateDTO,
    PlayerCharacterPublicDTO,
    PlayerCharacterReadDTO,
    PlayerCharacterUpdateDTO,
)
from src.modules.characters.factories import create_character_service
from src.modules.currency.services import CurrencyService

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
    service = create_character_service(session)
    return await service.get_my_character(public_key)


@router.post("/me", status_code=status.HTTP_201_CREATED)
async def create_character(
    data: PlayerCharacterCreateDTO,
    user: CurrentUser,
    session: DBSession,
) -> PlayerCharacterReadDTO:
    public_key = _require_public_key(user)
    service = create_character_service(session)
    result = await service.create(public_key, data)

    currency_service = CurrencyService(session)
    await currency_service.credit(
        result.id,
        "GOLD",
        settings.economy.starting_gold,
        "CHARACTER_CREATION",
    )
    await currency_service.credit(
        result.id,
        "TOKECOIN",
        settings.economy.starting_tokecoin,
        "CHARACTER_CREATION",
    )

    await session.commit()
    return result


@router.patch("/me")
async def update_character(
    data: PlayerCharacterUpdateDTO,
    user: CurrentUser,
    session: DBSession,
) -> PlayerCharacterReadDTO:
    public_key = _require_public_key(user)
    service = create_character_service(session)
    result = await service.update(public_key, data)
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
    service = create_character_service(session)
    result = await service.get_paginated(limit=limit, offset=offset)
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
    service = create_character_service(session)
    return await service.get_public(character_id)


@router.get("/{character_id}")
async def get_character_by_id(
    character_id: uuid.UUID,
    user: CurrentUser,
    session: DBSession,
) -> PlayerCharacterReadDTO:
    require_permission(user, "characters.read")
    service = create_character_service(session)
    return await service.get_by_id(character_id)
