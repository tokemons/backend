# NPCs

## Overview

Non-player characters placed on maps with position, branching dialogue trees, and quest integration. NPCs have types (quest_giver, shopkeeper, healer, officer, generic) that determine their behavior. NPCs face a direction, can be activated/deactivated, and provide quest availability indicators. Dialogue supports branching choices and context-dependent responses based on quest progress and time of day.

## Domain Entities

### NPC

**Table**: `npcs`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| slug | String(50) | UNIQUE, indexed, pattern: `^[a-z0-9-]+$` |
| name | String(100) | NOT NULL |
| npc_type | String(20) | NOT NULL, default="generic" -- NPCType enum |
| map_id | UUID | FK(maps.id) CASCADE, indexed |
| x | Integer | NOT NULL |
| y | Integer | NOT NULL |
| sprite_id | String(100) | nullable |
| direction | String(10) | default="down", pattern: `^(up|down|left|right)$` |
| is_active | Boolean | default=True |
| shop_id | UUID | FK(shops.id), nullable | Linked shop (for shopkeeper type) |
| created_at | DateTime | auto |
| updated_at | DateTime | auto |

**Indexes**:
- `ix_npcs_map_position` (map_id, x, y)

**Relationships**:
- `map` -> Map (lazy="joined")
- `dialogue_nodes` -> list[DialogueNode] (one-to-many)

### NPCType
**Enum**: NPC behavior type

| Value | Description |
|-------|-------------|
| generic | Default NPC, dialogue only |
| quest_giver | Offers and receives quests |
| shopkeeper | Linked to a shop; opens shop interface on interaction |
| healer | Heals player's party to full HP/PP on interaction |
| officer | Guard/police NPC; may block areas or provide safety tips |

### DialogueNode

**Table**: `dialogue_nodes`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| npc_id | UUID | FK(npcs.id) CASCADE, indexed |
| node_key | String(50) | NOT NULL | Node identifier within the NPC's dialogue tree |
| text | Text | NOT NULL | Dialogue text displayed to the player |
| is_root | Boolean | default=False | Whether this is the default starting node |
| condition | JSONB | nullable | Conditions to select this node (see below) |
| sort_order | Integer | default=0 | Priority when multiple root nodes match conditions |
| created_at | DateTime | auto |
| updated_at | DateTime | auto |

**Constraints**:
- UNIQUE(npc_id, node_key)

### DialogueCondition (JSONB schema)

| Field | Type | Description |
|-------|------|-------------|
| quest_id | UUID | nullable — Quest that must be in specific state |
| quest_status | String | nullable — Required quest status (e.g., "in_progress", "completed") |
| time_period | String | nullable — Time period (dawn, day, dusk, night) |
| min_level | Integer | nullable — Minimum player creature level |

Example:
```json
{
  "quest_id": "550e8400-e29b-41d4-a716-446655440000",
  "quest_status": "in_progress",
  "time_period": "night"
}
```

### DialogueChoice

**Table**: `dialogue_choices`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| from_node_id | UUID | FK(dialogue_nodes.id) CASCADE, indexed |
| to_node_id | UUID | FK(dialogue_nodes.id), nullable | Next node (null = end conversation) |
| label | String(200) | NOT NULL | Choice text shown to the player |
| sort_order | Integer | default=0 | Display order of choices |
| action | JSONB | nullable | Optional action triggered on selection |

### DialogueAction (JSONB schema)

| Field | Type | Description |
|-------|------|-------------|
| type | String | Action type: "start_quest", "heal_party", "open_shop", "give_item" |
| quest_id | UUID | nullable — Quest to start |
| item_template_id | UUID | nullable — Item to give |
| item_quantity | Integer | nullable — Quantity to give |

## Business Rules

