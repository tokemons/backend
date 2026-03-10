import uuid

from dishka import FromDishka
from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.evolution import services
from src.modules.evolution.dto import EvolutionOptionDTO, EvolutionResultDTO, EvolveRequestDTO

evolution_router = APIRouter(prefix="/player-creatures", tags=["evolution"], route_class=AuthAwareDishkaRoute)


@evolution_router.get("/{creature_id}/evolution-options")
async def get_evolution_options(
    creature_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> list[EvolutionOptionDTO]:
    character = await get_character_for_user(session, user)
    return await services.get_evolution_options(session, creature_id, character.id)


@evolution_router.post("/{creature_id}/evolve")
async def evolve_creature(
    creature_id: uuid.UUID,
    data: EvolveRequestDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> EvolutionResultDTO:
    character = await get_character_for_user(session, user)
    result = await services.evolve(
        session,
        creature_id,
        character.id,
        data.to_species_id,
        item_slug=data.item_slug,
    )
    await session.commit()
    return result
