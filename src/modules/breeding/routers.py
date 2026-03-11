import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.breeding import services
from src.modules.breeding.constants import BreedingRequestStatus
from src.modules.breeding.dto import (
    BreedingFeeTableDTO,
    BreedingRequestReadDTO,
    BreedRequestDTO,
    CancelBreedDTO,
    CompatibilityResultDTO,
    ConfirmBreedDTO,
    EggReadDTO,
    HatchResultDTO,
    OnChainBreedRequestDTO,
)
from src.modules.characters.services import get_character_for_user

breeding_router = APIRouter(prefix="/breeding", tags=["breeding"], route_class=AuthAwareDishkaRoute)


@breeding_router.get("/compatibility")
async def check_compatibility(
    parent1_id: uuid.UUID,
    parent2_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> CompatibilityResultDTO:
    character = await get_character_for_user(session, user)
    return await services.check_compatibility(session, parent1_id, parent2_id, character.id)


@breeding_router.post("/breed")
async def breed_off_chain(
    data: BreedRequestDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> EggReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.breed_off_chain(session, data.parent1_id, data.parent2_id, character.id)
    await session.commit()
    return result


@breeding_router.get("/eggs")
async def list_eggs(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[EggReadDTO]:
    character = await get_character_for_user(session, user)
    result = await services.list_eggs(session, character.id, limit, offset)
    return PaginatedResponse.create(items=list(result.items), total=result.total, limit=limit, offset=offset)


@breeding_router.get("/eggs/{egg_id}")
async def get_egg(
    egg_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> EggReadDTO:
    character = await get_character_for_user(session, user)
    return await services.get_egg(session, egg_id, character.id)


@breeding_router.post("/eggs/{egg_id}/steps")
async def add_steps(
    egg_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    steps: Annotated[int, Query(ge=1, le=10000)],
) -> EggReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.add_steps(session, egg_id, character.id, steps)
    await session.commit()
    return result


@breeding_router.post("/eggs/{egg_id}/hatch", status_code=201)
async def hatch_egg(
    egg_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> HatchResultDTO:
    character = await get_character_for_user(session, user)
    result = await services.hatch_egg(session, egg_id, character.id)
    await session.commit()
    return result


@breeding_router.post("/breed/on-chain")
async def create_on_chain_request(
    data: OnChainBreedRequestDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> BreedingRequestReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.create_on_chain_request(session, data.sire_creature_id, data.dam_creature_id, character.id)
    await session.commit()
    return result


@breeding_router.post("/breed/confirm")
async def confirm_on_chain_breed(
    data: ConfirmBreedDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> BreedingRequestReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.confirm_on_chain_breed(session, data.request_id, data.tx_hash, character.id)
    await session.commit()
    return result


@breeding_router.post("/breed/cancel")
async def cancel_on_chain_breed(
    data: CancelBreedDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> BreedingRequestReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.cancel_on_chain_breed(session, data.request_id, character.id)
    await session.commit()
    return result


@breeding_router.get("/breed/fee-table")
async def get_fee_table() -> BreedingFeeTableDTO:
    return services.get_fee_table()


@breeding_router.get("/breed/requests")
async def list_requests(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    status: BreedingRequestStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[BreedingRequestReadDTO]:
    character = await get_character_for_user(session, user)
    result = await services.list_requests(session, character.id, status, limit, offset)
    return PaginatedResponse.create(items=list(result.items), total=result.total, limit=limit, offset=offset)
