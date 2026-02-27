from fastapi import APIRouter

from src.modules.auth.dependencies import CurrentUser, DBSession, require_permission
from src.modules.auth.dto import RoleReadDTO
from src.modules.auth.repositories import RoleRepository

roles_router = APIRouter(prefix="/roles", tags=["roles"])


@roles_router.get("")
async def list_roles(
    user: CurrentUser,
    session: DBSession,
) -> list[RoleReadDTO]:
    require_permission(user, "roles.list")
    role_repo = RoleRepository(session)
    roles = await role_repo.get_all_roles()
    return [RoleReadDTO.model_validate(r) for r in roles]
