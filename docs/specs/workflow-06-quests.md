# Quest System

## Overview

Template-based quest system with NPC givers, multi-step objectives, branching paths, rewards, prerequisites, and repeatable/one-time types. Quests track player progress per step with auto-complete (when no turn-in NPC) or manual NPC turn-in. Game events trigger step progress via a dedicated trigger service. Rewards include currency, items, and creatures, with branch-specific reward filtering.

## Domain Entities

### QuestTemplate

**Table**: `quest_templates`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| slug | String(100) | UNIQUE, indexed |
| name | String(200) | NOT NULL |
| description | Text | default="" |
| short_description | String(500) | default="" |
| quest_type | String(20) | default="one_time" (QuestType enum value) |
| prerequisites | JSONB | nullable ({required_quests:[], min_level:N, operator:"AND"}) |
| branch_info | JSONB | nullable ({branch_id:"path_a", parent_quest_slug:"main"}) |
| chain_order | Integer | default=0 |
| quest_giver_npc_id | UUID | FK(npcs.id) ON DELETE SET NULL, nullable, indexed |
| turn_in_npc_id | UUID | FK(npcs.id) ON DELETE SET NULL, nullable |
| auto_start_trigger | JSONB | nullable ({event_type:"zone_enter", map_id:"uuid"}) |
| repeat_cooldown_minutes | Integer | nullable |
| max_completions | Integer | nullable (null = unlimited) |
| is_hidden | Boolean | default=False |
| sort_order | Integer | default=0 |
| is_active | Boolean | default=True |
| created_at | DateTime | default=now |
| updated_at | DateTime | default=now, onupdate=now |

### QuestStep

**Table**: `quest_steps`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| quest_id | UUID | FK(quest_templates.id) ON DELETE CASCADE, indexed |
| step_order | Integer | default=0 |
| description | String(500) | NOT NULL |
| hint | String(500) | nullable |
| trigger_event_type | String(50) | NOT NULL (TriggerEventType enum value) |
| trigger_conditions | JSONB | default={} (e.g., {species_id:"uuid"}, {map_id:"uuid"}) |
| required_count | Integer | default=1 |
| is_optional | Boolean | default=False |

**Indexes**:
- `ix_quest_steps_quest_order` on (quest_id, step_order)

### QuestReward

**Table**: `quest_rewards`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| quest_id | UUID | FK(quest_templates.id) ON DELETE CASCADE, indexed |
| reward_type | String(20) | NOT NULL (RewardType enum value) |
| currency_code | String(20) | nullable |
| currency_amount | Integer | nullable |
| item_template_id | UUID | FK(item_templates.id) ON DELETE SET NULL, nullable |
| item_quantity | Integer | nullable |
| creature_species_id | UUID | FK(creature_species.id) ON DELETE SET NULL, nullable |
| creature_level | Integer | nullable |
| branch_id | String(50) | nullable (for branch-specific rewards) |

### PlayerQuest

**Table**: `player_quests`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| character_id | UUID | FK(player_characters.id) ON DELETE CASCADE, indexed |
| quest_id | UUID | FK(quest_templates.id) ON DELETE CASCADE, indexed |
| status | String(20) | default="in_progress" (QuestStatus enum value) |
| selected_branch_id | String(50) | nullable |
| started_at | DateTime | default=now |
| completed_at | DateTime | nullable |
| completion_count | Integer | default=0 |
| last_completed_at | DateTime | nullable |
| created_at | DateTime | default=now |
| updated_at | DateTime | default=now, onupdate=now |

**Indexes**:
- `ix_player_quests_char_quest` on (character_id, quest_id)
- `ix_player_quests_char_status` on (character_id, status)

### PlayerQuestStep

**Table**: `player_quest_steps`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| player_quest_id | UUID | FK(player_quests.id) ON DELETE CASCADE, indexed |
| quest_step_id | UUID | FK(quest_steps.id) ON DELETE CASCADE, indexed |
| current_count | Integer | default=0 |
| is_completed | Boolean | default=False |
| completed_at | DateTime | nullable |

**Constraints**:
- UNIQUE(player_quest_id, quest_step_id)

### QuestType enum

`one_time`, `repeatable`

### QuestStatus enum

`locked`, `available`, `in_progress`, `completed`

### TriggerEventType enum (15 values)

`npc_talk`, `zone_enter`, `level_reach`, `quest_complete`, `item_acquire`, `creature_capture`, `creature_defeat`, `trainer_defeated`, `pvp_battle_win`, `creature_level_up`, `map_visit`, `item_collect`, `item_use`, `trade_complete`, `talk_to_npc`

### RewardType enum

`currency`, `item`, `creature`

## Business Rules

