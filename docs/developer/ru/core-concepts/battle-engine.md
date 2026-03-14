# Battle Engine

Battle engine обрабатывает пошаговые PVP, PVE и wild-сражения. Здесь описано, как создаются битвы, как разрешаются ходы, и как взаимодействуют damage, weather, status effects, abilities и held items внутри движка.

## Типы битв

| Тип | Enum | Противник | Побег |
|-----|------|-----------|-------|
| PVP | `BattleType.PVP` | Другой игрок | Запрещен |
| PVE | `BattleType.PVE` | NPC creature | Запрещен |
| Wild | `BattleType.WILD` | Дикое существо | Speed-зависимый шанс |

## Battle Flow

PVP-битва проходит по цепочке: challenge, accept, create, WebSocket push, turns, end.

```
POST /battle-challenges/{id}/accept/{applicant_id}
  -> разрешение lead creatures обоих игроков (party slot 0)
  -> INSERT в таблицу battles
  -> создание in-memory BattleSession
  -> WS push battle.start обоим игрокам
  -> запуск turn timer (60s)
```

Каждый ход:

```
Игрок A отправляет battle.action через WS
  -> сервер сохраняет TurnAction в BattleSession
  -> если PVE/wild: автогенерация действия противника
  -> если оба действия получены: resolve_turn()
  -> сохранение BattleTurn в БД
  -> WS push battle.turn_result обоим игрокам
  -> перезапуск turn timer
```

Wild/PVE-битвы пропускают этап challenge. Сервер автогенерирует действия противника со случайной силой (40-80) и типом `"normal"`.

## In-Memory State

Активные битвы хранятся в `BattleSessionManager` -- singleton dict с ключом `battle_id`. Во время разрешения хода база данных не затрагивается -- движок мутирует dataclasses в памяти, затем сохраняет результаты.

```python
# src/modules/battles/services/session_manager.py

class BattleSessionManager:
    def __init__(self) -> None:
        self._sessions: dict[UUID, BattleSession] = {}
        self._character_battles: dict[UUID, UUID] = {}  # character_id -> battle_id
```

`BattleSession` хранит состояние обоих существ, текущую weather, номер хода и ожидающие действия.

```python
# src/modules/battles/engine/state.py

@dataclass
class BattleSession:
    battle_id: UUID
    battle_type: BattleType
    initiator_id: UUID
    opponent_id: UUID | None
    weather: Weather = Weather.CLEAR
    weather_turns_remaining: int = 0
    turn_number: int = 0
    escape_attempts: int = 0
    initiator_state: CreatureBattleState | None = None
    opponent_state: CreatureBattleState | None = None
    initiator_action: TurnAction | None = None
    opponent_action: TurnAction | None = None
```

`CreatureBattleState` -- снимок одного существа. Включает computed stats, stat stages (-6..+6), status effect, ability metadata, held item slug и types.

```python
# src/modules/battles/engine/state.py

@dataclass
class CreatureBattleState:
    creature_id: UUID
    species_id: UUID
    owner_character_id: UUID
    level: int
    current_hp: int
    max_hp: int
    base_stats: dict[str, int]
    stat_stages: dict[str, int]       # attack, defense, special_attack, special_defense, speed
    status_effect: StatusEffect | None = None
    status_turns: int = 0
    ability_slug: str | None = None
    held_item_slug: str | None = None
    types: list[str] = field(default_factory=list)
    is_fainted: bool = False
```

Состояние существа загружается из БД при старте битвы. Player creatures загружают species, ability и held item через `selectinload`. Wild creatures загружаются из `WildCreatureInstance`.

## Turn Resolution

`resolve_turn()` в `src/modules/battles/engine/turn_resolver.py` -- основной цикл. Работает синхронно над in-memory state. Каждый побочный эффект выражается как `TurnEvent`, добавленный в результирующий список.

### Порядок разрешения

