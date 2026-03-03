import uuid

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.maps import services
from src.modules.maps.constants import MAX_EDITOR_PORTALS
from src.modules.maps.dto import MapEditorDTO

editor_router = APIRouter(prefix="/maps", tags=["maps / editor"], route_class=AuthAwareDishkaRoute)


@editor_router.get("/{map_id}/editor")
async def get_editor_data(
    map_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> MapEditorDTO:
    require_permission(user, "maps.editor")

    map_data = await services.get_map_by_id(session, map_id)
    portals_result = await services.get_portals_for_map(session, map_id, limit=MAX_EDITOR_PORTALS, offset=0)

    return MapEditorDTO(map=map_data, portals=list(portals_result.items))
