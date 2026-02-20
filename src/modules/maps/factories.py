from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.maps.repositories import MapPortalRepository, MapRepository
from src.modules.maps.services import MapCollisionService, MapPortalService, MapService


def create_map_service(session: AsyncSession) -> MapService:
    return MapService(map_repo=MapRepository(session))


def create_map_portal_service(session: AsyncSession) -> MapPortalService:
    return MapPortalService(
        portal_repo=MapPortalRepository(session),
        map_repo=MapRepository(session),
    )


def create_map_collision_service(session: AsyncSession) -> MapCollisionService:
    return MapCollisionService(map_repo=MapRepository(session))
