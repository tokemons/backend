import uuid

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.maps import services
from src.modules.maps.dto import CollisionRegionFillDTO, CollisionReplaceDTO, CollisionTileBatchDTO

collision_router = APIRouter(prefix="/maps", tags=["maps / collision"], route_class=AuthAwareDishkaRoute)


@collision_router.get("/{map_id}/collision")
async def get_collision(
    map_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> list[list[int]] | None:
    return await services.get_collision(session, map_id)


@collision_router.put("/{map_id}/collision", status_code=status.HTTP_204_NO_CONTENT)
async def replace_collision(
    map_id: uuid.UUID,
    data: CollisionReplaceDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "maps.collision.update")
    await services.replace_collision(session, map_id, data.data)
    await session.commit()


@collision_router.patch("/{map_id}/collision/tiles", status_code=status.HTTP_204_NO_CONTENT)
async def update_collision_tiles(
    map_id: uuid.UUID,
    data: CollisionTileBatchDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "maps.collision.update")
    await services.update_tiles(session, map_id, data.tiles)
    await session.commit()


@collision_router.post("/{map_id}/collision/fill", status_code=status.HTTP_204_NO_CONTENT)
async def region_fill(
    map_id: uuid.UUID,
    data: CollisionRegionFillDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "maps.collision.update")
    await services.region_fill(session, map_id, data)
    await session.commit()
