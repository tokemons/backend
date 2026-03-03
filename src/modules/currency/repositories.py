from typing import TYPE_CHECKING

from sqlalchemy import func, select

from src.modules.currency.models import CurrencyAccount, CurrencyTransaction

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession


class CurrencyAccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_account(self, character_id: uuid.UUID, currency_code: str) -> CurrencyAccount | None:
        query = select(CurrencyAccount).where(
            CurrencyAccount.owner_character_id == character_id,
            CurrencyAccount.currency_code == currency_code,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_or_create(self, character_id: uuid.UUID, currency_code: str) -> CurrencyAccount:
        account = await self.get_account(character_id, currency_code)
        if account is None:
            account = CurrencyAccount(
                owner_character_id=character_id,
                currency_code=currency_code,
                balance=0,
            )
            self._session.add(account)
            await self._session.flush()
        return account

    async def get_all_accounts(self, character_id: uuid.UUID) -> list[CurrencyAccount]:
        query = select(CurrencyAccount).where(
            CurrencyAccount.owner_character_id == character_id,
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())


class CurrencyTransactionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_history(
        self, account_id: uuid.UUID, limit: int, offset: int
    ) -> tuple[list[CurrencyTransaction], int]:
        count_query = (
            select(func.count())
            .select_from(CurrencyTransaction)
            .where(
                CurrencyTransaction.account_id == account_id,
            )
        )
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(CurrencyTransaction)
            .where(CurrencyTransaction.account_id == account_id)
            .order_by(CurrencyTransaction.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = list(result.scalars().all())

        return items, total
