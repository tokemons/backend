# Creature System

Creature system определяет species, player-owned creatures, stats, natures, moves и parties. Здесь описано, как создаются creatures, как рассчитываются stats и как работают системы moves и party.

## Species

Species -- это шаблон creature. Определяет base stats, types, catch rate, egg groups, EV yields и sprites. Species data -- справочные данные, управляемые администратором, хранятся в таблице `creature_species`.

```python
# src/modules/creature_species/models.py

class CreatureSpecies(SAModel):
    __tablename__ = "creature_species"

    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    tokedex_number: Mapped[int] = mapped_column(Integer, unique=True, index=True)

    # Base stats
    base_hp: Mapped[int] = mapped_column(Integer)
    base_attack: Mapped[int] = mapped_column(Integer)
    base_defense: Mapped[int] = mapped_column(Integer)
    base_special_attack: Mapped[int] = mapped_column(Integer)
    base_special_defense: Mapped[int] = mapped_column(Integer)
    base_speed: Mapped[int] = mapped_column(Integer)

    primary_type: Mapped[CreatureType]
    secondary_type: Mapped[CreatureType | None]

    catch_rate: Mapped[int]       # 0-255
    egg_groups: Mapped[list[str]] # JSONB
    hatch_steps: Mapped[int]      # default 5000
```

### 18 Creature Types

| | | | | | |
|---|---|---|---|---|---|
| normal | fire | water | electric | grass | ice |
| fighting | poison | ground | flying | psychic | bug |
| rock | ghost | dragon | dark | steel | fairy |

Types определены как `StrEnum` в `src/modules/creature_species/constants.py`.

## Player Creatures

`PlayerCreature` -- конкретный экземпляр, принадлежащий игроку. Два creature одного species различаются IVs, EVs, nature, level, ability, held item и shiny status.

```python
# src/modules/player_creatures/models.py

class PlayerCreature(SAModel):
    __tablename__ = "player_creatures"

    owner_character_id: Mapped[uuid.UUID]  # FK to player_characters
    species_id: Mapped[uuid.UUID]          # FK to creature_species
    nickname: Mapped[str | None]
    nature: Mapped[str]                    # например "adamant"
    level: Mapped[int]                     # >= 1
    experience: Mapped[int]               # >= 0
    is_shiny: Mapped[bool]

    # Individual Values (0-31), задаются при создании, никогда не меняются
    iv_hp: Mapped[int]
    iv_attack: Mapped[int]
    iv_defense: Mapped[int]
    iv_special_attack: Mapped[int]
    iv_special_defense: Mapped[int]
    iv_speed: Mapped[int]

    # Effort Values (0-252 на stat, 510 суммарно)
    ev_hp: Mapped[int]
    ev_attack: Mapped[int]
    # ... (6 EV полей)

    # Computed stats (пересчитываются при level up, evolution, изменении EV)
    current_hp: Mapped[int]
    max_hp: Mapped[int]
    attack: Mapped[int]
    defense: Mapped[int]
    special_attack: Mapped[int]
    special_defense: Mapped[int]
    speed: Mapped[int]
```

### IVs (Individual Values)

IVs варьируются от 0 до 31. Генерируются случайно при создании creature и никогда не изменяются.

```python
# src/modules/player_creatures/services.py

def _roll_ivs() -> dict[str, int]:
    return {
        "iv_hp": random.randint(0, MAX_IV_VALUE),
        "iv_attack": random.randint(0, MAX_IV_VALUE),
        "iv_defense": random.randint(0, MAX_IV_VALUE),
        "iv_special_attack": random.randint(0, MAX_IV_VALUE),
        "iv_special_defense": random.randint(0, MAX_IV_VALUE),
        "iv_speed": random.randint(0, MAX_IV_VALUE),
    }
```

`MAX_IV_VALUE = 31` (из `src/modules/player_creatures/constants.py`).

### EVs (Effort Values)

EVs набираются в битвах. Каждый stat ограничен 252, общий лимит -- 510 на все stats.

| Константа | Значение |
|-----------|----------|
| `MAX_EV_PER_STAT` | 252 |
| `MAX_EV_TOTAL` | 510 |

## Stat Formulas

Stats рассчитываются по формулам Gen III+. Класс `StatCalculator` находится в `src/modules/creature_species/services.py`.

### Regular Stat (Attack, Defense, Sp.Atk, Sp.Def, Speed)

```python
# src/modules/creature_species/services.py

@staticmethod
def calculate_stat(base: int, iv: int, ev: int, level: int, nature_modifier: float) -> int:
    return floor(((2 * base + iv + floor(ev / 4)) * level / 100 + 5) * nature_modifier)
```

### HP Stat

HP использует другую формулу. Nature не влияет на HP.

```python
# src/modules/creature_species/services.py

@staticmethod
def calculate_max_hp(base: int, iv: int, ev: int, level: int) -> int:
    return floor((2 * base + iv + floor(ev / 4)) * level / 100) + level + 10
```

### Пример расчета

Creature уровня 50 с base Attack 80, IV 25, EV 100, nature Adamant (+10% Attack):

