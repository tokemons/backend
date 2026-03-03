from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import ValidationError as AppValidationError
from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.characters import services as character_services
from src.modules.characters.dto import PlayerCharacterReadDTO
from src.modules.currency import services
from src.modules.currency.dto import (
    CurrencyBalanceDTO,
    CurrencyBalancesResponseDTO,
    CurrencyTransactionReadDTO,
)

__all__ = ("router",)

router = APIRouter(prefix="/currency", tags=["currency"], route_class=AuthAwareDishkaRoute)


async def _require_character(user: User, session: AsyncSession) -> PlayerCharacterReadDTO:
    if user.public_key is None:
        msg = "Wallet authentication required"
        raise AppValidationError(msg)
    return await character_services.get_my_character(session, user.public_key)


@router.get("/balance")
async def get_all_balances(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> CurrencyBalancesResponseDTO:
    """Get all currency balances for the current user's character."""
    character = await _require_character(user, session)
    balances = await services.get_all_balances(session, character.id)
    return CurrencyBalancesResponseDTO(balances=balances)


@router.get("/balance/{currency_code}")
async def get_balance(
    currency_code: str,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> CurrencyBalanceDTO:
    """Get balance for a specific currency."""
    character = await _require_character(user, session)
    balance = await services.get_balance(session, character.id, currency_code)
    return CurrencyBalanceDTO(currency_code=currency_code, balance=balance)


@router.get("/history")
async def get_transaction_history(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    currency_code: Annotated[str, Query(max_length=16)] = "GOLD",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[CurrencyTransactionReadDTO]:
    """Get paginated transaction history for the current user's character."""
    character = await _require_character(user, session)

    items, total = await services.get_transaction_history(session, character.id, currency_code, limit, offset)
    return PaginatedResponse.create(items=items, total=total, limit=limit, offset=offset)
