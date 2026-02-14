# Maps & World

## Overview

Tile-based map system with collision detection, portals between maps, and an editor. Maps have layers, spawn points, NPCs, warp zones, weather, and access conditions. Collision data stored as 2D array [y][x] (0=walkable, 1=blocked). Each map can have a weather state that affects creature spawns and battles, and configurable access conditions to gate progression.

## Domain Entities

### Map

**Table**: `maps`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| slug | String(50) | UNIQUE, NOT NULL, pattern: `^[a-z0-9-]+$` |
| name | String(100) | NOT NULL |
| description | Text | nullable |
| tiled_map_path | String(255) | NOT NULL -- path to Tiled JSON |
| width | Integer | NOT NULL, gt 0 |
| height | Integer | NOT NULL, gt 0 |
| default_spawn_x | Integer | NOT NULL, default=0 |
| default_spawn_y | Integer | NOT NULL, default=0 |
| collision_data | JSONB list[list[int]] | nullable -- [y][x], 0=walkable, 1=blocked |
| weather | String(20) | default="clear" -- Weather enum |
| access_conditions | JSONB | nullable -- access gate configuration |
| created_at | DateTime | auto |
| updated_at | DateTime | auto |

### Weather
**Enum**: Map weather state

| Value | Description |
|-------|-------------|
| clear | Default, no weather effects |
| sun | Boosts Fire, weakens Water; enables Chlorophyll speed |
| rain | Boosts Water, weakens Fire; enables Swift Swim speed |
| sandstorm | Damages non-Rock/Ground/Steel; enables Sand Rush speed |
| hail | Damages non-Ice; enables Slush Rush speed |

### Access Conditions (JSONB schema)

| Field | Type | Description |
|-------|------|-------------|
| min_level | Integer | nullable — Minimum creature level to enter |
| required_badges | list[String] | nullable — Badge slugs required for access |
| required_quests | list[UUID] | nullable — Quest IDs that must be completed |

Example:
```json
{
  "min_level": 30,
  "required_badges": ["boulder-badge", "cascade-badge"],
  "required_quests": ["550e8400-e29b-41d4-a716-446655440000"]
}
```

### MapPortal

**Table**: `map_portals`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| from_map_id | UUID | FK(maps.id) CASCADE, indexed |
| from_x | Integer | NOT NULL |
| from_y | Integer | NOT NULL |
| width | Integer | NOT NULL, default=1 |
| height | Integer | NOT NULL, default=1 |
| to_map_id | UUID | FK(maps.id) CASCADE, indexed |
| to_x | Integer | NOT NULL |
| to_y | Integer | NOT NULL |
| conditions | JSONB | nullable (level, item requirements) |
| name | String(100) | nullable |
| is_active | Boolean | default=True |

**Indexes**:
- `ix_map_portals_from_map_position` (from_map_id, from_x, from_y)

## Business Rules

| ID | Rule |
|----|------|
| BR-MAP-001 | Slug must be unique, pattern `^[a-z0-9-]+$` |
| BR-MAP-002 | Position validation: 0 <= x < width, 0 <= y < height |
| BR-MAP-003 | Frontend format uses fixed tile_size=32 pixels |
| BR-MAP-004 | Collision data format: collision_data[y][x] (0=walkable, 1=blocked) |
| BR-MAP-005 | Missing collision data = all tiles walkable |
| BR-MAP-006 | Out-of-bounds positions treated as not walkable |
| BR-MAP-007 | Portal source/destination must be within map bounds |
| BR-MAP-008 | Inactive portals cannot be used |
| BR-MAP-009 | Portal area: from_x <= x < from_x + width, from_y <= y < from_y + height |
| BR-MAP-010 | Collision dimensions must match map width/height |
| BR-MAP-011 | Bulk collision updates max 10,000 tiles per request |
| BR-MAP-012 | Region fill cannot extend beyond map bounds |
| BR-MAP-013 | Map weather affects wild creature spawns and battle modifiers on that map |
| BR-MAP-014 | Access conditions checked on map entry; player denied if conditions not met |
| BR-MAP-015 | Access conditions are optional; null means unrestricted access |

## User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-MAP-001 | As a player, I want to view the current map layout | Map data returned in frontend-compatible format with tile_size=32 |
| US-MAP-002 | As a player, I want to move through portals between maps | Portal conditions checked; inactive portals rejected |
| US-MAP-003 | As an admin, I want to create and edit maps | Full CRUD with collision editor support |
| US-MAP-004 | As an admin, I want to place portals between maps | Source/destination validated within map bounds |
| US-MAP-005 | As an admin, I want to edit collision data in bulk | Tile, bulk, and region fill modes supported up to 10,000 tiles |
| US-MAP-006 | As a player, I want to see the current weather on the map | Weather state included in map data response |
| US-MAP-007 | As a player, I want to be prevented from entering maps I haven't unlocked | Access conditions checked on entry; clear error message returned if denied |

## API Endpoints

### Maps

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/v1/maps` | Optional | List all maps |
| GET | `/v1/maps/{map_id}` | Optional | Get map by UUID |
| GET | `/v1/maps/slug/{slug}` | Optional | Get map by slug |
| POST | `/v1/maps` | Admin | Create map |
| PATCH | `/v1/maps/{map_id}` | Admin | Update map |
| DELETE | `/v1/maps/{map_id}` | Admin | Delete map |

### Portals

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/v1/maps/{map_id}/portals` | Optional | List portals for map |
| POST | `/v1/maps/portals` | Admin | Create portal |
| GET | `/v1/maps/portals/{portal_id}` | Optional | Get portal by UUID |
| PATCH | `/v1/maps/portals/{portal_id}` | Admin | Update portal |
| DELETE | `/v1/maps/portals/{portal_id}` | Admin | Delete portal |

### Collision

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/v1/maps/{map_id}/collision` | Admin | Get collision data |
| PUT | `/v1/maps/{map_id}/collision` | Admin | Replace full collision data |
| PATCH | `/v1/maps/{map_id}/collision/tiles` | Admin | Update individual tiles (bulk) |
| PATCH | `/v1/maps/{map_id}/collision/region` | Admin | Region fill operation |

### Editor

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/v1/maps/{map_id}/editor` | Admin | Get all editable data for map |

## Dependencies

- **Required by**: core-02-characters, core-08-npcs, workflow-02-wild-encounters

## Implementation Hints

- Services: `MapService`, `MapPortalService`, `MapCollisionService`, `CollisionEditorService`
- Ground layer auto-generated with tile ID 1 (grass) for frontend rendering
- Collision data is stored as a 2D JSONB array indexed [y][x] for row-major access
- Portal area is rectangular, defined by (from_x, from_y) origin and (width, height) dimensions
- Weather field uses the same Weather enum as the battle system; battles initiated on a map inherit the map's weather state
- Access conditions are validated server-side on map transition (portal use or teleport)
