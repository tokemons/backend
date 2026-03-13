from fastapi import APIRouter

from src.modules.player_creatures.routers.creatures import creatures_router
from src.modules.player_creatures.routers.moves import moves_router
from src.modules.player_creatures.routers.party import party_router
from src.modules.player_creatures.routers.starters import starters_router

router = APIRouter()
router.include_router(starters_router)
router.include_router(party_router)
router.include_router(creatures_router)
router.include_router(moves_router)