```
inner = (2 * 80 + 25 + floor(100 / 4)) * 50 / 100 + 5
      = (160 + 25 + 25) * 50 / 100 + 5
      = 105 + 5
      = 110
stat  = floor(110 * 1.1)
      = 121
```

## Natures

Существует 25 natures. Каждый nature усиливает один stat на 10% и уменьшает другой на 10%. Пять natures нейтральны (без изменений). HP никогда не затрагивается.

```python
# src/modules/creature_species/constants.py

NATURE_MODIFIERS: dict[str, tuple[str | None, str | None]] = {
    "adamant": ("attack", "special_attack"),    # +Atk, -SpAtk
    "jolly": ("speed", "special_attack"),       # +Spd, -SpAtk
    "modest": ("special_attack", "attack"),     # +SpAtk, -Atk
    "timid": ("speed", "attack"),               # +Spd, -Atk
    "hardy": (None, None),                      # Neutral
    # ... 25 всего
}
```

Получение nature modifier:

```python
# src/modules/creature_species/services.py

@staticmethod
def get_nature_modifier(nature: str, stat: str) -> float:
    if stat == "hp":
        return 1.0
    modifiers = NATURE_MODIFIERS.get(nature)
    if modifiers is None:
        return 1.0
    boost, drop = modifiers
    if boost == stat:
        return 1.1
    if drop == stat:
        return 0.9
    return 1.0
```

### Все 25 Natures

| Nature | +10% | -10% |
|--------|------|------|
| Hardy | -- | -- |
| Lonely | Attack | Defense |
| Brave | Attack | Speed |
| Adamant | Attack | Sp.Attack |
| Naughty | Attack | Sp.Defense |
| Bold | Defense | Attack |
| Docile | -- | -- |
| Relaxed | Defense | Speed |
| Impish | Defense | Sp.Attack |
| Lax | Defense | Sp.Defense |
| Timid | Speed | Attack |
| Hasty | Speed | Defense |
| Serious | -- | -- |
| Jolly | Speed | Sp.Attack |
| Naive | Speed | Sp.Defense |
| Modest | Sp.Attack | Attack |
| Mild | Sp.Attack | Defense |
| Quiet | Sp.Attack | Speed |
| Bashful | -- | -- |
| Rash | Sp.Attack | Sp.Defense |
| Calm | Sp.Defense | Attack |
| Gentle | Sp.Defense | Defense |
| Sassy | Sp.Defense | Speed |
| Careful | Sp.Defense | Sp.Attack |
| Quirky | -- | -- |

## Moves

Moves определены в таблице `moves` как шаблоны. Каждый move имеет type, category (physical/special/status), power, accuracy, PP и опциональный effect.

```python
# src/modules/creature_species/models.py

class Move(SAModel):
    __tablename__ = "moves"

    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    move_type: Mapped[CreatureType]      # fire, water, etc.
    category: Mapped[MoveCategory]       # physical, special, status
    power: Mapped[int | None]            # null для status moves
    accuracy: Mapped[int]                # 1-100
    pp: Mapped[int]                      # power points
    priority: Mapped[int]                # -6..+6, default 0
```

### Move Categories

| Category | Attack Stat | Defense Stat |
|----------|-------------|--------------|
| `physical` | Attack | Defense |
| `special` | Sp.Attack | Sp.Defense |
| `status` | -- | -- |

### Move Effect Types

```python
# src/modules/creature_species/constants.py

class MoveEffectType(StrEnum):
    STAT_CHANGE = "stat_change"
    STATUS_INFLICT = "status_inflict"
    HEAL = "heal"
    WEATHER_SET = "weather_set"
    FLINCH = "flinch"
    RECOIL = "recoil"
    MULTI_HIT = "multi_hit"
```

### Species Learnset

Каждый species определяет, какие moves он может изучить, каким методом и на каком уровне.

```python
# src/modules/creature_species/models.py

class SpeciesLearnset(SAModel):
    __tablename__ = "species_learnset"

    species_id: Mapped[uuid.UUID]     # FK to creature_species
    move_id: Mapped[uuid.UUID]        # FK to moves
    learn_method: Mapped[LearnMethod] # level_up, egg, tutor, tm
    level_required: Mapped[int | None] # обязателен для level_up, null иначе
```

Learn methods: `level_up`, `egg`, `tutor`, `tm`.

### Creature Move Slots

Creature может экипировать до 4 moves одновременно. Moves хранятся в `creature_moves` с номером slot (0-3) и отслеживаемым PP.

```python
# src/modules/player_creatures/models.py

class CreatureMove(SAModel):
    __tablename__ = "creature_moves"
    __table_args__ = (
        UniqueConstraint("creature_id", "slot"),
        UniqueConstraint("creature_id", "move_id"),
        CheckConstraint("slot >= 0 AND slot <= 3", name="slot_range"),
    )

    creature_id: Mapped[uuid.UUID]
    move_id: Mapped[uuid.UUID]
    slot: Mapped[int]           # 0-3
    current_pp: Mapped[int]
    max_pp: Mapped[int]
```

