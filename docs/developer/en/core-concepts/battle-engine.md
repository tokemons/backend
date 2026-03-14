# Battle Engine

The battle engine resolves turn-based PVP, PVE, and wild encounters. Read this to understand how battles start, how turns resolve, and how damage, weather, statuses, abilities, and held items interact inside the engine.

## Battle Types

| Type | Enum | Opponent | Escape |
|------|------|----------|--------|
| PVP | `BattleType.PVP` | Another player | Not allowed |
| PVE | `BattleType.PVE` | NPC creature | Not allowed |
| Wild | `BattleType.WILD` | Wild creature | Speed-based chance |

## Battle Flow

A PVP battle follows this sequence: challenge, accept, create, WebSocket push, turns, end.

```
POST /battle-challenges/{id}/accept/{applicant_id}
  -> resolve both players' lead creatures (party slot 0)
  -> INSERT into battles table
  -> create in-memory BattleSession
  -> WS push battle.start to both players
  -> turn timer starts (60s)
```

Each turn:

```
Player A sends battle.action via WS
  -> server stores TurnAction on BattleSession
  -> if PVE/wild: auto-generate opponent action
  -> if both actions present: resolve_turn()
  -> persist BattleTurn row
  -> WS push battle.turn_result to both players
  -> restart turn timer
```

Wild/PVE battles skip the challenge step. The server auto-generates opponent actions with random power (40-80) and type `"normal"`.

## In-Memory State

Active battles live in `BattleSessionManager`, a singleton dict keyed by `battle_id`. Nothing touches the database during turn resolution -- the engine mutates dataclasses in memory, then persists results afterward.

```python
# src/modules/battles/services/session_manager.py

class BattleSessionManager:
    def __init__(self) -> None:
        self._sessions: dict[UUID, BattleSession] = {}
        self._character_battles: dict[UUID, UUID] = {}  # character_id -> battle_id
```

`BattleSession` holds both creatures' state, current weather, turn number, and pending actions.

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

`CreatureBattleState` is a snapshot of one creature. It includes computed stats, stat stages (-6 to +6), status effect, ability metadata, held item slug, and types.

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

Creature state is loaded from the database at battle start. Player creatures load species, ability, and held item via `selectinload`. Wild creatures load from `WildCreatureInstance`.

## Turn Resolution

`resolve_turn()` in `src/modules/battles/engine/turn_resolver.py` is the core loop. It runs synchronously on the in-memory state. Every side effect is expressed as a `TurnEvent` appended to the result list.

### Resolution Order

1. Check escape (wild battles only, if initiator chose `RUN`)
2. Determine turn order by effective Speed
3. First attacker: status start-of-turn check, then attack
4. Check if second creature fainted
5. Second attacker: status start-of-turn check, then attack
6. Check if first creature fainted
7. End-of-turn: status damage (poison, burn)
8. Check faints after status damage
9. End-of-turn: weather damage (sandstorm, hail)
10. Check faints after weather damage
11. Weather tick (decrement remaining turns, clear if zero)
12. Held item end-of-turn effects (Leftovers heal)
13. Clear actions for next turn

### Speed and Turn Order

```python
# src/modules/battles/engine/turn_resolver.py

def determine_turn_order(session: BattleSession):
    init_speed = _get_effective_speed(session.initiator_state, session.weather.value)
    opp_speed = _get_effective_speed(session.opponent_state, session.weather.value)
    # Higher speed goes first; tie = 50% coin flip
```

Effective speed accounts for stat stages, paralysis (halves speed), Choice Scarf (1.5x), and weather abilities (2x in matching weather).

### Move Validation

The server validates every action before resolving. The client sends only `action` + `move_id`. The server loads move data from the database.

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

The formula follows Gen III+ conventions.

```python
# src/modules/battles/engine/damage.py

base_damage = floor(((2 * level / 5 + 2) * move_power * attack_value / defense_value) / 50 + 2)
damage = max(1, floor(base_damage * modifier))
```

Physical moves use `attack` vs `defense`. Special moves use `special_attack` vs `special_defense`.

### Modifier Stack

Modifiers multiply together in this order:

| Modifier | Value | Condition |
|----------|-------|-----------|
| STAB | 1.5x | Move type matches one of the attacker's types |
| Type effectiveness | 0x / 0.5x / 1x / 2x | Looked up from `TYPE_EFFECTIVENESS` chart |
| Critical hit | 1.5x | 4% base chance; ignores negative attack stages and positive defense stages |
| Weather | 0.5x / 1.5x | Sun boosts Fire, Rain boosts Water |
| Ability | 1.5x | Blaze/Torrent/Overgrow at <=33% HP |
| Held item | 1.3x / 1.5x | Life Orb, Choice Band/Specs |
| Random | 0.85-1.0 | Uniform random factor |

### Constants

```python
# src/modules/battles/engine/damage.py

CRIT_CHANCE = 0.04
CRIT_MULTIPLIER = 1.5
STAB_MULTIPLIER = 1.5
RANDOM_MIN = 0.85
RANDOM_MAX = 1.0
```

## Type Effectiveness

The type chart lives in `src/modules/creature_species/constants.py` as a dict keyed by `(attacking_type, defending_type)`. Only non-1.0 entries are stored. Missing keys default to 1.0.

```python
# src/modules/creature_species/constants.py

TYPE_EFFECTIVENESS: dict[tuple[str, str], float] = {
    ("fire", "grass"): 2.0,
    ("fire", "water"): 0.5,
    ("normal", "ghost"): 0.0,
    # ... 100+ entries
}
```

For dual-type defenders, multiply the effectiveness against each type:

```python
# src/modules/battles/engine/damage.py

def calculate_type_effectiveness(move_type: str, defender_types: list[str]) -> float:
    multiplier = 1.0
    for def_type in defender_types:
        multiplier *= TYPE_EFFECTIVENESS.get((move_type, def_type), 1.0)
    return multiplier
```

A Fire move against a Grass/Steel defender: `2.0 * 2.0 = 4.0` (4x super effective).

## Status Effects

One status effect per creature. Cannot overwrite an existing status (BR-BTL-006).

```python
# src/modules/battles/engine/status.py

def can_apply_status(creature: CreatureBattleState, effect: StatusEffect) -> bool:
    if creature.status_effect is not None:
        return False
    return not creature.is_fainted
```

| Status | Start of Turn | End of Turn | Constants |
|--------|--------------|-------------|-----------|
| Poison | -- | 12.5% max HP damage | `POISON_FRACTION = 0.125` |
| Burn | -- | 6.25% max HP damage; halves physical attack | `BURN_FRACTION = 0.0625` |
| Paralysis | 25% chance to skip turn; 50% speed reduction | -- | `PARALYSIS_SKIP_CHANCE = 0.25` |
| Sleep | 100% skip; 33% wake chance per turn; max 3 turns | -- | `SLEEP_WAKE_CHANCE = 0.33`, `MAX_SLEEP_TURNS = 3` |
| Freeze | 100% skip; 20% thaw chance per turn | -- | `FREEZE_THAW_CHANCE = 0.20` |

## Weather

Weather modifies damage and deals end-of-turn chip damage. It lasts a set number of turns, then clears.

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

| Weather | Damage Boost | Damage Nerf | Chip Damage | Immune Types |
|---------|-------------|-------------|-------------|--------------|
| Sun | Fire +50% | Water -50% | -- | -- |
| Rain | Water +50% | Fire -50% | -- | -- |
| Sandstorm | -- | -- | 6.25% max HP/turn | Rock, Ground, Steel |
| Hail | -- | -- | 6.25% max HP/turn | Ice |

Weather chip damage constant: `WEATHER_DAMAGE_FRACTION = 0.0625`.

## Abilities

Abilities are checked at three points: battle entry, damage calculation, and speed calculation. The engine dispatches by `ability_slug` and `ability_effect_type`.

### On-Entry Abilities

```python
# src/modules/battles/engine/abilities.py

def apply_on_entry_ability(entering: CreatureBattleState, opponent: CreatureBattleState):
    if entering.ability_slug == "intimidate":
        opponent.stat_stages["attack"] = max(-6, old_stage - 1)
```

### Type Immunity Abilities

| Ability | Immune To |
|---------|-----------|
| `levitate` | Ground |
| `volt-absorb` | Electric |
| `water-absorb` | Water |
| `flash-fire` | Fire |

### Low-HP Type Boost Abilities

At <=33% HP, the matching type gets 1.5x damage.

| Ability | Boosted Type |
|---------|-------------|
| `blaze` | Fire |
| `torrent` | Water |
| `overgrow` | Grass |
| `swarm` | Bug |

