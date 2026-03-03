from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.dependencies import require_permission
from src.modules.auth.dto import RoleReadDTO
from src.modules.auth.models import User
from src.modules.auth.repositories import RoleRepository

roles_router = APIRouter(prefix="/roles", tags=["roles"], route_class=AuthAwareDishkaRoute)


@roles_router.get("")
async def list_roles(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[RoleReadDTO]:
    require_permission(user, "roles.list")
    role_repo = RoleRepository(session)
    roles = await role_repo.get_all_roles()
    return [RoleReadDTO.model_validate(r) for r in roles]
