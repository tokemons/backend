from fastapi import APIRouter

from src.modules.quests.routers.admin import admin_router
from src.modules.quests.routers.player import player_router
from src.modules.quests.routers.public import public_router

router = APIRouter()
router.include_router(public_router)
router.include_router(player_router)
router.include_router(admin_router)