### Weather Speed Abilities

In matching weather, speed doubles.

| Ability | Weather |
|---------|---------|
| `swift-swim` | Rain |
| `chlorophyll` | Sun |
| `sand-rush` | Sandstorm |
| `slush-rush` | Hail |

## Held Items

Held items modify damage, speed, or provide end-of-turn effects. The engine reads `held_item_slug` from `CreatureBattleState`.

| Item | Effect | Constant |
|------|--------|----------|
| `choice-band` | 1.5x physical damage | `CHOICE_BAND_BOOST = 1.5` |
| `choice-specs` | 1.5x special damage | `CHOICE_SPECS_BOOST = 1.5` |
| `choice-scarf` | 1.5x speed | `CHOICE_SCARF_SPEED_BOOST = 1.5` |
| `life-orb` | 1.3x damage, 10% recoil | `LIFE_ORB_DAMAGE_BOOST = 1.3`, `LIFE_ORB_RECOIL_FRACTION = 0.10` |
| `leftovers` | Heal 6.25% max HP per turn | `LEFTOVERS_HEAL_FRACTION = 0.0625` |
| `focus-sash` | Survive OHKO from full HP with 1 HP (one-time) | -- |

Focus Sash triggers only when the creature is at full HP and would be knocked out. It is consumed (flagged) after use.

## Stat Stages

In-battle stat stages range from -6 to +6. Each stage maps to a multiplier applied to the base stat.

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

Critical hits ignore negative attack stages on the attacker and positive defense stages on the defender.

## Escape Formula

Escaping is only allowed in wild battles. The chance depends on the Speed ratio and the number of prior attempts.

```
escape_chance = (player_speed * 128 / opponent_speed + 30 * escape_attempts) / 256
escape_chance = clamp(escape_chance, 0.1, 1.0)
```

Each failed attempt adds ~12% to the chance. Minimum 10%, guaranteed escape after enough attempts.

## Turn Timer

A 60-second timer runs per battle. If a player does not submit an action in time, they auto-forfeit.

```python
# src/modules/battles/services/turn_timer.py

class TurnTimerManager:
    def start(self, battle_id: UUID, timeout: int = 60) -> None:
        self._timers[battle_id] = asyncio.create_task(self._run(battle_id, timeout))
```

| Event | Timer Action |
|-------|-------------|
| Battle created | `start(battle_id)` |
| Turn resolved | `start(battle_id)` (restart) |
| Battle ended / forfeit | `cancel(battle_id)` |
| App shutdown | `cancel_all()` |

## WebSocket Reconnect

On WebSocket connect, the server checks `battle_session_manager.is_in_battle(character_id)`. If true, it sends a full `battle.start` payload so the client can restore its UI.

## Event Emission

When a battle ends with a winner, the engine emits a `BattleCompleted` event on the event bus. Quest progress, currency rewards, and tournament updates react to this event.

## Key Source Files

| File | Purpose |
|------|---------|
| `src/modules/battles/engine/state.py` | Dataclasses: `BattleSession`, `CreatureBattleState`, `TurnAction`, `TurnResult`, `TurnEvent` |
| `src/modules/battles/engine/damage.py` | Damage formula, type effectiveness, stat modifiers |
| `src/modules/battles/engine/turn_resolver.py` | `resolve_turn()`, turn order, escape resolution |
| `src/modules/battles/engine/status.py` | Status effect application and per-turn processing |
| `src/modules/battles/engine/weather.py` | Weather damage and type modifiers |
| `src/modules/battles/engine/abilities.py` | Ability dispatch (entry, immunity, boosts) |
| `src/modules/battles/engine/items.py` | Held item damage/speed modifiers, end-of-turn effects |
| `src/modules/battles/services/battle_service.py` | Battle lifecycle: start, submit, forfeit, end |
| `src/modules/battles/services/session_manager.py` | In-memory session store |
| `src/modules/battles/services/turn_timer.py` | Per-battle turn timer |
| `src/modules/battles/ws_handler.py` | WebSocket message routing and payload building |

## See Also

- [Module pattern](module-pattern.md)
- [Creature system](creature-system.md)
- [Request lifecycle](request-lifecycle.md)
- [Battle system spec](../../../specs/workflow-01-battle-system.md)
- [Event system](../../../architecture/event-system.md)
- [Real-time WebSocket](../../../architecture/real-time.md)
