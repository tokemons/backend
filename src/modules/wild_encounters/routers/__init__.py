from fastapi import APIRouter

from src.modules.wild_encounters.routers.encounters import encounters_router
from src.modules.wild_encounters.routers.spawn_species import spawn_species_router
from src.modules.wild_encounters.routers.spawn_zones import spawn_zones_router

router = APIRouter()
router.include_router(spawn_zones_router)
router.include_router(spawn_species_router)
router.include_router(encounters_router)
