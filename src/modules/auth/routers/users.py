import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from src.core.exceptions import NotFoundError
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import CurrentUser, DBSession, require_permission
from src.modules.auth.dto import (
    BanRequestDTO,
    RoleAssignDTO,
    UserReadDTO,
)
from src.modules.auth.factories import create_ban_service, create_rbac_service
from src.modules.auth.repositories import UserRepository

users_router = APIRouter(prefix="/users", tags=["users"])


@users_router.get("")
async def list_users(
    user: CurrentUser,
    session: DBSession,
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
    user: CurrentUser,
    session: DBSession,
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
    user: CurrentUser,
    session: DBSession,
) -> UserReadDTO:
    require_permission(user, "users.ban")
    service = create_ban_service(session)
    target = await service.ban_user(user_id, data.reason, data.duration_hours)
    await session.commit()
    await session.refresh(target)
    return UserReadDTO.model_validate(target)


@users_router.post("/{user_id}/unban")
async def unban_user(
    user_id: uuid.UUID,
    user: CurrentUser,
    session: DBSession,
) -> UserReadDTO:
    require_permission(user, "users.ban")
    service = create_ban_service(session)
    target = await service.unban_user(user_id)
    await session.commit()
    await session.refresh(target)
    return UserReadDTO.model_validate(target)


@users_router.post("/{user_id}/roles")
async def assign_role(
    user_id: uuid.UUID,
    data: RoleAssignDTO,
    user: CurrentUser,
    session: DBSession,
) -> dict[str, str]:
    require_permission(user, "roles.assign")
    service = create_rbac_service(session)
    await service.assign_role(user_id, data.role_slug)
    await session.commit()
    return {"detail": "ok"}


@users_router.delete("/{user_id}/roles/{role_id}")
async def revoke_role(
    user_id: uuid.UUID,
    role_id: uuid.UUID,
    user: CurrentUser,
    session: DBSession,
) -> dict[str, str]:
    require_permission(user, "roles.assign")
    service = create_rbac_service(session)
    await service.revoke_role_by_id(user_id, role_id)
    await session.commit()
    return {"detail": "ok"}