| ID | Rule |
|----|------|
| BR-NPC-001 | Slug must be unique |
| BR-NPC-002 | Direction must be one of: up, down, left, right |
| BR-NPC-003 | Indexed by (map_id, x, y) for efficient position lookup |
| BR-NPC-004 | Inactive NPCs hidden from public endpoints |
| BR-NPC-005 | Quest availability checks: skip if quest is in-progress, skip if completed (one-time), skip if quest is inactive |
| BR-NPC-006 | Turn-in ready when quest has all steps completed but has not yet been turned in |
| BR-NPC-007 | Only NPCs with quest status (available or turn-in ready) included in quest status response |
| BR-NPC-008 | Dialogue root node selected by evaluating conditions (quest state, time of day) in sort_order priority |
| BR-NPC-009 | Shopkeeper NPCs must have a linked shop_id; interaction opens the shop |
| BR-NPC-010 | Healer NPCs restore all party creatures to full HP and PP on interaction; configurable names via admin |
| BR-NPC-011 | Officer NPCs provide dialogue and may gate access to areas; configurable names via admin |
| BR-NPC-012 | If no conditional root node matches, fall back to the unconditional root node (condition=null) |

## User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-NPC-001 | As a player, I want to see NPCs on my current map | Only active NPCs listed for the given map_id |
| US-NPC-002 | As a player, I want to talk to an NPC and navigate dialogue choices | Dialogue tree returned starting from context-appropriate root node; player choices lead to next nodes |
| US-NPC-003 | As a player, I want to see quest indicators on NPCs | Endpoint returns available quests and turn-in ready status per NPC |
| US-NPC-004 | As an admin, I want to place and configure NPCs on maps | Full CRUD including inactive NPCs |
| US-NPC-005 | As a player, I want to interact with a healer NPC to restore my party | Party fully healed on interaction |
| US-NPC-006 | As a player, I want to interact with a shopkeeper NPC to open their shop | Shop interface opens with linked shop's inventory |

## API Endpoints

### Public

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/v1/npcs/map/{map_id}` | Optional | List active NPCs on a map (simple view) |
| GET | `/v1/npcs/map/{map_id}/quest-status` | Required | Get NPCs with quest availability/turn-in status |
| GET | `/v1/npcs/{npc_id}` | Optional | Get NPC by UUID |
| GET | `/v1/npcs/slug/{slug}` | Optional | Get NPC by slug |
| GET | `/v1/npcs/{npc_id}/dialogue` | Required | Get dialogue tree starting from context-appropriate root node |
| POST | `/v1/npcs/{npc_id}/dialogue/{node_key}/choose` | Required | Select a dialogue choice, returns next node or triggers action |
| POST | `/v1/npcs/{npc_id}/interact` | Required | Interact with NPC (heal, open shop, etc. based on type) |

### Admin

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/v1/npcs/admin/map/{map_id}` | Admin | List all NPCs on a map (including inactive) |
| POST | `/v1/npcs/admin` | Admin | Create NPC |
| PUT | `/v1/npcs/admin/{npc_id}` | Admin | Update NPC |
| DELETE | `/v1/npcs/admin/{npc_id}` | Admin | Delete NPC |
| POST | `/v1/npcs/admin/{npc_id}/dialogue` | Admin | Create/update dialogue tree for NPC |

## Dependencies

- **Depends on**: core-05-maps-world
- **Required by**: workflow-06-quests (quest_giver_npc_id, turn_in_npc_id)

## Implementation Hints

- Services: `NPCService`, `DialogueService`
- Quest status integrates with quest template and player quest repositories to determine available and turn-in ready quests per NPC
- The `map` relationship uses `lazy="joined"` for eager loading to avoid N+1 queries when listing NPCs
- Position index `(map_id, x, y)` enables efficient spatial lookups for NPCs on a given map tile
- Dialogue tree: each NPC has multiple DialogueNode entries forming a directed graph via DialogueChoice edges
- Root node selection: evaluates all `is_root=True` nodes, filters by condition match, picks highest priority (lowest sort_order); falls back to unconditional root
- Healer/shopkeeper/officer names are set per-NPC via admin, allowing customization (e.g., different names per city)
