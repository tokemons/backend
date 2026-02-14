# Currency System

## Overview

Multi-currency off-chain economy. Two primary currencies: GOLD (general) and TOKECOIN (utility token). Account-per-character-per-currency with full transaction audit trail. Non-negative balance constraint enforced at the database level. All starting balances, reward amounts, and cost values are configurable via environment variables rather than hardcoded constants.

## Domain Entities

### CurrencyAccount

**Table**: `currency_accounts`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| owner_character_id | UUID | FK(player_characters.id) CASCADE, indexed |
| currency_code | String(16) | NOT NULL |
| balance | Integer | default=0, CHECK(balance >= 0) |
| created_at | DateTime | auto |
| updated_at | DateTime | auto |

**Constraints**:
- UNIQUE(owner_character_id, currency_code)

### CurrencyTransaction

**Table**: `currency_transactions`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| account_id | UUID | FK(currency_accounts.id) CASCADE, indexed |
| amount | Integer | NOT NULL (positive=credit, negative=debit) |
| reason | String(50) | NOT NULL |
| reference_type | String(50) | nullable |
| reference_id | UUID | nullable |
| created_at | DateTime | auto |

### TOKECOIN Constants (all configurable via env)

**Starting Balance** (env: `ECONOMY__STARTING_TOKECOIN`):
- Default: 500

**Starting GOLD** (env: `ECONOMY__STARTING_GOLD`):
- Default: 500

**Costs** (env prefix: `ECONOMY__COST__*`):

| Constant | Default | Env Variable | Notes |
|----------|---------|--------------|-------|
| BREEDING_BASE | 100 | `ECONOMY__COST__BREEDING_BASE` | Scales: BASE * 2^(rarity_sum - 2) |
| EVOLUTION_BASE | 50 | `ECONOMY__COST__EVOLUTION_BASE` | Scales: BASE * stage |
| TOURNAMENT_ENTRY | 100 | `ECONOMY__COST__TOURNAMENT_ENTRY` | |
| CRAFT_COMMON | 10 | `ECONOMY__COST__CRAFT_COMMON` | |
| CRAFT_UNCOMMON | 25 | `ECONOMY__COST__CRAFT_UNCOMMON` | |
| CRAFT_RARE | 50 | `ECONOMY__COST__CRAFT_RARE` | |
| CRAFT_EPIC | 100 | `ECONOMY__COST__CRAFT_EPIC` | |
| CRAFT_LEGENDARY | 250 | `ECONOMY__COST__CRAFT_LEGENDARY` | |
| MARKETPLACE_FEE_PERCENT | 5% | `ECONOMY__COST__MARKETPLACE_FEE_PERCENT` | max(1, sale_price * pct / 100) |
| MOVE_RELEARN | 20 | `ECONOMY__COST__MOVE_RELEARN` | |
| NAME_CHANGE | 50 | `ECONOMY__COST__NAME_CHANGE` | |

**Rewards** (env prefix: `ECONOMY__REWARD__*`):

| Constant | Default | Env Variable |
|----------|---------|--------------|
| PVP_VICTORY | 10 | `ECONOMY__REWARD__PVP_VICTORY` |
| PVE_COMPLETION | 5 | `ECONOMY__REWARD__PVE_COMPLETION` |
| QUEST_REWARD | 20 (base) | `ECONOMY__REWARD__QUEST_REWARD` |
| DAILY_CHALLENGE | 15 | `ECONOMY__REWARD__DAILY_CHALLENGE` |
| WEEKLY_CHALLENGE | 100 | `ECONOMY__REWARD__WEEKLY_CHALLENGE` |
| TOURNAMENT_1ST | 500 | `ECONOMY__REWARD__TOURNAMENT_1ST` |
| TOURNAMENT_2ND | 250 | `ECONOMY__REWARD__TOURNAMENT_2ND` |
| TOURNAMENT_3RD | 125 | `ECONOMY__REWARD__TOURNAMENT_3RD` |
| TOURNAMENT_TOP_8 | 50 | `ECONOMY__REWARD__TOURNAMENT_TOP_8` |
| ACHIEVEMENT_BRONZE | 10 | `ECONOMY__REWARD__ACHIEVEMENT_BRONZE` |
| ACHIEVEMENT_SILVER | 25 | `ECONOMY__REWARD__ACHIEVEMENT_SILVER` |
| ACHIEVEMENT_GOLD | 50 | `ECONOMY__REWARD__ACHIEVEMENT_GOLD` |
| ACHIEVEMENT_PLATINUM | 100 | `ECONOMY__REWARD__ACHIEVEMENT_PLATINUM` |
| FIRST_CATCH_DAILY | 5 | `ECONOMY__REWARD__FIRST_CATCH_DAILY` |
| GYM_BADGE | 50 | `ECONOMY__REWARD__GYM_BADGE` |
| ELITE_FOUR_VICTORY | 200 | `ECONOMY__REWARD__ELITE_FOUR_VICTORY` |

