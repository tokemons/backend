from dishka import FromDishka
from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.routers import router as auth_router
from src.modules.battle_challenges.routers import router as battle_challenges_router
from src.modules.battles.routers import router as battles_router
from src.modules.bot.routers.challenge_card import challenge_card_router
from src.modules.breeding import router as breeding_router
from src.modules.characters.routers import router as characters_router
from src.modules.creature_species.routers import router as species_router
from src.modules.currency.routers import router as currency_router
from src.modules.economy import router as economy_router
from src.modules.evolution import router as evolution_router
from src.modules.inventory.routers import router as inventory_router
from src.modules.items.routers import router as items_router
from src.modules.maps.routers import router as maps_router
from src.modules.npcs.routers import router as npcs_router
from src.modules.player_creatures.routers import router as player_creatures_router
from src.modules.quests import router as quests_router
from src.modules.wild_encounters.routers import router as wild_encounters_router

__all__ = ("router", "v1_router")

v1_router = APIRouter(prefix="/v1", route_class=AuthAwareDishkaRoute)


@v1_router.get("/health", tags=["system"])
async def health_route(session: FromDishka[AsyncSession]) -> dict[str, str]:
    """Check database connectivity."""
    await session.execute(text("SELECT 1"))
    return {"status": "healthy"}


v1_router.include_router(auth_router)
v1_router.include_router(characters_router)
v1_router.include_router(species_router)
v1_router.include_router(items_router)
v1_router.include_router(maps_router)
v1_router.include_router(currency_router)
v1_router.include_router(npcs_router)
v1_router.include_router(inventory_router)
v1_router.include_router(player_creatures_router)
v1_router.include_router(wild_encounters_router)
v1_router.include_router(battles_router)
v1_router.include_router(evolution_router)
v1_router.include_router(breeding_router)
v1_router.include_router(quests_router)
v1_router.include_router(economy_router)
v1_router.include_router(battle_challenges_router)

# Main router includes all API versions
router = APIRouter()
router.include_router(v1_router)

router.include_router(challenge_card_router)