1. Проверка побега (только wild-битвы, если initiator выбрал `RUN`)
2. Определение порядка хода по effective Speed
3. Первый атакующий: проверка status на начало хода, затем атака
4. Проверка, упал ли второй creature
5. Второй атакующий: проверка status на начало хода, затем атака
6. Проверка, упал ли первый creature
7. End-of-turn: урон от status (poison, burn)
8. Проверка faint после status-урона
9. End-of-turn: урон от weather (sandstorm, hail)
10. Проверка faint после weather-урона
11. Weather tick (уменьшение оставшихся ходов, очистка при нуле)
12. Held item end-of-turn эффекты (Leftovers heal)
13. Очистка actions для следующего хода

### Speed и порядок хода

```python
# src/modules/battles/engine/turn_resolver.py

def determine_turn_order(session: BattleSession):
    init_speed = _get_effective_speed(session.initiator_state, session.weather.value)
    opp_speed = _get_effective_speed(session.opponent_state, session.weather.value)
    # Больший speed ходит первым; ничья = 50% монетка
```

Effective speed учитывает stat stages, paralysis (половинит speed), Choice Scarf (1.5x) и weather abilities (2x при соответствующей погоде).

### Валидация ходов

Сервер валидирует каждое действие перед разрешением. Клиент отправляет только `action` + `move_id`. Сервер загружает данные move из БД.

```python
# src/modules/battles/services/battle_service.py

creature_move = await creature_move_repo.get_by_creature_and_move(creature_id, move_id)
if creature_move is None:
    raise ValidationError("Creature does not know this move")
if creature_move.current_pp <= 0:
    raise ValidationError("Move has no PP remaining")
creature_move.current_pp -= 1
```

## Damage Formula

Формула следует конвенциям Gen III+.

```python
# src/modules/battles/engine/damage.py

base_damage = floor(((2 * level / 5 + 2) * move_power * attack_value / defense_value) / 50 + 2)
damage = max(1, floor(base_damage * modifier))
```

Physical moves используют `attack` vs `defense`. Special moves используют `special_attack` vs `special_defense`.

### Стек модификаторов

Модификаторы перемножаются в следующем порядке:

| Модификатор | Значение | Условие |
|-------------|----------|---------|
| STAB | 1.5x | Тип move совпадает с одним из типов атакующего |
| Type effectiveness | 0x / 0.5x / 1x / 2x | Из таблицы `TYPE_EFFECTIVENESS` |
| Critical hit | 1.5x | 4% базовый шанс; игнорирует отрицательные attack stages и положительные defense stages |
| Weather | 0.5x / 1.5x | Sun усиливает Fire, Rain усиливает Water |
| Ability | 1.5x | Blaze/Torrent/Overgrow при <=33% HP |
| Held item | 1.3x / 1.5x | Life Orb, Choice Band/Specs |
| Random | 0.85-1.0 | Равномерный случайный множитель |

### Константы

```python
# src/modules/battles/engine/damage.py

CRIT_CHANCE = 0.04
CRIT_MULTIPLIER = 1.5
STAB_MULTIPLIER = 1.5
RANDOM_MIN = 0.85
RANDOM_MAX = 1.0
```

## Type Effectiveness

Таблица типов хранится в `src/modules/creature_species/constants.py` как dict с ключом `(attacking_type, defending_type)`. Хранятся только записи с множителем, отличным от 1.0. Отсутствующие ключи означают 1.0.

```python
# src/modules/creature_species/constants.py

TYPE_EFFECTIVENESS: dict[tuple[str, str], float] = {
    ("fire", "grass"): 2.0,
    ("fire", "water"): 0.5,
    ("normal", "ghost"): 0.0,
    # ... 100+ записей
}
```

Для dual-type защитников множители перемножаются:

```python
# src/modules/battles/engine/damage.py

def calculate_type_effectiveness(move_type: str, defender_types: list[str]) -> float:
    multiplier = 1.0
    for def_type in defender_types:
        multiplier *= TYPE_EFFECTIVENESS.get((move_type, def_type), 1.0)
    return multiplier
```

Fire move против Grass/Steel: `2.0 * 2.0 = 4.0` (4x super effective).

## Status Effects

Одновременно может быть только один status effect. Существующий status нельзя перезаписать (BR-BTL-006).