| ID | Rule |
|----|------|
| BR-QST-001 | Prerequisites must be met: all required_quests completed (AND operator) |
| BR-QST-002 | One-time quests can only be completed once per character (slug tracked in completed_slugs) |
| BR-QST-003 | Repeatable quests: cooldown check via repeat_cooldown_minutes, max_completions check |
| BR-QST-004 | Cannot accept a quest that is already in progress |
| BR-QST-005 | All required steps must be complete before quest completion (optional steps skippable) |
| BR-QST-006 | If turn_in_npc_id is null, quest auto-completes when all required steps are done |
| BR-QST-007 | Rewards granted on completion: currency (GOLD or TOKECOIN), items (added to inventory), creatures (granted at specified level) |
| BR-QST-008 | Abandoning one-time quest: delete PlayerQuest record; repeatable quest: reset status to available |
| BR-QST-009 | Branch choice recorded in selected_branch_id; branch-specific rewards only granted if branch_id matches |
| BR-QST-010 | Quest must be active (is_active=True) to be accepted |
| BR-QST-011 | Repeatable quests that were previously completed can be re-accepted: progress and step counters reset |
| BR-QST-012 | Trigger conditions use flexible JSONB matching: empty conditions match any event, otherwise all keys must match |
| BR-QST-013 | Auto-start triggers: quests with auto_start_trigger field can be started automatically when matching events occur |
| BR-QST-014 | Completion count incremented on each completion; last_completed_at updated for cooldown tracking |

## User Stories

| ID | Story | Notes |
|----|-------|-------|
| US-QST-001 | As a player, I want to see available quests from NPCs or globally | Filtered by prerequisites, shows status and can_accept flag |
| US-QST-002 | As a player, I want to accept a quest to start tracking progress | Initializes PlayerQuest and PlayerQuestStep records |
| US-QST-003 | As a player, I want my quest step progress to update from game events | QuestTriggerService processes events, increments step counters |
| US-QST-004 | As a player, I want to turn in completed quests for rewards | Currency, items, and/or creatures granted |
| US-QST-005 | As a player, I want to abandon quests I no longer want | One-time: record deleted; repeatable: reset to available |
| US-QST-006 | As a player, I want to see my active quests and their detailed progress | Step-by-step progress with current/required counts |
| US-QST-007 | As an admin, I want to create quest templates with steps and rewards | Full template CRUD with step and reward management |
| US-QST-008 | As a player, I want quests to auto-complete when all steps are done and no NPC turn-in required | Automatic completion check after step progress |

## API Endpoints

| Method | Path | Auth | Description | Response |
|--------|------|------|-------------|----------|
| GET | `/v1/quests/available` | Required | Get available quests for player (query: npc_id) | list[QuestAvailabilityDTO] |
| GET | `/v1/quests/active` | Required | Get all in-progress quests for player | list[PlayerQuestReadDTO] |
| GET | `/v1/quests/{quest_id}/progress` | Required | Get detailed progress for a specific quest | PlayerQuestReadDTO |
| POST | `/v1/quests/{quest_id}/accept` | Required | Accept a quest | PlayerQuestReadDTO |
| POST | `/v1/quests/{quest_id}/abandon` | Required | Abandon an in-progress quest | {message: "Quest abandoned"} |
| POST | `/v1/quests/{quest_id}/complete` | Required | Turn in completed quest (query: branch_choice) | QuestCompletedDTO |
| GET | `/v1/quests/templates` | None | Get all active quest templates (public info) | list[QuestTemplateSimpleDTO] |
| GET | `/v1/quests/templates/{quest_id}` | None | Get quest template details | QuestTemplateReadDTO |
| GET | `/v1/quests/templates/slug/{slug}` | None | Get quest template by slug | QuestTemplateReadDTO |
| GET | `/v1/quests/npc/{npc_id}` | None | Get all quests for a specific NPC | list[QuestTemplateSimpleDTO] |
| POST | `/v1/quests/admin/templates` | Admin | Create new quest template | QuestTemplateReadDTO |
| PUT | `/v1/quests/admin/templates/{quest_id}` | Admin | Update quest template | QuestTemplateReadDTO |
| DELETE | `/v1/quests/admin/templates/{quest_id}` | Admin | Delete quest template | {message: "Quest template deleted"} |
| POST | `/v1/quests/admin/templates/{quest_id}/steps` | Admin | Add step to quest | QuestStepReadDTO |
| POST | `/v1/quests/admin/templates/{quest_id}/rewards` | Admin | Add reward to quest | QuestRewardReadDTO |

## Dependencies

- **Depends on**: `core-08-npcs`, `core-06-items-inventory`, `core-07-currency`, `core-03-creature-species`, `core-04-player-creatures`
- **Integration**: Triggers from battles (creature_defeat, pvp_battle_win, trainer_defeated), captures (creature_capture), trades (trade_complete), map navigation (zone_enter, map_visit), items (item_acquire, item_collect, item_use), NPCs (npc_talk, talk_to_npc), leveling (level_reach, creature_level_up)

## Implementation Hints

- **Services**: `QuestService` (CRUD, acceptance, completion), `QuestTriggerService` (event processing, step progress), `QuestRewardService` (reward granting)
- **Event handler** connects game events to the trigger service
- **15 trigger event types** for step completion, covering the full range of gameplay actions
- **Condition matching**: empty conditions = always match; otherwise all key-value pairs must match; supports UUID type coercion and min_level/max_level range checks
- **Auto-start triggers**: Quests with `auto_start_trigger` JSONB field are automatically offered/started when matching events occur (e.g., entering a zone)
- **Reward granting**: dispatches to `CurrencyService`, `InventoryService`, or `PlayerCreatureService` based on reward_type; branch-specific rewards filtered by selected_branch_id
- **Cooldown calculation**: `last_completed_at + timedelta(minutes=repeat_cooldown_minutes)` compared to current time
