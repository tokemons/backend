import uuid
from datetime import datetime

from src.core.types.dto import BaseDTO


class CurrencyBalanceDTO(BaseDTO):
    currency_code: str
    balance: int


class CurrencyBalancesResponseDTO(BaseDTO):
    balances: list[CurrencyBalanceDTO]


class CurrencyOperationDTO(BaseDTO):
    character_id: uuid.UUID
    currency_code: str
    amount: int
    reason: str
    reference_type: str | None = None
    reference_id: uuid.UUID | None = None


class CurrencyTransactionReadDTO(BaseDTO):
    id: uuid.UUID
    account_id: uuid.UUID
    amount: int
    reason: str
    reference_type: str | None
    reference_id: uuid.UUID | None
    created_at: datetime
