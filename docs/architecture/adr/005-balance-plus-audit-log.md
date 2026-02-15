# ADR-005: Balance Field + Audit Log

**Status**: Accepted
**Date**: 2026-02-14

## Context

Currency accounts need both a current balance and a transaction history. Two approaches exist:

1. **Stored balance + audit log**: maintain a `balance` field on `currency_accounts` and log every change as a `currency_transaction` row
2. **Derived balance**: calculate `SUM(amount)` from `currency_transactions` table on every read

## Decision

Store a `balance` field on `currency_accounts` and log every change as a `currency_transaction` row. Both updates happen atomically in the same flush/transaction.

```python
async def credit(self, character_id: UUID, currency: str, amount: int, reason: str) -> None:
    account = await self._repo.get_or_create(character_id, currency)
    account.balance += amount
    self._session.add(account)
    await self._session.flush()

    tx = CurrencyTransaction(account_id=account.id, amount=amount, reason=reason)
    self._session.add(tx)
    await self._session.flush()
```

### Database Constraint

```sql
ALTER TABLE currency_accounts ADD CONSTRAINT currency_accounts_balance_check CHECK (balance >= 0);
```

This prevents negative balances atomically at the database level, without application-level race conditions.

## Consequences

### Positive

- **O(1) balance reads**: no aggregation query, just read the `balance` column
- **Database-level integrity**: `CHECK(balance >= 0)` prevents overdraft atomically
- **Full audit trail**: `currency_transactions` table provides complete history independently
- **Performance at scale**: `SUM()` over millions of transactions would be slow; stored balance is constant-time

### Negative

- **Potential drift**: balance and `SUM(transactions)` could theoretically diverge
- **Dual updates**: every currency operation must update both `balance` and create a `transaction` row

### Drift Mitigation

1. All operations go through `CurrencyService`, which updates both atomically
2. Both updates happen in the same `flush()` / transaction
3. A periodic reconciliation job can verify `balance == SUM(amount)` if needed

## Alternatives Considered

### Alternative A: Derive balance from SUM(amount)

No `balance` field. Calculate balance by summing all transactions.

Why rejected:
- `SUM()` query gets slower as transaction history grows (O(n) per read)
- Balance check is needed on every spend operation (battles, shops, breeding, tournaments)
- Cannot use `CHECK(balance >= 0)` constraint — race conditions between concurrent transactions
- Preventing overdraft requires `SELECT ... FOR UPDATE` + `SUM()` on every debit

### Alternative B: Stored balance only (no audit log)

Keep `balance` field but don't log individual transactions.

Why rejected: no audit trail. Cannot answer "where did 500 gold go?" or reconcile disputes. Transaction history is essential for debugging economy issues and detecting exploits.

### Alternative C: Event sourcing for currency

Store immutable transaction events, derive balance from event replay.

Why rejected: same O(n) read performance as Alternative A. Event sourcing is useful when you need to reconstruct arbitrary past states, but currency balance only needs the current value. Snapshots could mitigate the read cost but add complexity.
