# Evolution and Breeding

Evolution превращает существо в новый вид. Breeding создает яйца, из которых вылупляются новые существа. Обе системы используют общую логику расчета характеристик и изменяют записи `player_creatures`, но работают через отдельные модули с различными правилами.

## Evolution Triggers

Каждый путь эволюции -- строка в таблице `evolution_triggers`. У одного вида может быть несколько путей (например, Eevee эволюционирует в пять разных форм).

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

Ограничение `UNIQUE(from_species_id, to_species_id)` гарантирует один trigger на пару видов.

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

| Тип | Условие | `trigger_value` | `trigger_item_slug` | `time_period` |
|-----|---------|-----------------|---------------------|---------------|
| `LEVEL` | `creature.level >= trigger_value` | Обязательно (напр., 16) | -- | -- |
| `ITEM` | Slug предмета совпадает с `trigger_item_slug` | -- | Обязательно (напр., `"fire-stone"`) | -- |
| `TRADE` | Существо участвует в обмене | -- | -- | -- |
| `HAPPINESS` | `creature.happiness >= trigger_value` | Обязательно (по умолч. 220) | -- | -- |
| `TIME_OF_DAY` | Порог happiness достигнут + time period совпадает | Обязательно | -- | Обязательно (`dawn`, `day`, `dusk`, `night`) |

### Eligibility Check

Сервис использует match statement по типам trigger. Каждая ветка возвращает `(bool, str)` -- eligible и причину.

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

Time periods определены в `src/core/constants.py`:

| Period | Часы UTC |
|--------|----------|
| `dawn` | 06:00 -- 09:59 |
| `day` | 10:00 -- 17:59 |
| `dusk` | 18:00 -- 20:59 |
| `night` | 21:00 -- 05:59 |

## Пересчет характеристик после Evolution

Evolution меняет `species_id` у `PlayerCreature` и пересчитывает все шесть характеристик по base stats нового вида. IVs, EVs, nature, level и moves остаются прежними.

```python
# src/modules/evolution/services.py (внутри evolve())

stats = calculate_all_stats(new_species, creature.level, creature.nature, ivs, evs)

# HP preservation
new_max_hp = stats["max_hp"]
new_current_hp = max(1, round(old_current_hp / old_max_hp * new_max_hp))
```

HP сохраняет процентное соотношение. Существо с 50% HP до эволюции останется с 50% HP после. Защита `max(1, ...)` предотвращает нулевое HP.

Для item-triggered эволюций предмет списывается из инвентаря до пересчета характеристик.

## Evolution API

| Method | Path | Описание |
|--------|------|----------|
| `GET` | `/v1/player-creatures/{id}/evolution-options` | Список доступных эволюций с eligibility status |
| `POST` | `/v1/player-creatures/{id}/evolve` | Выполнить эволюцию (body: `to_species_id`, опц. `item_slug`) |

Endpoint `GET` возвращает список `EvolutionOptionDTO`. Каждый включает `is_eligible` и читаемую строку `reason`.

## Breeding: обзор

Breeding берет двух совместимых parent creatures и создает `Egg`. Яйцо вылупляется после набора нужного числа шагов.

Два режима breeding:

- **Off-chain**: стоит TOKECOIN. Egg создается немедленно.
- **On-chain**: стоит TON через smart contract. Создает `BreedingRequest`, который нужно подтвердить transaction hash.

## Egg Groups и совместимость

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

Правила совместимости в `_check_egg_group_compatibility` (`src/modules/breeding/services.py`):

| Правило | Проверка |
|---------|----------|
| Нельзя breeding с самим собой | `creature1.id != creature2.id` |
| Undiscovered блокирует breeding | Любой parent в группе `undiscovered` -- отказ |
| Два Ditto не могут breeding | Оба parent в группе `ditto` -- отказ |
| Требование gender | Non-Ditto пары должны быть противоположного пола |
| Пересечение egg group | Non-Ditto пары должны иметь хотя бы одну общую egg group |
| Ditto обходит проверки | Ditto breeding с любым не-Undiscovered видом без учета gender и egg group |

### Breed Count и Cooldowns

У каждого существа есть запись `CreatureBreedingInfo` с полями `breed_count`, `generation`, `last_breed_time` и `pending_breed`.

```python
# src/modules/player_creatures/constants.py

MAX_BREED_COUNT: int = 7
```

```python
# src/modules/breeding/constants.py

COOLDOWN_BY_GENERATION: dict[int, int] = {
    0: 300,       # 5 минут
    1: 3600,      # 1 час
    2: 3600,
    3: 3600,
    4: 3600,
}
DEFAULT_COOLDOWN_SECONDS: int = 86_400  # 24 часа (gen 5+)
```