```python
# src/modules/battles/engine/status.py

def can_apply_status(creature: CreatureBattleState, effect: StatusEffect) -> bool:
    if creature.status_effect is not None:
        return False
    return not creature.is_fainted
```

| Status | Начало хода | Конец хода | Константы |
|--------|------------|------------|-----------|
| Poison | -- | 12.5% max HP урона | `POISON_FRACTION = 0.125` |
| Burn | -- | 6.25% max HP урона; половинит physical attack | `BURN_FRACTION = 0.0625` |
| Paralysis | 25% шанс пропуска хода; 50% снижение speed | -- | `PARALYSIS_SKIP_CHANCE = 0.25` |
| Sleep | 100% пропуск; 33% шанс пробуждения/ход; макс 3 хода | -- | `SLEEP_WAKE_CHANCE = 0.33`, `MAX_SLEEP_TURNS = 3` |
| Freeze | 100% пропуск; 20% шанс оттаивания/ход | -- | `FREEZE_THAW_CHANCE = 0.20` |

## Weather

Weather модифицирует damage и наносит chip damage в конце хода. Длится заданное количество ходов, затем очищается.

```python
# src/modules/battles/engine/weather.py

def get_weather_type_modifier(move_type: str, weather: Weather) -> float:
    if weather == Weather.SUN:
        if move_type == "fire":
            return 1.5
        if move_type == "water":
            return 0.5
    elif weather == Weather.RAIN:
        if move_type == "water":
            return 1.5
        if move_type == "fire":
            return 0.5
    return 1.0
```

| Weather | Усиление урона | Ослабление урона | Chip Damage | Иммунные типы |
|---------|---------------|-----------------|-------------|---------------|
| Sun | Fire +50% | Water -50% | -- | -- |
| Rain | Water +50% | Fire -50% | -- | -- |
| Sandstorm | -- | -- | 6.25% max HP/ход | Rock, Ground, Steel |
| Hail | -- | -- | 6.25% max HP/ход | Ice |

Константа chip damage от weather: `WEATHER_DAMAGE_FRACTION = 0.0625`.

## Abilities

Abilities проверяются в трех точках: вход в битву, расчет damage и расчет speed. Движок диспатчит по `ability_slug` и `ability_effect_type`.

### On-Entry Abilities

```python
# src/modules/battles/engine/abilities.py

def apply_on_entry_ability(entering: CreatureBattleState, opponent: CreatureBattleState):
    if entering.ability_slug == "intimidate":
        opponent.stat_stages["attack"] = max(-6, old_stage - 1)
```

### Type Immunity Abilities

| Ability | Иммунитет к |
|---------|------------|
| `levitate` | Ground |
| `volt-absorb` | Electric |
| `water-absorb` | Water |
| `flash-fire` | Fire |

### Low-HP Type Boost Abilities

При <=33% HP соответствующий тип получает 1.5x damage.

| Ability | Усиливаемый тип |
|---------|----------------|
| `blaze` | Fire |
| `torrent` | Water |
| `overgrow` | Grass |
| `swarm` | Bug |

### Weather Speed Abilities

При соответствующей weather speed удваивается.

| Ability | Weather |
|---------|---------|
| `swift-swim` | Rain |
| `chlorophyll` | Sun |
| `sand-rush` | Sandstorm |
| `slush-rush` | Hail |

## Held Items

Held items модифицируют damage, speed или дают end-of-turn эффекты. Движок читает `held_item_slug` из `CreatureBattleState`.

| Item | Эффект | Константа |
|------|--------|-----------|
| `choice-band` | 1.5x physical damage | `CHOICE_BAND_BOOST = 1.5` |
| `choice-specs` | 1.5x special damage | `CHOICE_SPECS_BOOST = 1.5` |
| `choice-scarf` | 1.5x speed | `CHOICE_SCARF_SPEED_BOOST = 1.5` |
| `life-orb` | 1.3x damage, 10% recoil | `LIFE_ORB_DAMAGE_BOOST = 1.3`, `LIFE_ORB_RECOIL_FRACTION = 0.10` |
| `leftovers` | Лечение 6.25% max HP за ход | `LEFTOVERS_HEAL_FRACTION = 0.0625` |
| `focus-sash` | Выживание при OHKO с полного HP с 1 HP (одноразово) | -- |