`MAX_MOVE_SLOTS = 4` (из `src/modules/player_creatures/constants.py`).

Moves разблокируются, когда creature достигает нужного уровня. Разблокированные moves попадают в `creature_unlocked_moves`. Игрок выбирает, какие 4 экипировать.

## Party

Party вмещает до 6 creatures. Каждый slot -- строка в `party_slots` с позицией (0-5). Slot 0 -- lead creature, используемый в битвах.

```python
# src/modules/player_creatures/models.py

class PartySlot(SAModel):
    __tablename__ = "party_slots"
    __table_args__ = (
        UniqueConstraint("character_id", "slot"),
        UniqueConstraint("character_id", "creature_id"),
        CheckConstraint("slot >= 0 AND slot <= 5", name="slot_range"),
    )

    character_id: Mapped[uuid.UUID]
    creature_id: Mapped[uuid.UUID]
    slot: Mapped[int]  # 0-5
```

| Ограничение | Правило |
|------------|---------|
| Макс. размер | 6 (`MAX_PARTY_SIZE`) |
| Уникальный creature | Creature не может быть в двух slots |
| Уникальный slot | Slot не может содержать двух creatures |
| Lead creature | Slot 0 используется как battle lead |

Операции с party: добавление, удаление, переупорядочивание (PUT заменяет всю раскладку party).

## Starters

Starter creatures настраиваются через таблицу `starter_species`. Доступные starters могут меняться администраторами без изменений в коде.

```python
# src/modules/player_creatures/models.py

class StarterSpecies(SAModel):
    __tablename__ = "starter_species"

    species_id: Mapped[uuid.UUID]   # FK to creature_species, unique
    display_order: Mapped[int]
    is_active: Mapped[bool]         # default True
```

Когда игрок выбирает starter:

1. Проверка, что у character нет creatures
2. Проверка, что species -- активный starter
3. Генерация случайных IVs и nature
4. Бросок на shiny (шанс 1/4096)
5. Расчет stats на уровне 5
6. Создание `PlayerCreature`
7. Добавление в party slot 0
8. Разблокировка и экипировка level-up moves для уровня 5

```python
# src/modules/player_creatures/services.py

level = 5
ivs = _roll_ivs()
nature = _pick_random_nature()
is_shiny = _roll_shiny()  # 1 из SHINY_RATE_BASE (4096)
stats = calculate_all_stats(species, level, nature, ivs, evs)
```

Hidden abilities запрещены для starters (BR-ABL-006).

## Ключевые константы

| Константа | Значение | Файл |
|-----------|----------|------|
| `MAX_PARTY_SIZE` | 6 | `src/modules/player_creatures/constants.py` |
| `MAX_MOVE_SLOTS` | 4 | `src/modules/player_creatures/constants.py` |
| `MAX_IV_VALUE` | 31 | `src/modules/player_creatures/constants.py` |
| `MAX_EV_PER_STAT` | 252 | `src/modules/player_creatures/constants.py` |
| `MAX_EV_TOTAL` | 510 | `src/modules/player_creatures/constants.py` |
| `SHINY_RATE_BASE` | 4096 | `src/modules/player_creatures/constants.py` |
| `HAPPINESS_DEFAULT` | 70 | `src/modules/player_creatures/constants.py` |
| `HAPPINESS_HATCHED` | 120 | `src/modules/player_creatures/constants.py` |
| `HAPPINESS_EVOLUTION_THRESHOLD` | 220 | `src/modules/player_creatures/constants.py` |
| `HAPPINESS_MAX` | 255 | `src/modules/player_creatures/constants.py` |
| `MAX_BREED_COUNT` | 7 | `src/modules/player_creatures/constants.py` |

## Ключевые файлы

| Файл | Назначение |
|------|------------|
| `src/modules/creature_species/models.py` | `CreatureSpecies`, `Ability`, `Move`, `SpeciesLearnset`, `SpeciesAbilityPool` |
| `src/modules/creature_species/constants.py` | `CreatureType`, `MoveCategory`, `NATURE_MODIFIERS`, `TYPE_EFFECTIVENESS` |
| `src/modules/creature_species/services.py` | `StatCalculator`, CRUD для species/move/ability |
| `src/modules/player_creatures/models.py` | `PlayerCreature`, `PartySlot`, `CreatureMove`, `StarterSpecies` |
| `src/modules/player_creatures/constants.py` | `MAX_PARTY_SIZE`, `MAX_MOVE_SLOTS`, `MAX_IV_VALUE` и др. |
| `src/modules/player_creatures/services.py` | Выдача creatures, выбор starter, управление party, изучение moves |
| `src/modules/player_creatures/dto.py` | `PlayerCreatureCreateDTO`, `PlayerCreatureReadDTO` и др. |

## See Also

- [Battle engine](battle-engine.md)
- [Module pattern](module-pattern.md)
- [Species spec](../../../specs/core-03-creature-species.md)
- [Player creatures spec](../../../specs/core-04-player-creatures.md)
- [Database schema](../../../architecture/database.md)
