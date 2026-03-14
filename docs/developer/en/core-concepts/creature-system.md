# Creature System

The creature system defines species, player-owned creatures, stats, natures, moves, and parties. Read this to understand how creatures are created, how stats are calculated, and how the move and party systems work.

## Species

A species is the blueprint for a creature. It defines base stats, types, catch rate, egg groups, EV yields, and sprites. Species data is admin-managed reference data stored in the `creature_species` table.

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

Types are defined as a `StrEnum` in `src/modules/creature_species/constants.py`.

## Player Creatures

A `PlayerCreature` is a specific instance owned by a player. Two creatures of the same species differ in IVs, EVs, nature, level, ability, held item, and shiny status.

```python
# src/modules/player_creatures/models.py

class PlayerCreature(SAModel):
    __tablename__ = "player_creatures"

    owner_character_id: Mapped[uuid.UUID]  # FK to player_characters
    species_id: Mapped[uuid.UUID]          # FK to creature_species
    nickname: Mapped[str | None]
    nature: Mapped[str]                    # e.g. "adamant"
    level: Mapped[int]                     # >= 1
    experience: Mapped[int]               # >= 0
    is_shiny: Mapped[bool]

    # Individual Values (0-31), set at creation, never change
    iv_hp: Mapped[int]
    iv_attack: Mapped[int]
    iv_defense: Mapped[int]
    iv_special_attack: Mapped[int]
    iv_special_defense: Mapped[int]
    iv_speed: Mapped[int]

    # Effort Values (0-252 per stat, 510 total)
    ev_hp: Mapped[int]
    ev_attack: Mapped[int]
    # ... (6 EV fields)

    # Computed stats (recalculated on level up, evolution, EV change)
    current_hp: Mapped[int]
    max_hp: Mapped[int]
    attack: Mapped[int]
    defense: Mapped[int]
    special_attack: Mapped[int]
    special_defense: Mapped[int]
    speed: Mapped[int]
```

### IVs (Individual Values)

IVs range from 0 to 31. They are rolled randomly at creature creation and never change afterward.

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

`MAX_IV_VALUE = 31` (from `src/modules/player_creatures/constants.py`).

### EVs (Effort Values)

EVs are gained from battles. Each stat caps at 252, with a total cap of 510 across all stats.

| Constant | Value |
|----------|-------|
| `MAX_EV_PER_STAT` | 252 |
| `MAX_EV_TOTAL` | 510 |

## Stat Formulas

Stats are calculated using Gen III+ formulas. The `StatCalculator` class lives in `src/modules/creature_species/services.py`.

### Regular Stat (Attack, Defense, Sp.Atk, Sp.Def, Speed)

```python
# src/modules/creature_species/services.py

@staticmethod
def calculate_stat(base: int, iv: int, ev: int, level: int, nature_modifier: float) -> int:
    return floor(((2 * base + iv + floor(ev / 4)) * level / 100 + 5) * nature_modifier)
```

### HP Stat

HP uses a different formula. Nature does not affect HP.

```python
# src/modules/creature_species/services.py

@staticmethod
def calculate_max_hp(base: int, iv: int, ev: int, level: int) -> int:
    return floor((2 * base + iv + floor(ev / 4)) * level / 100) + level + 10
```

### Example Calculation

A level 50 creature with base Attack 80, IV 25, EV 100, and Adamant nature (+10% Attack):

```
inner = (2 * 80 + 25 + floor(100 / 4)) * 50 / 100 + 5
      = (160 + 25 + 25) * 50 / 100 + 5
      = 105 + 5
      = 110
stat  = floor(110 * 1.1)
      = 121
```

## Natures

25 natures exist. Each nature boosts one stat by 10% and reduces another by 10%. Five natures are neutral (no change). HP is never affected.

```python
# src/modules/creature_species/constants.py

NATURE_MODIFIERS: dict[str, tuple[str | None, str | None]] = {
    "adamant": ("attack", "special_attack"),    # +Atk, -SpAtk
    "jolly": ("speed", "special_attack"),       # +Spd, -SpAtk
    "modest": ("special_attack", "attack"),     # +SpAtk, -Atk
    "timid": ("speed", "attack"),               # +Spd, -Atk
    "hardy": (None, None),                      # Neutral
    # ... 25 total
}
```

The nature modifier lookup:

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

### All 25 Natures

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

Moves are defined in the `moves` table as templates. Each move has a type, category (physical/special/status), power, accuracy, PP, and optional effect.

