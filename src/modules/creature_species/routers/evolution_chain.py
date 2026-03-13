import uuid

from dishka import FromDishka
from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.models import User
from src.modules.creature_species import services
from src.modules.creature_species.dto import EvolutionChainDTO

evolution_chain_router = APIRouter(
    prefix="/creatures/species",
    tags=["species-evolution-chain"],
    route_class=AuthAwareDishkaRoute,
)


@evolution_chain_router.get("/{species_id}/evolution-chain")
async def get_evolution_chain(
    species_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> EvolutionChainDTO:
    return await services.get_evolution_chain(session, species_id)
