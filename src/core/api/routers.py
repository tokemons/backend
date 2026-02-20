from typing import Annotated

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends
from sqlalchemy import text

from src.core.dependencies.containers import Container
from src.db.session import AsyncSessionMaker
from src.modules.auth.routers import router as auth_router
from src.modules.characters.routers import router as characters_router
from src.modules.creature_species.routers import router as species_router
from src.modules.currency.routers import router as currency_router
from src.modules.items.routers import router as items_router
from src.modules.maps.routers import router as maps_router

__all__ = ("router", "v1_router")

v1_router = APIRouter(prefix="/v1")


@v1_router.get("/health")
@inject
async def health_route(
    db_session_maker: Annotated[AsyncSessionMaker, Depends(Provide[Container.db_session_maker])],
) -> dict[str, str]:
    """Check database connectivity."""
    async with db_session_maker as session:
        await session.execute(text("SELECT 1"))
    return {"status": "healthy"}


v1_router.include_router(auth_router)
v1_router.include_router(characters_router)
v1_router.include_router(species_router)
v1_router.include_router(items_router)
v1_router.include_router(maps_router)
v1_router.include_router(currency_router)

# Main router includes all API versions
router = APIRouter()
router.include_router(v1_router)
