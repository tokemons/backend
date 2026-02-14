# Items & Inventory

## Overview

Item template system defining all available items (consumables, equipment, key items, currency tokens). Templates are reference data; player inventory tracks owned items via the PlayerInventory entity. Items can have effects (heal, revive, buff, capture, restore PP, cure status, boost EXP) and support external asset integration (TON/NFT).

## Domain Entities

### ItemTemplate

**Table**: `item_templates`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| slug | String(50) | UNIQUE, indexed, pattern: `^[a-z0-9-]+$` |
| name | String(100) | NOT NULL |
| description | Text | default="" |
| item_type | String(20) | default="misc" -- ItemType enum |
| stackable | Boolean | default=True |
| max_stack | Integer | nullable (null=unlimited) |
| base_buy_price | Integer | default=0 |
| base_sell_price | Integer | default=0 |
| effect_type | String(30) | default="none" -- EffectType enum |
| effect_value | Integer | default=0 |
| is_tradeable | Boolean | default=False |
| item_metadata | JSONB | nullable |
| external_asset_type | String(30) | nullable |
| external_asset_id | String(100) | nullable |
| created_at | DateTime | auto |
| updated_at | DateTime | auto |

### PlayerInventory

**Table**: `player_inventory`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| character_id | UUID | FK(player_characters.id) CASCADE, indexed |
| item_template_id | UUID | FK(item_templates.id) CASCADE, indexed |
| quantity | Integer | NOT NULL, CHECK(quantity > 0) |
| created_at | DateTime | auto |
| updated_at | DateTime | auto |

**Constraints**:
- UNIQUE(character_id, item_template_id)

### Enums

**ItemType**: `consumable`, `equipment`, `key_item`, `currency_token`, `misc`

**EffectType**: `none`, `heal_hp`, `revive`, `buff`, `capture`, `restore_pp`, `cure_status`, `boost_exp`

## Business Rules

| ID | Rule |
|----|------|
| BR-ITEM-001 | Item slug must be unique |
| BR-ITEM-002 | Templates are reference data; admin-only mutations |
| BR-ITEM-003 | Prices must be non-negative |
| BR-ITEM-004 | Max stack must be >= 1 if specified |
| BR-ITEM-005 | is_tradeable flag controls whether item can be traded/auctioned |
| BR-ITEM-006 | External asset linking supported for TON/NFT integration |
| BR-ITEM-007 | PlayerInventory quantity must be > 0; row deleted when quantity reaches 0 |
| BR-ITEM-008 | Stackable items increment quantity; non-stackable items create separate rows |
| BR-ITEM-009 | Using an item decrements quantity and applies effect (heal_hp, restore_pp, cure_status, etc.) |

## User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-ITEM-001 | As a player, I want to browse available item templates | Paginated list with type filtering |
| US-ITEM-002 | As a player, I want to view item details | Lookup by UUID or slug |
| US-ITEM-003 | As an admin, I want to create/update/delete item templates | Full CRUD with validation |
| US-ITEM-004 | As a player, I want to view my inventory | Paginated list of owned items with quantities |
| US-ITEM-005 | As a player, I want to use an item from my inventory | Effect applied to target creature; quantity decremented |

## API Endpoints

### Item Templates

| Method | Path | Auth | Response | Description |
|--------|------|------|----------|-------------|
| GET | `/v1/items` | Optional | PaginatedResponse[ItemTemplateReadDTO] | List items with pagination |
| GET | `/v1/items/{item_id}` | Optional | ItemTemplateReadDTO | Get item by UUID |
| GET | `/v1/items/slug/{slug}` | Optional | ItemTemplateReadDTO | Get item by slug |
| POST | `/v1/items` | Admin | ItemTemplateReadDTO (201) | Create item template |
| PATCH | `/v1/items/{item_id}` | Admin | ItemTemplateReadDTO | Update item template |
| DELETE | `/v1/items/{item_id}` | Admin | 204 No Content | Delete item template |

### Player Inventory

| Method | Path | Auth | Response | Description |
|--------|------|------|----------|-------------|
| GET | `/v1/inventory` | Required | PaginatedResponse[PlayerInventoryReadDTO] | List player's inventory |
| GET | `/v1/inventory/{item_template_id}` | Required | PlayerInventoryReadDTO | Get specific item in inventory |
| POST | `/v1/inventory/use` | Required | UseItemResponseDTO | Use an item on a target creature |

## Dependencies

- **Required by**: workflow-01-battle-system (held items), workflow-04-evolution (item triggers), workflow-06-quests (item rewards), workflow-07-shops-trading-auctions

## Implementation Hints

- Services: `ItemTemplateService`, `PlayerInventoryService`
- PlayerInventory tracks per-character item ownership with quantities
- Using an item routes through `PlayerInventoryService.use_item()` which validates ownership, applies the effect, and decrements quantity
- External asset fields (`external_asset_type`, `external_asset_id`) allow linking item templates to TON NFTs or other blockchain assets
- Stackable items with `max_stack=null` have unlimited stacking
- New effect types: `restore_pp` (restores PP for creature moves), `cure_status` (removes status conditions), `boost_exp` (temporary EXP multiplier)
