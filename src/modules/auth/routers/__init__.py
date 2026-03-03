from fastapi import APIRouter

from src.modules.auth.routers.auth import auth_router
from src.modules.auth.routers.roles import roles_router
from src.modules.auth.routers.telegram_oauth import telegram_oauth_router
from src.modules.auth.routers.users import users_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(roles_router)
router.include_router(telegram_oauth_router)
