# Player Characters

## Overview

Each user has one PlayerCharacter, which serves as their in-game identity. Characters have a display name, position tracking (x, y, direction, current map), and starting currency. On creation, characters spawn on a default map and receive initial GOLD and tokeCOIN balances. Rebate credits from failed on-chain catches are tracked in a separate RebateAccount entity.

## Domain Entities

### PlayerCharacter
**Table**: `player_characters`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique character identifier |
| user_id | String(64) | FK(users.public_key), UNIQUE, indexed | Owning user's public key |
| display_name | String(50) | NOT NULL | In-game display name |
| current_map_id | UUID | FK(maps.id), nullable, indexed | Current map location |
| x | Integer | default=0 | X coordinate on current map |
| y | Integer | default=0 | Y coordinate on current map |
| direction | String(10) | default="down" | Facing direction (up/down/left/right) |
| last_active_at | DateTime | nullable | Last activity timestamp |
| created_at | DateTime | NOT NULL | Record creation timestamp |
| updated_at | DateTime | NOT NULL | Last update timestamp |

### RebateAccount
**Table**: `rebate_accounts`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique rebate account identifier |
| character_id | UUID | FK(player_characters.id), UNIQUE, indexed | Owning character (one-to-one) |
| rebate_credits | BigInteger | default=0 | Accumulated nanoTON credits from failed on-chain catches |
| total_failed_catches | Integer | default=0 | Total count of failed on-chain catch attempts |
| last_failed_catch_at | DateTime | nullable | Timestamp of last failed on-chain catch |
| created_at | DateTime | NOT NULL | Record creation timestamp |
| updated_at | DateTime | NOT NULL | Last update timestamp |

### Direction
**Enum**: `Direction`

| Value | Description |
|-------|-------------|
| UP | Facing up |
| DOWN | Facing down |
| LEFT | Facing left |
| RIGHT | Facing right |

## Business Rules

| ID | Rule |
|----|------|
| BR-CHAR-001 | One character per user (UNIQUE user_id constraint) |
| BR-CHAR-002 | Display names must be unique across all characters |
| BR-CHAR-003 | Default spawn position taken from map's default_spawn_x/y |
| BR-CHAR-004 | Starting currency account (GOLD) created on character creation |
| BR-CHAR-005 | Starting tokeCOIN account created on character creation; amount configurable via env/config |
| BR-CHAR-006 | Auto-generated display name pattern: Player_{user_id[:8]} if not provided |
| BR-CHAR-007 | Position update records x, y, direction, updated_at |
| BR-CHAR-008 | Map change validates map exists before updating current_map_id |
| BR-CHAR-009 | RebateAccount auto-created when first rebate credit is issued |

## User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-CHAR-001 | As a player, I want to create my character with a display name so that I have an in-game identity | Character created with starting position on default map and initial GOLD + tokeCOIN balances |
| US-CHAR-002 | As a player, I want to view my character profile so that I can see my stats and position | GET /characters/me returns full character data including position and currencies |
| US-CHAR-003 | As a player, I want to update my display name so that I can personalize my identity | Name validated for uniqueness before update |
| US-CHAR-004 | As a player, I want to see other players on the same map so that I can interact with them | Public profiles available via /characters/{id}/public |
| US-CHAR-005 | As an admin, I want to list all characters so that I can manage the player base | Paginated list with full character data |

## API Endpoints

| Method | Path | Auth | Description | Request | Response |
|--------|------|------|-------------|---------|----------|
| GET | `/v1/characters/me` | Required | Get the current user's character | - | PlayerCharacterReadDTO or null |
| POST | `/v1/characters/me` | Required | Create a character for the current user | PlayerCharacterCreateDTO | PlayerCharacterReadDTO (201) |
| PATCH | `/v1/characters/me` | Required | Update the current user's character | PlayerCharacterUpdateDTO | PlayerCharacterReadDTO |
| GET | `/v1/characters` | Admin | List all characters with pagination | limit, offset query params | PaginatedResponse[PlayerCharacterReadDTO] |
| GET | `/v1/characters/{id}/public` | Required | Get a character's public profile | - | PlayerCharacterPublicDTO |
| GET | `/v1/characters/{id}` | Admin | Get a character by ID (full detail) | - | PlayerCharacterReadDTO |

## Dependencies

- Depends on: core-01-authentication, core-05-maps-world
- Required by: core-04-player-creatures, core-07-currency, workflow-05-breeding, workflow-08-tournaments

## Implementation Hints

- Service: `PlayerCharacterService`
- Character dependency helper: `get_character_id()` for use in other modules
- Rebate fields moved to `RebateAccount` (one-to-one with PlayerCharacter) for separation of blockchain concerns from core game entity
- Starting tokeCOIN balance configurable via `ECONOMY__STARTING_TOKECOIN` env var
