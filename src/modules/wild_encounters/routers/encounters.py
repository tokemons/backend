from dishka import FromDishka
from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.models import User
from src.modules.characters.services import get_character_for_user
from src.modules.wild_encounters import services
from src.modules.wild_encounters.dto import EncounterResultDTO

encounters_router = APIRouter(
    prefix="/wild",
    tags=["wild / encounters"],
    route_class=AuthAwareDishkaRoute,
)


@encounters_router.post("/encounter")
async def trigger_encounter(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> EncounterResultDTO:
    character = await get_character_for_user(session, user)
    result = await services.trigger_encounter(session, character.id)
    await session.commit()
    return result
