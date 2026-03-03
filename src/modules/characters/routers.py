import uuid
from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import ValidationError as AppValidationError
from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.characters import services
from src.modules.characters.dto import (
    PlayerCharacterCreateDTO,
    PlayerCharacterPublicDTO,
    PlayerCharacterReadDTO,
    PlayerCharacterUpdateDTO,
)

router = APIRouter(prefix="/characters", tags=["characters"], route_class=AuthAwareDishkaRoute)


def _require_public_key(user: User) -> str:
    if user.public_key is None:
        msg = "Wallet authentication required to manage characters"
        raise AppValidationError(msg)
    return user.public_key


@router.get("/me")
async def get_my_character(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    public_key = _require_public_key(user)
    return await services.get_my_character(session, public_key)


@router.post("/me", status_code=status.HTTP_201_CREATED)
async def create_character(
    data: PlayerCharacterCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    public_key = _require_public_key(user)
    result = await services.create_character(session, public_key, data)
    await session.commit()
    return result


@router.patch("/me")
async def update_character(
    data: PlayerCharacterUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    public_key = _require_public_key(user)
    result = await services.update_character(session, public_key, data)
    await session.commit()
    return result


@router.get("")
async def list_characters(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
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
    _user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterPublicDTO:
    return await services.get_public_profile(session, character_id)


@router.get("/{character_id}")
async def get_character_by_id(
    character_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    require_permission(user, "characters.read")
    return await services.get_character_by_id(session, character_id)
