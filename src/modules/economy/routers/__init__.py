from fastapi import APIRouter

from src.modules.economy.routers.auctions import auctions_router
from src.modules.economy.routers.auctions_admin import auctions_admin_router
from src.modules.economy.routers.shops import shops_router
from src.modules.economy.routers.shops_admin import shops_admin_router

router = APIRouter()
router.include_router(shops_router)
router.include_router(shops_admin_router)
router.include_router(auctions_router)
router.include_router(auctions_admin_router)
