import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import ValidationError
from src.modules.currency.dto import CurrencyBalanceDTO, CurrencyTransactionReadDTO
from src.modules.currency.models import CurrencyTransaction
from src.modules.currency.repositories import CurrencyAccountRepository, CurrencyTransactionRepository


class CurrencyService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._account_repo = CurrencyAccountRepository(session)
        self._tx_repo = CurrencyTransactionRepository(session)

    async def credit(
        self,
        character_id: uuid.UUID,
        currency_code: str,
        amount: int,
        reason: str,
        reference_type: str | None = None,
        reference_id: uuid.UUID | None = None,
    ) -> None:
        if amount <= 0:
            msg = "Credit amount must be positive"
            raise ValidationError(msg)

        account = await self._account_repo.get_or_create(character_id, currency_code)
        account.balance += amount

        transaction = CurrencyTransaction(
            account_id=account.id,
            amount=amount,
            reason=reason,
            reference_type=reference_type,
            reference_id=reference_id,
        )
        self._session.add(transaction)
        await self._session.flush()

    async def debit(
        self,
        character_id: uuid.UUID,
        currency_code: str,
        amount: int,
        reason: str,
        reference_type: str | None = None,
        reference_id: uuid.UUID | None = None,
    ) -> None:
        if amount <= 0:
            msg = "Debit amount must be positive"
            raise ValidationError(msg)

        account = await self._account_repo.get_account(character_id, currency_code)
        if account is None:
            msg = "No currency account found"
            raise ValidationError(msg)

        if account.balance < amount:
            msg = "Insufficient funds"
            raise ValidationError(msg)

        account.balance -= amount

        transaction = CurrencyTransaction(
            account_id=account.id,
            amount=-amount,
            reason=reason,
            reference_type=reference_type,
            reference_id=reference_id,
        )
        self._session.add(transaction)
        await self._session.flush()

    async def get_balance(self, character_id: uuid.UUID, currency_code: str) -> int:
        account = await self._account_repo.get_account(character_id, currency_code)
        if account is None:
            return 0
        return account.balance

    async def get_all_balances(self, character_id: uuid.UUID) -> list[CurrencyBalanceDTO]:
        accounts = await self._account_repo.get_all_accounts(character_id)
        return [CurrencyBalanceDTO(currency_code=acc.currency_code, balance=acc.balance) for acc in accounts]

    async def get_transaction_history(
        self,
        character_id: uuid.UUID,
        currency_code: str,
        limit: int,
        offset: int,
    ) -> tuple[list[CurrencyTransactionReadDTO], int]:
        account = await self._account_repo.get_account(character_id, currency_code)
        if account is None:
            return [], 0
        items, total = await self._tx_repo.get_history(account.id, limit, offset)
        return [CurrencyTransactionReadDTO.model_validate(tx) for tx in items], total

    async def transfer(
        self,
        from_id: uuid.UUID,
        to_id: uuid.UUID,
        currency_code: str,
        amount: int,
        reason: str,
    ) -> None:
        await self.debit(from_id, currency_code, amount, f"TRANSFER_OUT:{reason}")
        await self.credit(
            to_id,
            currency_code,
            amount,
            f"TRANSFER_IN:{reason}",
            reference_type="transfer",
            reference_id=from_id,
        )
