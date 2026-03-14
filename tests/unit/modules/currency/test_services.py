import uuid
from typing import TYPE_CHECKING

import pytest

from src.core.exceptions import ValidationError
from src.modules.auth.models import User
from src.modules.characters.models import PlayerCharacter
from src.modules.currency import services
from src.modules.currency.dto import CurrencyOperationDTO

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

# ── Helpers ───────────────────────────────────────────────


async def _seed_character(session: AsyncSession) -> PlayerCharacter:
    user = User(id=uuid.uuid4(), wallet_addresses=[])
    session.add(user)
    await session.flush()

    character = PlayerCharacter(
        user_id=user.id,
        display_name=f"Hero_{uuid.uuid4().hex[:8]}",
        x=0,
        y=0,
    )
    session.add(character)
    await session.flush()
    return character


def _op(character_id: uuid.UUID, currency_code: str, amount: int, reason: str) -> CurrencyOperationDTO:
    return CurrencyOperationDTO(
        character_id=character_id,
        currency_code=currency_code,
        amount=amount,
        reason=reason,
    )


# ── Test 1: Credit creates account ───────────────────────


async def test_credit_creates_account(session: AsyncSession) -> None:
    """First credit to a character+currency creates a new account with the credited balance."""
    character = await _seed_character(session)

    await services.credit(session, _op(character.id, "GOLD", 100, "TEST"))
    balance = await services.get_balance(session, character.id, "GOLD")

    assert balance == 100


# ── Test 2: Credit increases balance ─────────────────────


async def test_credit_increases_balance(session: AsyncSession) -> None:
    """Subsequent credits increase existing account balance."""
    character = await _seed_character(session)

    await services.credit(session, _op(character.id, "GOLD", 100, "TEST1"))
    await services.credit(session, _op(character.id, "GOLD", 50, "TEST2"))
    balance = await services.get_balance(session, character.id, "GOLD")

    assert balance == 150


# ── Test 3: Credit negative amount raises ─────────────────


async def test_credit_negative_amount_raises(session: AsyncSession) -> None:
    """Credit must be positive."""
    character = await _seed_character(session)

    with pytest.raises(ValidationError, match="Credit amount must be positive"):
        await services.credit(session, _op(character.id, "GOLD", -10, "TEST"))


# ── Test 4: Debit decreases balance ──────────────────────


async def test_debit_decreases_balance(session: AsyncSession) -> None:
    """Debit decreases account balance correctly."""
    character = await _seed_character(session)

    await services.credit(session, _op(character.id, "GOLD", 100, "SETUP"))
    await services.debit(session, _op(character.id, "GOLD", 30, "PURCHASE"))
    balance = await services.get_balance(session, character.id, "GOLD")

    assert balance == 70


# ── Test 5: Debit insufficient funds ─────────────────────


async def test_debit_insufficient_funds(session: AsyncSession) -> None:
    """Raises ValidationError when balance is less than debit amount."""
    character = await _seed_character(session)

    await services.credit(session, _op(character.id, "GOLD", 50, "SETUP"))
    with pytest.raises(ValidationError, match="Insufficient funds"):
        await services.debit(session, _op(character.id, "GOLD", 100, "PURCHASE"))


# ── Test 6: Debit no account ─────────────────────────────


async def test_debit_no_account(session: AsyncSession) -> None:
    """Raises ValidationError when no account exists for the currency."""
    character = await _seed_character(session)

    with pytest.raises(ValidationError, match="No currency account found"):
        await services.debit(session, _op(character.id, "GOLD", 10, "PURCHASE"))


# ── Test 7: Get balance no account returns zero ──────────


async def test_get_balance_no_account_returns_zero(session: AsyncSession) -> None:
    """Returns 0 when no account exists (not an error)."""
    character = await _seed_character(session)

    balance = await services.get_balance(session, character.id, "GOLD")

    assert balance == 0


# ── Test 8: Get all balances ─────────────────────────────


async def test_get_all_balances(session: AsyncSession) -> None:
    """Returns all currency balances for a character."""
    character = await _seed_character(session)

    await services.credit(session, _op(character.id, "GOLD", 100, "SETUP"))
    await services.credit(session, _op(character.id, "TOKECOIN", 200, "SETUP"))
    balances = await services.get_all_balances(session, character.id)

    balance_map = {b.currency_code: b.balance for b in balances}
    assert balance_map["GOLD"] == 100
    assert balance_map["TOKECOIN"] == 200


# ── Test 9: Transfer atomic ──────────────────────────────


async def test_transfer_atomic(session: AsyncSession) -> None:
    """Transfer debits sender and credits receiver atomically."""
    sender = await _seed_character(session)
    receiver = await _seed_character(session)

    await services.credit(session, _op(sender.id, "GOLD", 200, "SETUP"))
    await services.transfer(session, sender.id, receiver.id, "GOLD", 75, "TRADE")

    assert await services.get_balance(session, sender.id, "GOLD") == 125
    assert await services.get_balance(session, receiver.id, "GOLD") == 75


# ── Test 10: Transfer insufficient funds ─────────────────


async def test_transfer_insufficient_funds(session: AsyncSession) -> None:
    """Transfer fails if sender has insufficient funds."""
    sender = await _seed_character(session)
    receiver = await _seed_character(session)

    await services.credit(session, _op(sender.id, "GOLD", 50, "SETUP"))
    with pytest.raises(ValidationError, match="Insufficient funds"):
        await services.transfer(session, sender.id, receiver.id, "GOLD", 100, "TRADE")


# ── Test 11: Get transaction history with account ──────


async def test_get_history_with_account(session: AsyncSession) -> None:
    """Returns transactions and count when account exists."""
    character = await _seed_character(session)

    await services.credit(session, _op(character.id, "GOLD", 100, "SETUP"))
    await services.credit(session, _op(character.id, "GOLD", 50, "BONUS"))
    await services.debit(session, _op(character.id, "GOLD", 25, "BUY"))

    items, total = await services.get_transaction_history(session, character.id, "GOLD", limit=10, offset=0)

    assert total == 3
    assert len(items) == 3


# ── Test 12: Get transaction history without account ───


async def test_get_history_no_account(session: AsyncSession) -> None:
    """Returns empty list and zero total when no account exists."""
    character = await _seed_character(session)

    items, total = await services.get_transaction_history(session, character.id, "GOLD", limit=10, offset=0)

    assert items == []
    assert total == 0


# ── Test 13: Debit with amount <= 0 raises ──────────────


async def test_debit_zero_amount_raises(session: AsyncSession) -> None:
    """Debit amount must be positive; zero raises ValidationError."""
    character = await _seed_character(session)

    with pytest.raises(ValidationError, match="Debit amount must be positive"):
        await services.debit(session, _op(character.id, "GOLD", 0, "TEST"))


async def test_debit_negative_amount_raises(session: AsyncSession) -> None:
    """Debit amount must be positive; negative raises ValidationError."""
    character = await _seed_character(session)

    with pytest.raises(ValidationError, match="Debit amount must be positive"):
        await services.debit(session, _op(character.id, "GOLD", -5, "TEST"))
