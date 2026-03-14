# Evolution and Breeding

Evolution transforms a creature into a new species. Breeding produces eggs that hatch into new creatures. Both systems share stat calculation logic and modify `player_creatures` records, but they operate through separate modules with distinct rules.

## Evolution Triggers

Every evolution path is a row in the `evolution_triggers` table. One species can have multiple paths (e.g., Eevee evolves into five different forms).

```python
# src/modules/evolution/models.py

class EvolutionTrigger(SAModel):
    __tablename__ = "evolution_triggers"
    __table_args__ = (UniqueConstraint("from_species_id", "to_species_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    from_species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="CASCADE"),
        index=True,
    )
    to_species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="CASCADE"),
    )
    trigger_type: Mapped[EvolutionTriggerType] = mapped_column(...)
    trigger_value: Mapped[int | None] = mapped_column(Integer)
    trigger_item_slug: Mapped[str | None] = mapped_column(String(50))
    time_period: Mapped[TimePeriod | None] = mapped_column(...)
```

The `UNIQUE(from_species_id, to_species_id)` constraint guarantees one trigger definition per species pair.

### Trigger Types

```python
# src/modules/evolution/constants.py

class EvolutionTriggerType(StrEnum):
    LEVEL = "level"
    ITEM = "item"
    TRADE = "trade"
    HAPPINESS = "happiness"
    TIME_OF_DAY = "time_of_day"
```

| Type | Condition | `trigger_value` | `trigger_item_slug` | `time_period` |
|------|-----------|-----------------|---------------------|---------------|
| `LEVEL` | `creature.level >= trigger_value` | Required (e.g., 16) | -- | -- |
| `ITEM` | Item slug matches `trigger_item_slug` | -- | Required (e.g., `"fire-stone"`) | -- |
| `TRADE` | Creature is being traded | -- | -- | -- |
| `HAPPINESS` | `creature.happiness >= trigger_value` | Required (default 220) | -- | -- |
| `TIME_OF_DAY` | Happiness threshold met + time period matches | Required | -- | Required (`dawn`, `day`, `dusk`, `night`) |

### Eligibility Check

The service runs a match statement over trigger types. Each branch returns `(bool, str)` -- eligible and reason.

```python
# src/modules/evolution/services.py

def _check_trigger_eligibility(
    creature: "PlayerCreature",
    trigger: "EvolutionTrigger",
    item_slug: str | None,
) -> tuple[bool, str]:
    match trigger.trigger_type:
        case EvolutionTriggerType.LEVEL:
            return _check_level_trigger(creature.level, trigger.trigger_value or 0)
        case EvolutionTriggerType.ITEM:
            return _check_item_trigger(trigger.trigger_item_slug or "", item_slug)
        case EvolutionTriggerType.TRADE:
            return _check_trade_trigger()
        case EvolutionTriggerType.HAPPINESS:
            return _check_happiness_trigger(creature.happiness, trigger.trigger_value or 0)
        case EvolutionTriggerType.TIME_OF_DAY:
            return _check_time_of_day_trigger(
                creature.happiness,
                trigger.trigger_value or 0,
                trigger.time_period.value if trigger.time_period else "",
            )
```

Time periods are defined in `src/core/constants.py`:

| Period | UTC hours |
|--------|-----------|
| `dawn` | 06:00 -- 09:59 |
| `day` | 10:00 -- 17:59 |
| `dusk` | 18:00 -- 20:59 |
| `night` | 21:00 -- 05:59 |

## Stat Recalculation After Evolution

Evolution changes the `species_id` on a `PlayerCreature` and recalculates all six stats using the new species' base stats. IVs, EVs, nature, level, and moves stay the same.

```python
# src/modules/evolution/services.py (inside evolve())

stats = calculate_all_stats(new_species, creature.level, creature.nature, ivs, evs)

# HP preservation
new_max_hp = stats["max_hp"]
new_current_hp = max(1, round(old_current_hp / old_max_hp * new_max_hp))
```

