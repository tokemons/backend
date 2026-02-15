# ADR-016: Breeding Fee Model

**Status**: Proposed
**Date**: 2026-02-14

## Context

On-chain breeding charges a fee in TON. The current formula uses exponential scaling based on breed count:

```python
fee = base_fee * 2^breed_count
```

Where `base_fee` is `0.5 TON` (configurable via `TON__BASE_BREEDING_FEE_NANOTON`).

The max breed count per creature is 7 (`GAME__MAX_BREED_COUNT`). This produces:

| Breed Count | Fee | Cumulative |
|-------------|-----|------------|
| 0 | 0.5 TON | 0.5 TON |
| 1 | 1.0 TON | 1.5 TON |
| 2 | 2.0 TON | 3.5 TON |
| 3 | 4.0 TON | 7.5 TON |
| 4 | 8.0 TON | 15.5 TON |
| 5 | 16.0 TON | 31.5 TON |
| 6 | 32.0 TON | 63.5 TON |
| 7 | 64.0 TON | 127.5 TON |

At current TON prices (~$5-8), the 7th breeding costs $320-$512. The cumulative cost of maxing out breeds is $637-$1,020. This may be prohibitively expensive for most players.

## Decision

**Document the current exponential model** as the initial implementation. Propose **polynomial scaling** as an alternative to be evaluated after launch based on player behavior data.

### Current Model (exponential)

```python
def calculate_breeding_fee(breed_count: int) -> int:
    """Calculate breeding fee in nanoton."""
    return settings.ton.base_breeding_fee_nanoton * (2 ** breed_count)
```

### Proposed Alternative (polynomial)

```python
def calculate_breeding_fee(breed_count: int) -> int:
    """Polynomial scaling: base * (breed_count + 1)^2"""
    return settings.ton.base_breeding_fee_nanoton * (breed_count + 1) ** 2
```

| Breed Count | Exponential | Polynomial | Polynomial Cumulative |
|-------------|-------------|------------|----------------------|
| 0 | 0.5 TON | 0.5 TON | 0.5 TON |
| 1 | 1.0 TON | 2.0 TON | 2.5 TON |
| 2 | 2.0 TON | 4.5 TON | 7.0 TON |
| 3 | 4.0 TON | 8.0 TON | 15.0 TON |
| 4 | 8.0 TON | 12.5 TON | 27.5 TON |
| 5 | 16.0 TON | 18.0 TON | 45.5 TON |
| 6 | 32.0 TON | 24.5 TON | 70.0 TON |
| 7 | 64.0 TON | 32.0 TON | 102.0 TON |

Polynomial is cheaper at high breed counts (where exponential becomes prohibitive) but more expensive at low counts (discouraging spam breeding).

### Implementation Note

The fee formula is configurable — changing it requires only modifying the `calculate_breeding_fee()` function. No migration needed. The decision can be deferred to post-launch data analysis.

## Consequences

### Positive

- Fee table is documented and transparent
- Both models are simple to implement
- Base fee is configurable via env var
- Decision on which model to use can be data-driven

### Negative

- Exponential model may price out casual players from late-game breeding
- Polynomial model may not sufficiently penalize breeding spam
- Real economic impact depends on TON price volatility

## Alternatives Considered

### Alternative A: Flat fee per breed

Same fee regardless of breed count.

Why rejected: no disincentive against mass breeding. Players could breed indefinitely at constant cost, flooding the economy with creatures.

### Alternative B: Linear scaling

`fee = base * (breed_count + 1)`

Why rejected: too gradual. The 7th breed costs only 4x the first, providing weak disincentive for late breeds.

### Alternative C: Capped exponential

Exponential up to breed 4, then flat.

Why rejected: the cap creates an inflection point where breeding suddenly becomes cheap again relative to the previous step. Polynomial scaling provides a smoother curve.
