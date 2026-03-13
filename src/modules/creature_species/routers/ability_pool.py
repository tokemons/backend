import uuid

from dishka import FromDishka
from fastapi import APIRouter, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.modules.auth.dependencies import require_permission
from src.modules.auth.models import User
from src.modules.creature_species import services
from src.modules.creature_species.dto import SpeciesAbilityPoolCreateDTO, SpeciesAbilityPoolReadDTO

ability_pool_router = APIRouter(
    prefix="/creatures/species",
    tags=["species-ability-pool"],
    route_class=AuthAwareDishkaRoute,
)


@ability_pool_router.get("/{species_id}/abilities")
async def get_species_abilities(
    species_id: uuid.UUID,
    _user: FromDishka[User | None],
    session: FromDishka[AsyncSession],
) -> list[SpeciesAbilityPoolReadDTO]:
    return await services.get_species_ability_pool(session, species_id)


@ability_pool_router.post("/{species_id}/abilities", status_code=status.HTTP_201_CREATED)
async def add_species_ability(
    species_id: uuid.UUID,
    data: SpeciesAbilityPoolCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> SpeciesAbilityPoolReadDTO:
    require_permission(user, "species.update")
    result = await services.add_ability_to_species(session, species_id, data)
    await session.commit()
    return result


@ability_pool_router.delete(
    "/{species_id}/abilities/{ability_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_species_ability(
    species_id: uuid.UUID,
    ability_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> None:
    require_permission(user, "species.update")
    await services.remove_ability_from_species(session, species_id, ability_id)
    await session.commit()
