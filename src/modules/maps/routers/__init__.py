from fastapi import APIRouter

from src.modules.maps.routers.collision import collision_router
from src.modules.maps.routers.editor import editor_router
from src.modules.maps.routers.maps import maps_router
from src.modules.maps.routers.portals import portals_router

router = APIRouter()
router.include_router(maps_router)
router.include_router(portals_router)
router.include_router(collision_router)
router.include_router(editor_router)
