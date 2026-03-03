import uuid
from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import NotFoundError
from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import DetailResponse, PaginatedResponse
from src.modules.auth.dependencies import require_permission
from src.modules.auth.dto import (
    BanRequestDTO,
    RoleAssignDTO,
    UserReadDTO,
)
from src.modules.auth.models import User
from src.modules.auth.repositories import UserRepository
from src.modules.auth.services import ban_service, rbac_service

users_router = APIRouter(prefix="/users", tags=["users"], route_class=AuthAwareDishkaRoute)


@users_router.get("")
async def list_users(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[UserReadDTO]:
    require_permission(user, "users.list")
    user_repo = UserRepository(session)
    result = await user_repo.get_paginated(limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )


@users_router.get("/{user_id}")
async def get_user(
    user_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> UserReadDTO:
    require_permission(user, "users.read")
    user_repo = UserRepository(session)
    target = await user_repo.get_by_id(user_id)
    if target is None:
        msg = "User not found"
        raise NotFoundError(msg)
    return UserReadDTO.model_validate(target)


@users_router.post("/{user_id}/ban")
async def ban_user(
    user_id: uuid.UUID,
    data: BanRequestDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> UserReadDTO:
    require_permission(user, "users.ban")
    target = await ban_service.ban_user(session, user_id, data.reason, data.duration_hours)
    await session.commit()
    await session.refresh(target)
    return UserReadDTO.model_validate(target)


@users_router.post("/{user_id}/unban")
async def unban_user(
    user_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> UserReadDTO:
    require_permission(user, "users.ban")
    target = await ban_service.unban_user(session, user_id)
    await session.commit()
    await session.refresh(target)
    return UserReadDTO.model_validate(target)


@users_router.post("/{user_id}/roles")
async def assign_role(
    user_id: uuid.UUID,
    data: RoleAssignDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> DetailResponse:
    require_permission(user, "roles.assign")
    await rbac_service.assign_role(session, user_id, data.role_slug)
    await session.commit()
    return DetailResponse(detail="ok")


@users_router.delete("/{user_id}/roles/{role_id}")
async def revoke_role(
    user_id: uuid.UUID,
    role_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> DetailResponse:
    require_permission(user, "roles.assign")
    await rbac_service.revoke_role_by_id(session, user_id, role_id)
    await session.commit()
    return DetailResponse(detail="ok")
