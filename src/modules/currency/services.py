from typing import TYPE_CHECKING

from src.core.exceptions import ValidationError
from src.modules.currency.dto import CurrencyBalanceDTO, CurrencyOperationDTO, CurrencyTransactionReadDTO
from src.modules.currency.models import CurrencyTransaction
from src.modules.currency.repositories import CurrencyAccountRepository, CurrencyTransactionRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession


async def credit(session: AsyncSession, op: CurrencyOperationDTO) -> None:
    if op.amount <= 0:
        msg = "Credit amount must be positive"
        raise ValidationError(msg)

    account_repo = CurrencyAccountRepository(session)
    account = await account_repo.get_or_create(op.character_id, op.currency_code)
    account.balance += op.amount

    transaction = CurrencyTransaction(
        account_id=account.id,
        amount=op.amount,
        reason=op.reason,
        reference_type=op.reference_type,
        reference_id=op.reference_id,
    )
    session.add(transaction)
    await session.flush()


async def debit(session: AsyncSession, op: CurrencyOperationDTO) -> None:
    if op.amount <= 0:
        msg = "Debit amount must be positive"
        raise ValidationError(msg)

    account_repo = CurrencyAccountRepository(session)
    account = await account_repo.get_account(op.character_id, op.currency_code)
    if account is None:
        msg = "No currency account found"
        raise ValidationError(msg)

    if account.balance < op.amount:
        msg = "Insufficient funds"
        raise ValidationError(msg)

    account.balance -= op.amount

    transaction = CurrencyTransaction(
        account_id=account.id,
        amount=-op.amount,
        reason=op.reason,
        reference_type=op.reference_type,
        reference_id=op.reference_id,
    )
    session.add(transaction)
    await session.flush()


async def get_balance(session: AsyncSession, character_id: uuid.UUID, currency_code: str) -> int:
    account_repo = CurrencyAccountRepository(session)
    account = await account_repo.get_account(character_id, currency_code)
    if account is None:
        return 0
    return account.balance


async def get_all_balances(session: AsyncSession, character_id: uuid.UUID) -> list[CurrencyBalanceDTO]:
    account_repo = CurrencyAccountRepository(session)
    accounts = await account_repo.get_all_accounts(character_id)
    return [CurrencyBalanceDTO(currency_code=acc.currency_code, balance=acc.balance) for acc in accounts]


async def get_transaction_history(
    session: AsyncSession,
    character_id: uuid.UUID,
    currency_code: str,
    limit: int,
    offset: int,
) -> tuple[list[CurrencyTransactionReadDTO], int]:
    account_repo = CurrencyAccountRepository(session)
    tx_repo = CurrencyTransactionRepository(session)
    account = await account_repo.get_account(character_id, currency_code)
    if account is None:
        return [], 0
    items, total = await tx_repo.get_history(account.id, limit, offset)
    return [CurrencyTransactionReadDTO.model_validate(tx) for tx in items], total


async def transfer(
    session: AsyncSession,
    from_character_id: uuid.UUID,
    to_character_id: uuid.UUID,
    currency_code: str,
    amount: int,
    reason: str,
) -> None:
    await debit(
        session,
        CurrencyOperationDTO(
            character_id=from_character_id,
            currency_code=currency_code,
            amount=amount,
            reason=f"TRANSFER_OUT:{reason}",
        ),
    )
    await credit(
        session,
        CurrencyOperationDTO(
            character_id=to_character_id,
            currency_code=currency_code,
            amount=amount,
            reason=f"TRANSFER_IN:{reason}",
            reference_type="transfer",
            reference_id=from_character_id,
        ),
    )