HP preserves the percentage ratio. A creature at 50% HP before evolution stays at 50% HP after. The `max(1, ...)` guard prevents zero HP.

For item-triggered evolutions, the item is consumed from the player's inventory before stats are recalculated.

## Evolution API

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/v1/player-creatures/{id}/evolution-options` | List available evolutions with eligibility status |
| `POST` | `/v1/player-creatures/{id}/evolve` | Execute evolution (body: `to_species_id`, optional `item_slug`) |

The `GET` endpoint returns a list of `EvolutionOptionDTO` objects. Each includes `is_eligible` and a human-readable `reason` string.

## Breeding Overview

Breeding takes two compatible parent creatures and produces an `Egg`. The egg hatches into a new creature after accumulating enough walking steps.

Two breeding modes exist:

- **Off-chain**: Costs TOKECOIN. Egg is created immediately.
- **On-chain**: Costs TON via smart contract. Creates a `BreedingRequest` that must be confirmed with a transaction hash.

## Egg Groups and Compatibility

```python
# src/modules/breeding/constants.py

class EggGroup(StrEnum):
    MONSTER = "monster"
    WATER1 = "water1"
    WATER2 = "water2"
    WATER3 = "water3"
    BUG = "bug"
    FLYING = "flying"
    FIELD = "field"
    FAIRY = "fairy"
    GRASS = "grass"
    HUMAN_LIKE = "human_like"
    MINERAL = "mineral"
    AMORPHOUS = "amorphous"
    DITTO = "ditto"
    DRAGON = "dragon"
    UNDISCOVERED = "undiscovered"
```

Compatibility rules enforced by `_check_egg_group_compatibility` in `src/modules/breeding/services.py`:

| Rule | Check |
|------|-------|
| Cannot breed with itself | `creature1.id != creature2.id` |
| Undiscovered blocks breeding | Either parent in `undiscovered` group fails |
| Two Ditto cannot breed | Both parents in `ditto` group fails |
| Gender requirement | Non-Ditto pairs must be opposite gender |
| Egg group overlap | Non-Ditto pairs must share at least one egg group |
| Ditto bypasses | Ditto breeds with any non-Undiscovered species regardless of gender or egg group |

### Breed Count and Cooldowns

Each creature has a `CreatureBreedingInfo` record tracking `breed_count`, `generation`, `last_breed_time`, and `pending_breed`.

```python
# src/modules/player_creatures/constants.py

MAX_BREED_COUNT: int = 7
```

```python
# src/modules/breeding/constants.py

COOLDOWN_BY_GENERATION: dict[int, int] = {
    0: 300,       # 5 minutes
    1: 3600,      # 1 hour
    2: 3600,
    3: 3600,
    4: 3600,
}
DEFAULT_COOLDOWN_SECONDS: int = 86_400  # 24 hours (gen 5+)
```

A creature with `breed_count >= 7` cannot breed again. Cooldown is enforced between consecutive breeds and varies by generation.

## Offspring Determination

```python
# src/modules/breeding/services.py

def _determine_offspring_species_id(
    species1, species2, creature1, creature2,
) -> uuid.UUID:
    # If one parent is Ditto, offspring is the non-Ditto species
    # Otherwise, offspring is the female parent's species
```

| Scenario | Offspring species |
|----------|-------------------|
| One parent is Ditto | Non-Ditto parent's species |
| Both non-Ditto | Female parent's species |

## Inheritance

### IVs and Nature

IVs are randomly rolled at hatch via `_roll_ivs()`. Nature is randomly assigned via `_pick_random_nature()`. Each IV ranges from 0 to 31.

### Gender

Gender is determined from the species' `gender_ratio` field:

| `gender_ratio` value | Result |
|----------------------|--------|
| `None` | Genderless |
| `0` | Always male |
| `>= 8` | Always female |
| `1-7` | `ratio/8` chance of female |

### Moves

Inherited moves are stored as a JSONB list of move slugs in the `Egg.inherited_moves` column. At hatch, the creature receives level-1 moves plus any inherited egg moves.

### Shiny

Shiny status is rolled at hatch. Base rate is 1/4096 (`SHINY_RATE_BASE` in `src/modules/player_creatures/constants.py`).

## Egg Hatching

Eggs track progress via `current_steps` and `required_steps`. The `required_steps` value comes from the offspring species' `hatch_steps` attribute.

```python
# src/modules/breeding/services.py

