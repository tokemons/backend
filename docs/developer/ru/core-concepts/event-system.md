# Event System

Event system обеспечивает развязанное межмодульное взаимодействие внутри одной транзакции. Используйте его, когда действие в одном модуле должно вызвать побочные эффекты в других модулях без прямых импортов между ними.

## Назначение

Бой завершается. Прогресс квеста должен обновиться. Статус challenge должен измениться. Без event system `BattleService` импортировал бы `QuestTriggerService` и `BattleChallengeRepository` напрямую. Event bus убирает эту связанность. Модуль боев эмитит событие `BattleCompleted`. Handler в других модулях реагируют на него независимо.

Все handler работают с одной и той же `AsyncSession`. Один `session.commit()` в router сохраняет все -- или откатывает все при ошибке.

## EventBus API

```python
# src/core/events/bus.py

type EventHandler[E] = Callable[[E, AsyncSession], Coroutine[Any, Any, None]]

class EventBus:
    def subscribe[E](self, event_type: type[E], handler: EventHandler[E]) -> None:
        """Register a handler for an event type."""

    async def emit[E](self, event: E, session: AsyncSession) -> None:
        """Emit an event. All handlers run in the same session/transaction."""
```

Два метода, ничего больше.

`subscribe` связывает тип события с handler-функцией. Несколько handler могут подписаться на один тип события. Они выполняются в порядке регистрации.

`emit` находит все handler для типа события и вызывает их последовательно, передавая ту же `session`. Если handler бросает исключение, оно всплывает немедленно. Оставшиеся handler не выполняются.

## Каталог событий

Все события -- frozen dataclass, определенные в `src/core/events/events.py`. Каждое поле типизировано.

### Game Events

| Event | Поля | Когда эмитится |
|-------|------|---------------|
| `CreatureCaptured` | `character_id`, `creature_id`, `species_id`, `map_id`, `is_shiny` | Игрок ловит дикое существо |
| `CreatureDefeated` | `character_id`, `creature_id`, `species_id`, `battle_id` | Существо побеждено в бою |
| `CreatureLevelUp` | `character_id`, `creature_id`, `species_id`, `old_level`, `new_level` | Существо получает уровень |
| `CreatureEvolved` | `character_id`, `creature_id`, `from_species_id`, `to_species_id` | Существо эволюционирует в новый вид |
| `CreatureStatsChanged` | `creature_id`, `character_id`, `reason` | Статы существа пересчитаны |

### Battle Events

| Event | Поля | Когда эмитится |
|-------|------|---------------|
| `BattleCompleted` | `battle_id`, `winner_character_id`, `loser_character_id`, `battle_type` | Любой бой завершается с результатом |
| `PvPBattleWon` | `character_id`, `opponent_character_id`, `battle_id` | Игрок выигрывает PvP-бой |
| `TrainerDefeated` | `character_id`, `npc_id`, `battle_id` | Игрок побеждает NPC-тренера |

### Trade, Map, Item, NPC Events

| Event | Поля | Когда эмитится |
|-------|------|---------------|
| `TradeCompleted` | `initiator_character_id`, `partner_character_id`, `trade_id` | Обмен между двумя игроками завершен |
| `ZoneEntered` | `character_id`, `map_id`, `x`, `y` | Персонаж входит в зону карты |
| `MapVisited` | `character_id`, `map_id` | Персонаж посещает карту |
| `ItemAcquired` | `character_id`, `item_template_id`, `quantity`, `source` | Персонаж получает предмет из любого источника |
| `ItemUsed` | `character_id`, `item_template_id`, `target_creature_id` | Персонаж использует предмет |
| `NPCTalkedTo` | `character_id`, `npc_id` | Персонаж разговаривает с NPC |

### Добавление нового события

Определите frozen dataclass в `src/core/events/events.py`:

```python
@dataclass(frozen=True)
class CreatureTraded:
    character_id: UUID
    creature_id: UUID
    trade_id: UUID
```

Все поля используют `UUID` или примитивные типы. Ограничение `frozen=True` запрещает мутацию после создания.

## Регистрация handler

```python
# src/core/events/registry.py

def register_event_handlers(event_bus: EventBus) -> None:
    # Quest triggers
    event_bus.subscribe(CreatureCaptured, handle_quest_creature_captured)
    event_bus.subscribe(CreatureDefeated, handle_quest_creature_defeated)
    event_bus.subscribe(CreatureLevelUp, handle_quest_creature_level_up)
    # ...

    # Battle challenge lifecycle
    event_bus.subscribe(BattleCompleted, handle_battle_completed)
```

`register_event_handlers` -- единственный источник истины для всей привязки событий. Вызывается один раз при старте приложения в app factory.

```python
# src/core/asgi.py

def get_app() -> FastAPI:
    event_bus = EventBus()
    register_event_handlers(event_bus)
    # ...
    app.state.event_bus = event_bus
```

