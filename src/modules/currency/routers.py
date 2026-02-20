from typing import Annotated

from fastapi import APIRouter, Query

from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.core.types.dto import PaginatedResponse
from src.modules.auth.dependencies import CurrentUser, DBSession
from src.modules.characters.models import PlayerCharacter
from src.modules.characters.repositories import PlayerCharacterRepository
from src.modules.currency.dto import (
    CurrencyBalanceDTO,
    CurrencyBalancesResponseDTO,
    CurrencyTransactionReadDTO,
)
from src.modules.currency.services import CurrencyService

__all__ = ("router",)

router = APIRouter(prefix="/currency", tags=["currency"])


async def _get_character(session: DBSession, user: CurrentUser) -> PlayerCharacter:
    if user.public_key is None:
        msg = "Wallet authentication required"
        raise AppValidationError(msg)
    repo = PlayerCharacterRepository(session)
    character = await repo.get_by_user_id(user.public_key)
    if character is None:
        msg = "Character not found"
        raise NotFoundError(msg)
    return character


@router.get("/balance")
async def get_all_balances(
    user: CurrentUser,
    session: DBSession,
) -> CurrencyBalancesResponseDTO:
    """Get all currency balances for the current user's character."""
    character = await _get_character(session, user)
    service = CurrencyService(session)
    balances = await service.get_all_balances(character.id)
    return CurrencyBalancesResponseDTO(balances=balances)


@router.get("/balance/{currency_code}")
async def get_balance(
    currency_code: str,
    user: CurrentUser,
    session: DBSession,
) -> CurrencyBalanceDTO:
    """Get balance for a specific currency."""
    character = await _get_character(session, user)
    service = CurrencyService(session)
    balance = await service.get_balance(character.id, currency_code)
    return CurrencyBalanceDTO(currency_code=currency_code, balance=balance)


@router.get("/history")
async def get_transaction_history(
    user: CurrentUser,
    session: DBSession,
    currency_code: Annotated[str, Query(max_length=16)] = "GOLD",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[CurrencyTransactionReadDTO]:
    """Get paginated transaction history for the current user's character."""
    character = await _get_character(session, user)
    service = CurrencyService(session)

    items, total = await service.get_transaction_history(character.id, currency_code, limit, offset)
    return PaginatedResponse.create(items=items, total=total, limit=limit, offset=offset)