Существо с `breed_count >= 7` больше не может участвовать в breeding. Cooldown действует между последовательными breeds и зависит от generation.

## Определение Offspring

```python
# src/modules/breeding/services.py

def _determine_offspring_species_id(
    species1, species2, creature1, creature2,
) -> uuid.UUID:
    # Если один parent -- Ditto, offspring -- вид не-Ditto parent
    # Иначе offspring -- вид female parent
```

| Сценарий | Вид Offspring |
|----------|---------------|
| Один parent -- Ditto | Вид не-Ditto parent |
| Оба не-Ditto | Вид female parent |

## Наследование

### IVs и Nature

IVs случайно генерируются при hatch через `_roll_ivs()`. Nature назначается случайно через `_pick_random_nature()`. Каждый IV в диапазоне от 0 до 31.

### Gender

Gender определяется по полю `gender_ratio` вида:

| Значение `gender_ratio` | Результат |
|--------------------------|-----------|
| `None` | Genderless |
| `0` | Всегда male |
| `>= 8` | Всегда female |
| `1-7` | `ratio/8` шанс female |

### Moves

Inherited moves хранятся как JSONB список move slugs в колонке `Egg.inherited_moves`. При hatch существо получает moves уровня 1 плюс inherited egg moves.

### Shiny

Shiny status определяется при hatch. Базовый шанс 1/4096 (`SHINY_RATE_BASE` в `src/modules/player_creatures/constants.py`).

## Egg Hatching

Eggs отслеживают прогресс через `current_steps` и `required_steps`. Значение `required_steps` берется из атрибута `hatch_steps` вида offspring.

```python
# src/modules/breeding/services.py

async def add_steps(session, egg_id, character_id, steps) -> EggReadDTO:
    egg.current_steps = min(egg.current_steps + steps, egg.required_steps)
```

Steps ограничены значением `required_steps`. Максимум шагов за запрос -- 10 000 (`MAX_STEPS_PER_REQUEST`).

Когда `current_steps >= required_steps`, egg можно hatch:

```python
# src/modules/breeding/services.py (внутри hatch_egg())

creature = await _create_hatched_creature(session, species, character_id, generation)
await _auto_add_to_party(session, character_id, creature.id)

egg.hatched_at = datetime.now(UTC)
egg.hatched_creature_id = creature.id
```

Hatched creatures начинают с level 1 и happiness 120 (`HAPPINESS_HATCHED`). Generation равен `max(parent_generations) + 1`. Существо автоматически добавляется в party, если занято менее 6 слотов.

## On-Chain Breeding

On-chain breeding предназначен для NFT creatures и использует TON smart contract для оплаты.

### Формула Fee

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

Fee удваивается с каждым breed более плодовитого parent.

### Request Lifecycle

```
POST /breed/on-chain  -->  PENDING  -->  POST /breed/confirm (tx_hash)  -->  COMPLETED
                                    -->  POST /breed/cancel              -->  CANCELLED
```

Пока request в статусе `PENDING`, оба parent creatures имеют `pending_breed = True` и не могут участвовать в других breeds.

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

| Method | Path | Описание |
|--------|------|----------|
| `GET` | `/v1/breeding/compatibility` | Проверка совместимости (query: `parent1_id`, `parent2_id`) |
| `POST` | `/v1/breeding/breed` | Off-chain breed (стоит TOKECOIN) |
| `GET` | `/v1/breeding/eggs` | Список невылупившихся eggs (paginated) |
| `GET` | `/v1/breeding/eggs/{egg_id}` | Отдельный egg с прогрессом |
| `POST` | `/v1/breeding/eggs/{egg_id}/steps` | Добавить шаги (query: `steps`, 1-10000) |
| `POST` | `/v1/breeding/eggs/{egg_id}/hatch` | Hatch готового egg (201) |
| `POST` | `/v1/breeding/breed/on-chain` | Создать on-chain breeding request |
| `POST` | `/v1/breeding/breed/confirm` | Подтвердить transaction hash |
| `POST` | `/v1/breeding/breed/cancel` | Отменить pending request |
| `GET` | `/v1/breeding/breed/fee-table` | Таблица fees (без auth) |
| `GET` | `/v1/breeding/breed/requests` | Список breeding requests (фильтр по status) |

## See Also

- [Game Economy](./game-economy.md) -- стоимость breeding и evolution в валюте
- [Module Pattern](./module-pattern.md) -- структура модулей evolution и breeding
- [Database](./database.md) -- использование JSONB для `inherited_moves`, transaction boundaries
- [Spec: Evolution System](../../../specs/workflow-04-evolution.md)
- [Spec: Breeding System](../../../specs/workflow-05-breeding.md)
