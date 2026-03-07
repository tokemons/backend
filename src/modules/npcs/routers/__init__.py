from fastapi import APIRouter

from src.modules.npcs.routers.admin import admin_router
from src.modules.npcs.routers.dialogue import dialogue_router
from src.modules.npcs.routers.public import public_router

router = APIRouter()
router.include_router(public_router)
router.include_router(admin_router)
router.include_router(dialogue_router)
