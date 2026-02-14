# Battle System

## Overview

Turn-based PVP/PVE combat with type effectiveness, weather, status effects, held items, abilities, stat stages, and critical hits. Battles are WebSocket-based real-time with turn resolution on the server. Damage calculation follows Pokemon Gen III+ formulas. Running from battle has a Speed-based escape chance rather than guaranteed success.

## Domain Entities

### Battle

**Table**: `battles`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| initiator_character_id | UUID | FK(player_characters.id) NOT NULL |
| opponent_character_id | UUID | FK(player_characters.id) NOT NULL |
| initiator_creature_id | UUID | FK(player_creatures.id) NOT NULL |
| opponent_creature_id | UUID | FK(player_creatures.id) NOT NULL |
| map_id | UUID | FK(maps.id) nullable |
| status | BattleStatus | NOT NULL default=active |
| winner_character_id | UUID | nullable |
| battle_type | String | NOT NULL (pvp, pve, wild) |
| total_turns | Integer | default=0 |
| started_at | DateTime | NOT NULL |
| ended_at | DateTime | nullable |
| created_at | DateTime | NOT NULL |
| updated_at | DateTime | NOT NULL |

### BattleTurn

**Table**: `battle_turns`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| battle_id | UUID | FK(battles.id) NOT NULL |
| turn_number | Integer | NOT NULL |
| initiator_action | String | NOT NULL (attack, switch, run, item) |
| opponent_action | String | NOT NULL (attack, switch, run, item) |
| initiator_move_id | UUID | nullable |
| opponent_move_id | UUID | nullable |
| events | JSONB | list of turn events |
| created_at | DateTime | NOT NULL |

### BattleStatus enum

`active`, `finished`, `cancelled`, `forfeit`

### Weather enum

`clear`, `sun`, `rain`, `sandstorm`, `hail`

### StatusEffect enum

`poison`, `burn`, `paralysis`, `sleep`, `freeze`

## Business Rules

| ID | Rule |
|----|------|
| BR-BTL-001 | Players cannot be in multiple active battles |
| BR-BTL-002 | Creatures must have HP > 0 to enter battle |
| BR-BTL-003 | Turn order by effective Speed (base x stage_multiplier x status_mod); tie = 50% random |
| BR-BTL-004 | Critical hit base rate ~4% (1/24), high crit ~12% (1/8), multiplier 1.5x |
| BR-BTL-005 | Critical hits ignore negative attack stages and positive defense stages |
| BR-BTL-006 | Only one status condition at a time, cannot overwrite existing |
| BR-BTL-007 | Poison: 12.5% max HP/turn |
| BR-BTL-008 | Burn: 6.25% max HP/turn + halves physical Attack |
| BR-BTL-009 | Paralysis: 50% Speed reduction + 25% skip chance |
| BR-BTL-010 | Sleep: 100% skip, 33% wake/turn, max 3 turns |
| BR-BTL-011 | Freeze: 100% skip, 20% thaw/turn |
| BR-BTL-012 | Weather lasts 5 turns by default |
| BR-BTL-013 | Sun: Fire +50%, Water -50% |
| BR-BTL-014 | Rain: Water +50%, Fire -50% |
| BR-BTL-015 | Sandstorm: 6.25% HP/turn to non-Rock/Ground/Steel |
| BR-BTL-016 | Hail: 6.25% HP/turn to non-Ice |
| BR-BTL-017 | Held items: Choice Band/Specs 1.5x damage, Life Orb 1.3x + 10% recoil, Choice Scarf 1.5x Speed, Leftovers 6.25%/turn heal, Focus Sash survive OHKO with 1 HP |
| BR-BTL-018 | Abilities: Blaze/Torrent/Overgrow 1.5x at <=33% HP, Intimidate -1 Attack on entry, Levitate immune to Ground |
| BR-BTL-019 | Escape chance based on Speed: `escape_chance = (player_speed * 128 / opponent_speed + 30 * escape_attempts) / 256`; clamped to [0.1, 1.0]; each failed attempt increases chance; runner loses 10% XP on successful escape, counts as loss |
| BR-BTL-020 | Weather speed abilities: Swift Swim (rain 2x), Chlorophyll (sun 2x), Sand Rush (sandstorm 2x), Slush Rush (hail 2x) |
| BR-BTL-021 | Stat stages: -6 to +6, multipliers from 2/8 to 8/2 |

### Escape Formula

```
escape_chance = (player_speed * 128 / opponent_speed + 30 * escape_attempts) / 256
escape_chance = clamp(escape_chance, 0.1, 1.0)
```

- `player_speed`: effective Speed of the player's active creature
- `opponent_speed`: effective Speed of the opponent's active creature
- `escape_attempts`: number of prior failed escape attempts in this battle (starts at 0)
- Faster creatures escape more easily
- Each failed attempt increases the chance by ~12%
- Minimum 10% chance, guaranteed escape after enough attempts

## User Stories

| ID | Story | Notes |
|----|-------|-------|
| US-BTL-001 | As a player, I want to battle another player in PVP | Real-time WebSocket |
| US-BTL-002 | As a player, I want to battle wild creatures | PVE encounters |
| US-BTL-003 | As a player, I want to see turn-by-turn events | Events list per turn |
| US-BTL-004 | As a player, I want weather to affect my battles | Weather modifiers applied |
| US-BTL-005 | As a player, I want my held items to take effect | Auto-applied in combat |
| US-BTL-006 | As a player, I want to attempt to run from battle with a Speed-based chance | Escape chance calculated from Speed ratio; fails if RNG check fails |
| US-BTL-007 | As a player, I want to view my battle history | Paginated history |

## API Endpoints

### WebSocket

| Protocol | Path | Description |
|----------|------|-------------|
| WebSocket | `/v1/ws/game?token=<access_token>` | Real-time battle actions |

### REST

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/v1/battles/{battle_id}` | Required | Get battle details |
| GET | `/v1/battles/history` | Required | Get battle history (paginated) |
| GET | `/v1/battles/{battle_id}/turns` | Required | Get all turns for a battle |

## Dependencies

- **Depends on**: `core-04-player-creatures`, `core-03-creature-species`
- **Required by**: `workflow-02-wild-encounters`, `workflow-08-tournaments`

## Implementation Hints

- **Damage formula**: `((2 x level / 5 + 2) x power x A / D) / 50 + 2) x modifiers`
  - Modifiers: STAB (1.5x same-type), type effectiveness, critical hit, weather, held item, ability, random factor (0.85-1.0)
- **Type effectiveness**: 0x (immune), 0.5x (not very effective), 1x (neutral), 2x (super effective)
- **Stat stage multipliers**: Stage -6 = 2/8, -5 = 2/7, -4 = 2/6, -3 = 2/5, -2 = 2/4, -1 = 2/3, 0 = 2/2, +1 = 3/2, +2 = 4/2, +3 = 5/2, +4 = 6/2, +5 = 7/2, +6 = 8/2
- **Escape tracking**: `escape_attempts` counter stored in battle session state, reset on battle start
- **Map weather inheritance**: battles started on a map inherit the map's weather state as initial weather
