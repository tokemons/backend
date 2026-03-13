from fastapi import APIRouter

from src.modules.creature_species.routers.abilities import abilities_router
from src.modules.creature_species.routers.ability_pool import ability_pool_router
from src.modules.creature_species.routers.evolution_chain import evolution_chain_router
from src.modules.creature_species.routers.learnset import learnset_router
from src.modules.creature_species.routers.moves import moves_router
from src.modules.creature_species.routers.species import species_router

router = APIRouter()
router.include_router(species_router)
router.include_router(moves_router)
router.include_router(abilities_router)
router.include_router(ability_pool_router)
router.include_router(learnset_router)
router.include_router(evolution_chain_router)