```python
# src/modules/creature_species/models.py

class Move(SAModel):
    __tablename__ = "moves"

    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    move_type: Mapped[CreatureType]      # fire, water, etc.
    category: Mapped[MoveCategory]       # physical, special, status
    power: Mapped[int | None]            # null for status moves
    accuracy: Mapped[int]                # 1-100
    pp: Mapped[int]                      # power points
    priority: Mapped[int]                # -6 to +6, default 0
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

Each species defines which moves it can learn, by which method, and at what level.

```python
# src/modules/creature_species/models.py

class SpeciesLearnset(SAModel):
    __tablename__ = "species_learnset"

    species_id: Mapped[uuid.UUID]     # FK to creature_species
    move_id: Mapped[uuid.UUID]        # FK to moves
    learn_method: Mapped[LearnMethod] # level_up, egg, tutor, tm
    level_required: Mapped[int | None] # required for level_up, null otherwise
```

Learn methods: `level_up`, `egg`, `tutor`, `tm`.

### Creature Move Slots

A creature can equip up to 4 moves at a time. Moves are stored in `creature_moves` with a slot number (0-3) and tracked PP.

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

`MAX_MOVE_SLOTS = 4` (from `src/modules/player_creatures/constants.py`).

Moves are unlocked when a creature reaches the required level. Unlocked moves go into `creature_unlocked_moves`. The player then chooses which 4 to equip.

## Party

A party holds up to 6 creatures. Each slot is a row in `party_slots` with a position (0-5). Slot 0 is the lead creature used in battles.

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

| Constraint | Rule |
|-----------|------|
| Max size | 6 (`MAX_PARTY_SIZE`) |
| Unique creature | A creature cannot appear in two slots |
| Unique slot | A slot cannot hold two creatures |
| Lead creature | Slot 0 is used as the battle lead |

Party operations: add to party, remove from party, reorder (PUT replaces the entire party layout).

## Starters

Starter creatures are configured via the `starter_species` table. Available starters can be changed by admins without code changes.

```python
# src/modules/player_creatures/models.py

class StarterSpecies(SAModel):
    __tablename__ = "starter_species"

    species_id: Mapped[uuid.UUID]   # FK to creature_species, unique
    display_order: Mapped[int]
    is_active: Mapped[bool]         # default True
```

When a player chooses a starter:

1. Verify the character has no creatures yet
2. Verify the species is an active starter
3. Roll random IVs and nature
4. Roll shiny (1/4096 chance)
5. Calculate stats at level 5
6. Create the `PlayerCreature`
7. Add to party slot 0
8. Unlock and equip level-up moves for level 5

```python
# src/modules/player_creatures/services.py

level = 5
ivs = _roll_ivs()
nature = _pick_random_nature()
is_shiny = _roll_shiny()  # 1 in SHINY_RATE_BASE (4096)
stats = calculate_all_stats(species, level, nature, ivs, evs)
```

Hidden abilities are not allowed for starters (BR-ABL-006).

## Key Constants

| Constant | Value | File |
|----------|-------|------|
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

## Key Source Files

| File | Purpose |
|------|---------|
| `src/modules/creature_species/models.py` | `CreatureSpecies`, `Ability`, `Move`, `SpeciesLearnset`, `SpeciesAbilityPool` |
| `src/modules/creature_species/constants.py` | `CreatureType`, `MoveCategory`, `NATURE_MODIFIERS`, `TYPE_EFFECTIVENESS` |
| `src/modules/creature_species/services.py` | `StatCalculator`, species/move/ability CRUD |
| `src/modules/player_creatures/models.py` | `PlayerCreature`, `PartySlot`, `CreatureMove`, `StarterSpecies` |
| `src/modules/player_creatures/constants.py` | `MAX_PARTY_SIZE`, `MAX_MOVE_SLOTS`, `MAX_IV_VALUE`, etc. |
| `src/modules/player_creatures/services.py` | Creature granting, starter choice, party management, move learning |
| `src/modules/player_creatures/dto.py` | `PlayerCreatureCreateDTO`, `PlayerCreatureReadDTO`, etc. |

## See Also

- [Battle engine](battle-engine.md)
- [Module pattern](module-pattern.md)
- [Species spec](../../../specs/core-03-creature-species.md)
- [Player creatures spec](../../../specs/core-04-player-creatures.md)
- [Database schema](../../../architecture/database.md)