Focus Sash срабатывает только когда creature на полном HP и должен быть нокаутирован. Расходуется (помечается флагом) после использования.

## Stat Stages

In-battle stat stages варьируются от -6 до +6. Каждая стадия соответствует множителю, применяемому к base stat.

```python
# src/modules/battles/constants.py

STAT_STAGE_MULTIPLIERS: dict[int, float] = {
    -6: 2 / 8,  # 0.25x
    -5: 2 / 7,
    -4: 2 / 6,
    -3: 2 / 5,
    -2: 2 / 4,  # 0.50x
    -1: 2 / 3,
    0: 1.0,
    1: 3 / 2,   # 1.50x
    2: 4 / 2,   # 2.00x
    3: 5 / 2,
    4: 6 / 2,
    5: 7 / 2,
    6: 8 / 2,   # 4.00x
}
```

Critical hits игнорируют отрицательные attack stages у атакующего и положительные defense stages у защитника.

## Escape Formula

Побег разрешен только в wild-битвах. Шанс зависит от соотношения Speed и числа предыдущих попыток.

```
escape_chance = (player_speed * 128 / opponent_speed + 30 * escape_attempts) / 256
escape_chance = clamp(escape_chance, 0.1, 1.0)
```

Каждая неудачная попытка добавляет ~12% к шансу. Минимум 10%, гарантированный побег после достаточного числа попыток.

## Turn Timer

60-секундный таймер работает для каждой битвы. Если игрок не отправляет действие вовремя, он автоматически сдается.

```python
# src/modules/battles/services/turn_timer.py

class TurnTimerManager:
    def start(self, battle_id: UUID, timeout: int = 60) -> None:
        self._timers[battle_id] = asyncio.create_task(self._run(battle_id, timeout))
```

| Событие | Действие таймера |
|---------|-----------------|
| Битва создана | `start(battle_id)` |
| Ход разрешен | `start(battle_id)` (перезапуск) |
| Битва завершена / forfeit | `cancel(battle_id)` |
| Остановка приложения | `cancel_all()` |

## WebSocket Reconnect

При WebSocket-подключении сервер проверяет `battle_session_manager.is_in_battle(character_id)`. Если true, отправляет полный `battle.start` payload, чтобы клиент мог восстановить UI.

## Event Emission

При завершении битвы с победителем движок эмитирует `BattleCompleted` event через event bus. Quest progress, currency rewards и tournament updates реагируют на это событие.

## Ключевые файлы

| Файл | Назначение |
|------|------------|
| `src/modules/battles/engine/state.py` | Dataclasses: `BattleSession`, `CreatureBattleState`, `TurnAction`, `TurnResult`, `TurnEvent` |
| `src/modules/battles/engine/damage.py` | Damage formula, type effectiveness, stat modifiers |
| `src/modules/battles/engine/turn_resolver.py` | `resolve_turn()`, turn order, escape resolution |
| `src/modules/battles/engine/status.py` | Применение status effects и обработка по ходам |
| `src/modules/battles/engine/weather.py` | Weather damage и type modifiers |
| `src/modules/battles/engine/abilities.py` | Ability dispatch (entry, immunity, boosts) |
| `src/modules/battles/engine/items.py` | Held item damage/speed modifiers, end-of-turn эффекты |
| `src/modules/battles/services/battle_service.py` | Battle lifecycle: start, submit, forfeit, end |
| `src/modules/battles/services/session_manager.py` | In-memory session store |
| `src/modules/battles/services/turn_timer.py` | Per-battle turn timer |
| `src/modules/battles/ws_handler.py` | WebSocket message routing и формирование payload |

## See Also

- [Module pattern](module-pattern.md)
- [Creature system](creature-system.md)
- [Request lifecycle](request-lifecycle.md)
- [Battle system spec](../../../specs/workflow-01-battle-system.md)
- [Event system](../../../architecture/event-system.md)
- [Real-time WebSocket](../../../architecture/real-time.md)