**Scaling Formulas**:
- Breeding cost = BREEDING_BASE * 2^(rarity_sum - 2)
- Evolution cost = EVOLUTION_BASE * stage

## Business Rules

| ID | Rule |
|----|------|
| BR-CURR-001 | One account per character per currency |
| BR-CURR-002 | Balance cannot be negative (CHECK constraint) |
| BR-CURR-003 | Transactions record full audit trail with reason and reference |
| BR-CURR-004 | Account auto-created on first credit with zero initial balance |
| BR-CURR-005 | Insufficient funds raise ValidationError |
| BR-CURR-006 | Transfers are atomic (subtract then add in single transaction) |
| BR-CURR-007 | Amount must be positive for all operations |
| BR-CURR-008 | Get balance returns 0 if account does not exist |
| BR-CURR-009 | New characters start with configurable TOKECOIN and GOLD balances (env: ECONOMY__STARTING_*) |
| BR-CURR-010 | Breeding cost scales exponentially: BASE * 2^(rarity_sum - 2) |
| BR-CURR-011 | Evolution cost scales linearly: BASE * stage |
| BR-CURR-012 | Marketplace fee: max(1, sale_price * fee_percent / 100) |
| BR-CURR-013 | All cost and reward values configurable via environment variables; defaults used when not set |

## User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-CURR-001 | As a player, I want to see all my currency balances | Returns balances for all currencies the character holds |
| US-CURR-002 | As a player, I want to see balance for a specific currency | Single currency lookup; returns 0 if no account exists |
| US-CURR-003 | As a player, I want to view my transaction history | Paginated audit trail with reason and reference data |
| US-CURR-004 | As a player, I want to earn tokeCOIN from battles and quests | Automated rewards credited via CurrencyService |
| US-CURR-005 | As a player, I want to spend tokeCOIN on breeding, evolution, and other game actions | Automated deductions with insufficient funds validation |

## API Endpoints

| Method | Path | Auth | Response | Description |
|--------|------|------|----------|-------------|
| GET | `/v1/currency/balance` | Required | CurrencyBalancesResponseDTO | Get all currency balances |
| GET | `/v1/currency/balance/{currency_code}` | Required | CurrencyBalanceDTO | Get balance for single currency |
| GET | `/v1/currency/history` | Required | PaginatedResponse[CurrencyTransactionReadDTO] | Transaction history (limit, offset) |

## Dependencies

- **Depends on**: core-02-characters
- **Required by**: workflow-05-breeding, workflow-07-shops-trading-auctions, workflow-08-tournaments

## Implementation Hints

- Services: `CurrencyService`, `TokeCoinOffChainService`
- Constants loaded from `EconomySettings` (Pydantic BaseSettings) with `ECONOMY__` env prefix
- DEFAULT_CURRENCY = "GOLD"
- `TokeCoinOffChainService` wraps `CurrencyService` with currency_code="TOKECOIN" for convenience
- All currency operations go through `CurrencyService` which handles account creation, balance checks, and transaction logging atomically
- Starting balances should be sufficient for several tutorial purchases (configurable, defaults increased from 100 to 500)
- All constants loaded from `EconomySettings` with `ECONOMY__` env prefix; values can be overridden per environment