async def add_steps(session, egg_id, character_id, steps) -> EggReadDTO:
    egg.current_steps = min(egg.current_steps + steps, egg.required_steps)
```

Steps are capped at `required_steps`. Maximum steps per request is 10,000 (`MAX_STEPS_PER_REQUEST`).

When `current_steps >= required_steps`, the egg can be hatched:

```python
# src/modules/breeding/services.py (inside hatch_egg())

creature = await _create_hatched_creature(session, species, character_id, generation)
await _auto_add_to_party(session, character_id, creature.id)

egg.hatched_at = datetime.now(UTC)
egg.hatched_creature_id = creature.id
```

Hatched creatures start at level 1 with happiness 120 (`HAPPINESS_HATCHED`). Generation is `max(parent_generations) + 1`. The creature auto-joins the party if fewer than 6 slots are occupied.

## On-Chain Breeding

On-chain breeding targets NFT creatures and uses a TON smart contract for payment.

### Fee Formula

```python
# src/modules/breeding/services.py

def _calculate_on_chain_fee(breed_count1: int, breed_count2: int) -> int:
    max_count = max(breed_count1, breed_count2)
    base: int = settings.ton.base_breeding_fee_nanoton  # 500_000_000 (0.5 TON)
    multiplier: int = 2**max_count
    return base * multiplier
```

| Max breed count | Fee (TON) |
|-----------------|-----------|
| 0 | 0.50 |
| 1 | 1.00 |
| 2 | 2.00 |
| 3 | 4.00 |
| 4 | 8.00 |
| 5 | 16.00 |
| 6 | 32.00 |

The fee doubles with each breed of the more-bred parent.

### Request Lifecycle

```
POST /breed/on-chain  -->  PENDING  -->  POST /breed/confirm (tx_hash)  -->  COMPLETED
                                    -->  POST /breed/cancel              -->  CANCELLED
```

While a request is `PENDING`, both parent creatures have `pending_breed = True` and cannot be used in other breeds.

```python
# src/modules/breeding/constants.py

class BreedingRequestStatus(StrEnum):
    PENDING = "pending"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
```

## Breeding API

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/v1/breeding/compatibility` | Check compatibility (query: `parent1_id`, `parent2_id`) |
| `POST` | `/v1/breeding/breed` | Off-chain breed (costs TOKECOIN) |
| `GET` | `/v1/breeding/eggs` | List unhatched eggs (paginated) |
| `GET` | `/v1/breeding/eggs/{egg_id}` | Get single egg with progress |
| `POST` | `/v1/breeding/eggs/{egg_id}/steps` | Add walking steps (query: `steps`, 1-10000) |
| `POST` | `/v1/breeding/eggs/{egg_id}/hatch` | Hatch a ready egg (201) |
| `POST` | `/v1/breeding/breed/on-chain` | Create on-chain breeding request |
| `POST` | `/v1/breeding/breed/confirm` | Confirm with transaction hash |
| `POST` | `/v1/breeding/breed/cancel` | Cancel pending request |
| `GET` | `/v1/breeding/breed/fee-table` | Get fee table (no auth) |
| `GET` | `/v1/breeding/breed/requests` | List breeding requests (filter by status) |

## See Also

- [Game Economy](./game-economy.md) -- currency costs for breeding and evolution
- [Module Pattern](./module-pattern.md) -- how evolution and breeding modules are structured
- [Database](./database.md) -- JSONB usage for `inherited_moves`, transaction boundaries
- [Spec: Evolution System](../../../specs/workflow-04-evolution.md)
- [Spec: Breeding System](../../../specs/workflow-05-breeding.md)