Экземпляр `EventBus` живет как singleton на `app.state`. Сервисы получают его через dependency injection или аргументы функций.

### Правила для `registry.py`

- Один вызов `subscribe` на handler. Без динамической регистрации.
- Группируйте подписки по модулю с комментарием.
- Импортируйте handler, а не сервисы. Handler -- тонкие обертки.

## Транзакционная целостность

Handler получают ту же `AsyncSession`, что и эмиттер. Router коммитит один раз после завершения всей работы.

```
Router
  -> BattleService.resolve_turn(session)
       -> session.flush()  (battle turn)
       -> event_bus.emit(BattleCompleted, session)
            -> handle_quest_creature_defeated(event, session)
                 -> session.flush()  (quest progress)
            -> handle_battle_completed(event, session)
                 -> challenge.status = COMPLETED
  -> session.commit()  # один commit для всего
```

Если любой handler бросает исключение:

1. Исключение всплывает до router.
2. Context manager сессии откатывает транзакцию.
3. Все изменения от всех handler отменяются.
4. Router возвращает ответ с ошибкой.

Это гарантирует атомарность. Либо все побочные эффекты сохраняются, либо ни один.

## Написание handler

### Шаг 1: Определите событие

Добавьте frozen dataclass в `src/core/events/events.py`:

```python
@dataclass(frozen=True)
class CreatureTraded:
    character_id: UUID
    creature_id: UUID
    trade_id: UUID
```

### Шаг 2: Напишите handler-функцию

Создайте или дополните файл `handlers.py` в модуле-потребителе:

```python
# src/modules/quests/handlers.py

async def handle_quest_creature_traded(
    event: CreatureTraded, session: AsyncSession
) -> None:
    conditions = {"creature_id": str(event.creature_id)}
    await process_event(
        session, ["creature_trade"], event.character_id, conditions
    )
```

Сигнатура handler всегда `(event: E, session: AsyncSession) -> None`. Держите handler тонким -- делегируйте логику в service или repository.

### Шаг 3: Зарегистрируйте handler

Добавьте вызов `subscribe` в `src/core/events/registry.py`:

```python
from src.core.events.events import CreatureTraded
from src.modules.quests.handlers import handle_quest_creature_traded

def register_event_handlers(event_bus: EventBus) -> None:
    # ... существующие подписки ...
    event_bus.subscribe(CreatureTraded, handle_quest_creature_traded)
```

### Шаг 4: Эмитьте событие

В сервисе, где происходит действие, вызовите `event_bus.emit`:

```python
# src/modules/trades/services.py

await event_bus.emit(
    CreatureTraded(
        character_id=character_id,
        creature_id=creature_id,
        trade_id=trade_id,
    ),
    session,
)
```

Не вызывайте `session.commit()` здесь. Commit выполняет router.

### Пример из кодовой базы

`ShopService` эмитит `ItemAcquired` после покупки. Quest handler подхватывает его:

```python
# src/modules/economy/services/shop_service.py

await event_bus.emit(
    ItemAcquired(
        character_id=character_id,
        item_template_id=data.item_template_id,
        quantity=data.quantity,
        source="shop",
    ),
    session,
)
```

```python
# src/modules/quests/handlers.py

async def handle_quest_item_acquired(
    event: ItemAcquired, session: AsyncSession
) -> None:
    conditions = {
        "item_template_id": str(event.item_template_id),
        "quantity": str(event.quantity),
    }
    await process_event(
        session, ["item_acquire", "item_collect"],
        event.character_id, conditions,
    )
```

## Events vs Direct Calls

| Сценарий | Что использовать | Почему |
|----------|-----------------|--------|
| Один вызывающий, один потребитель | Direct call | Развязка не нужна |
| Последовательные шаги в одном модуле | Direct call | Более понятный поток управления |
| Несколько независимых потребителей | Event bus | Эмиттер не знает о потребителях |
| Несколько источников вызывают одну реакцию | Event bus | Централизует логику триггера |
| Межмодульные побочные эффекты | Event bus | Избавляет от циклических импортов |
| Должно произойти в одной транзакции | Event bus | Общая session гарантирует атомарность |
| Может произойти позже или асинхронно | Ни то, ни другое (task queue) | Event bus синхронный и in-process |

**Правило:** если вы собираетесь импортировать service из другого модуля только для вызова одного метода как побочного эффекта, используйте event.

## Смотрите также

- [Архитектура: Event System](../../../architecture/event-system.md) -- принципы проектирования, масштабирование, sequence-диаграммы
- [Архитектура: Transactions and Sessions](../../../architecture/transactions-and-sessions.md) -- границы транзакций, жизненный цикл session
- [Архитектура: Modules](../../../architecture/modules.md) -- граф зависимостей модулей, паттерны коммуникации
