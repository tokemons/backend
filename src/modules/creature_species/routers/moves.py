import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.creature_species import services
from src.modules.creature_species.dto import MoveCreateDTO, MoveReadDTO, MoveUpdateDTO

moves_router = APIRouter(prefix="/moves", tags=["moves"], route_class=AuthAwareDishkaRoute)


@moves_router.get("")
async def list_moves(
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[MoveReadDTO]:
    result = await services.get_moves_paginated(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@moves_router.get("/{move_id}")
async def get_move_by_id(
    move_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> MoveReadDTO:
    return await services.get_move_by_id(session, move_id)


@moves_router.get("/slug/{slug}")
async def get_move_by_slug(
    slug: str,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> MoveReadDTO:
    return await services.get_move_by_slug(session, slug)


@moves_router.post("", status_code=status.HTTP_201_CREATED)
async def create_move(
    data: MoveCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> MoveReadDTO:
    require_permission(user, "moves.create")
    result = await services.create_move(session, data)
    await session.commit()
    return result


@moves_router.patch("/{move_id}")
async def update_move(
    move_id: uuid.UUID,
    data: MoveUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> MoveReadDTO:
    require_permission(user, "moves.update")
    result = await services.update_move(session, move_id, data)
    await session.commit()
    return result


@moves_router.delete("/{move_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_move(
    move_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "moves.delete")
    await services.delete_move(session, move_id)
    await session.commit()
