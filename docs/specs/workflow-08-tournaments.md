# Tournament System

## Overview

Player-created tournaments with registration, single-elimination bracket generation, match management, and prize distribution. Entry fees with refund on cancellation or withdrawal. Creator-managed lifecycle from draft through completion. Bracket auto-generates rounds, handles byes for non-power-of-2 participant counts, and advances winners through linked matches.

## Domain Entities

### Tournament

**Table**: `tournaments`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| name | String(100) | NOT NULL |
| description | String(1000) | nullable |
| format | String(30) | default="single_elimination" (TournamentFormat enum value) |
| status | String(20) | default="draft" (TournamentStatus enum value) |
| battle_format | String(10) | default="1v1" |
| max_participants | Integer | default=16 |
| min_participants | Integer | default=2 |
| registration_start | DateTime(TZ) | NOT NULL |
| registration_end | DateTime(TZ) | NOT NULL |
| started_at | DateTime(TZ) | nullable |
| finished_at | DateTime(TZ) | nullable |
| prizes | JSONB | nullable (e.g., {"1": 1000, "2": 500, "3": 250}) |
| entry_fee | Integer | default=0 |
| created_by | UUID | FK(player_characters.id) ON DELETE CASCADE, indexed |
| created_at | DateTime(TZ) | default=now |
| updated_at | DateTime(TZ) | default=now, onupdate=now |

**Indexes**:
- `ix_tournaments_status` on (status)
- `ix_tournaments_registration_dates` on (registration_start, registration_end)

### TournamentRegistration

**Table**: `tournament_registrations`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| tournament_id | UUID | FK(tournaments.id) ON DELETE CASCADE, indexed |
| character_id | UUID | FK(player_characters.id) ON DELETE CASCADE |
| status | String(20) | default="confirmed" (RegistrationStatus enum value) |
| seed | Integer | nullable |
| final_placement | Integer | nullable |
| registered_at | DateTime(TZ) | default=now |

**Constraints**:
- UNIQUE(tournament_id, character_id) named `uq_tournament_registration`

**Indexes**:
- `ix_tournament_registrations_character` on (character_id)

### TournamentRound

**Table**: `tournament_rounds`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| tournament_id | UUID | FK(tournaments.id) ON DELETE CASCADE, indexed |
| round_number | Integer | NOT NULL |
| name | String(50) | nullable (e.g., "Finals", "Semifinals", "Quarterfinals") |
| status | String(20) | default="pending" (pending/in_progress/completed) |
| started_at | DateTime(TZ) | nullable |
| completed_at | DateTime(TZ) | nullable |

**Constraints**:
- UNIQUE(tournament_id, round_number) named `uq_tournament_round`

### TournamentMatch

**Table**: `tournament_matches`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| tournament_id | UUID | FK(tournaments.id) ON DELETE CASCADE, indexed |
| round_id | UUID | FK(tournament_rounds.id) ON DELETE CASCADE |
| player_1_id | UUID | FK(player_characters.id) ON DELETE CASCADE |
| player_2_id | UUID | FK(player_characters.id) ON DELETE CASCADE, nullable (NULL for byes) |
| battle_id | UUID | FK(battles.id) ON DELETE SET NULL, nullable |
| status | String(20) | default="pending" (MatchStatus enum value) |
| winner_id | UUID | nullable |
| position_in_round | Integer | NOT NULL (for bracket positioning) |
| next_match_id | UUID | FK(tournament_matches.id) ON DELETE SET NULL, nullable |
| scheduled_at | DateTime(TZ) | nullable |
| started_at | DateTime(TZ) | nullable |
| completed_at | DateTime(TZ) | nullable |

**Indexes**:
- `ix_tournament_matches_round` on (round_id)
- `ix_tournament_matches_players` on (player_1_id, player_2_id)

### TournamentFormat enum

`single_elimination`, `double_elimination`, `swiss`, `round_robin`

### TournamentStatus enum

`draft`, `registration`, `in_progress`, `completed`, `cancelled`

### MatchStatus enum

`pending`, `ready`, `in_progress`, `completed`, `forfeit`, `bye`

### RegistrationStatus enum

`confirmed`, `withdrawn`, `eliminated`

## Business Rules

| ID | Rule |
|----|------|
| BR-TRN-001 | registration_start must be in the future; registration_end must be after registration_start |
| BR-TRN-002 | min_participants cannot exceed max_participants |
| BR-TRN-003 | Only the creator (created_by) can update, open, cancel, start, or distribute prizes |
| BR-TRN-004 | Updates only allowed in DRAFT or REGISTRATION status |
| BR-TRN-005 | Registration: tournament must be in REGISTRATION status, current time within registration window, capacity not full |
| BR-TRN-006 | Entry fee deducted on registration via CurrencyService (reason: TOURNAMENT_ENTRY_FEE) |
| BR-TRN-007 | Withdrawal: refund entry fee (reason: TOURNAMENT_WITHDRAWAL_REFUND); cannot withdraw after IN_PROGRESS or COMPLETED |
| BR-TRN-008 | Cancellation: refund all confirmed participants' entry fees (reason: TOURNAMENT_REFUND); cannot cancel if COMPLETED |
| BR-TRN-009 | Re-registration allowed if previously WITHDRAWN (status reset to CONFIRMED); not allowed if ELIMINATED |
| BR-TRN-010 | Bracket generation: requires >= min_participants confirmed; bracket_size rounded up to next power of 2; byes fill remaining slots |
| BR-TRN-011 | Bye matches auto-completed: status set to BYE, winner = non-bye player, winner advanced to next match |
| BR-TRN-012 | Forfeit: opponent declared winner, forfeiting player marked ELIMINATED, winner advances to next_match_id |
| BR-TRN-013 | Match completion: loser marked ELIMINATED in registrations, winner advanced to next match, round completion checked |
| BR-TRN-014 | Round auto-progression: when all matches in current round complete, round marked "completed" and next pending round starts |
| BR-TRN-015 | Tournament auto-completion: when no pending rounds remain, tournament status set to COMPLETED |
| BR-TRN-016 | Prize distribution: creator-triggered, uses JSONB prizes config (placement -> amount), currency granted via CurrencyService (reason: TOURNAMENT_PRIZE) |
| BR-TRN-017 | Placement calculation: 1st = finals winner, 2nd = finals loser, 3rd/4th = semifinal losers |
| BR-TRN-018 | Only SINGLE_ELIMINATION format currently supported; other formats raise ValidationError |
| BR-TRN-019 | TOURNAMENT_MIN_PARTICIPANTS = 2, TOURNAMENT_MAX_PARTICIPANTS = 256 |
| BR-TRN-020 | TOURNAMENT_MATCH_TIMEOUT_MINUTES = 30, TOURNAMENT_FORFEIT_NO_SHOW_MINUTES = 10 |
| BR-TRN-021 | Cannot start match unless status is READY; cannot complete match unless status is IN_PROGRESS |
| BR-TRN-022 | Battle results callback: `handle_battle_result()` links battle outcomes to tournament match completion |

## User Stories

| ID | Story | Notes |
|----|-------|-------|
| US-TRN-001 | As a player, I want to create a tournament with custom settings | Draft status, configurable format/participants/fees/prizes |
| US-TRN-002 | As a player, I want to register for a tournament and pay entry fee | Fee deducted, registration confirmed |
| US-TRN-003 | As a player, I want to withdraw before tournament starts and get a refund | Entry fee refunded, status set to WITHDRAWN |
| US-TRN-004 | As a player, I want to view the tournament bracket | Visual bracket data with round names and match statuses |
| US-TRN-005 | As a player, I want to forfeit a match if I cannot continue | Opponent advances, I am eliminated |
| US-TRN-006 | As a tournament creator, I want to distribute prizes after completion | Currency granted based on placement config |
| US-TRN-007 | As a player, I want to see active tournaments open for registration or in progress | Filtered list of tournaments |
| US-TRN-008 | As a tournament creator, I want to open registration and start the tournament | Controls lifecycle transitions |
| US-TRN-009 | As a player, I want to see my matches in a tournament | Player-specific match list |
| US-TRN-010 | As a tournament creator, I want to cancel a tournament and refund all participants | All confirmed participants refunded |

## API Endpoints

| Method | Path | Auth | Description | Response |
|--------|------|------|-------------|----------|
| GET | `/v1/tournaments` | None | List all tournaments (query: status, limit, offset) | PaginatedResponse[TournamentListDTO] |
| GET | `/v1/tournaments/active` | None | List tournaments open for registration or in progress | list[TournamentListDTO] |
| GET | `/v1/tournaments/{tournament_id}` | None | Get tournament details | TournamentReadDTO |
| POST | `/v1/tournaments` | Required | Create new tournament | TournamentReadDTO (201) |
| PATCH | `/v1/tournaments/{tournament_id}` | Required | Update tournament (creator only, draft/registration) | TournamentReadDTO |
| POST | `/v1/tournaments/{tournament_id}/open` | Required | Open registration (creator only) | TournamentReadDTO |
| POST | `/v1/tournaments/{tournament_id}/cancel` | Required | Cancel tournament + refund fees (creator only) | TournamentReadDTO |
| POST | `/v1/tournaments/{tournament_id}/start` | Required | Generate bracket and start tournament (creator only) | BracketDTO |
| POST | `/v1/tournaments/{tournament_id}/register` | Required | Register for tournament (deducts entry fee) | ParticipantDTO |
| DELETE | `/v1/tournaments/{tournament_id}/register` | Required | Withdraw from tournament (refunds entry fee) | 204 No Content |
| GET | `/v1/tournaments/{tournament_id}/participants` | None | List all participants | list[ParticipantDTO] |
| GET | `/v1/tournaments/{tournament_id}/bracket` | None | Get bracket structure | BracketDTO |
| GET | `/v1/tournaments/{tournament_id}/matches` | None | List all matches | list[MatchReadDTO] |
| GET | `/v1/tournaments/{tournament_id}/matches/{match_id}` | None | Get match details | MatchReadDTO |
| GET | `/v1/tournaments/{tournament_id}/my-matches` | Required | Get player's matches in tournament | list[MatchReadDTO] |
| POST | `/v1/tournaments/{tournament_id}/matches/{match_id}/forfeit` | Required | Forfeit a match | MatchReadDTO |
| POST | `/v1/tournaments/{tournament_id}/distribute-prizes` | Required | Distribute prizes (creator only) | list[PrizeDistribution] |

## Dependencies

- **Depends on**: `core-02-characters`, `core-07-currency`, `workflow-01-battle-system`
- **Integration**: `CurrencyService` for entry fee deduction, refunds, and prize distribution
- **Integration**: Battle system for match resolution via `handle_battle_result()` callback

## Implementation Hints

- **Services**: `TournamentService` (CRUD, registration, lifecycle), `BracketService` (bracket generation, match linking, round progression), `MatchService` (match lifecycle, forfeit, battle result handling), `PrizeService` (placement calculation, prize distribution)
- **Bracket generation** for single elimination:
  1. Calculate bracket_size as next power of 2 >= participant_count
  2. Calculate total_rounds = log2(bracket_size)
  3. Distribute byes so top seeds receive them
  4. Create all rounds with standard names (Finals, Semifinals, Quarterfinals, Round N)
  5. Create first-round matches; auto-complete bye matches
  6. Create empty subsequent-round matches
  7. Link matches: match at position i advances to next_round[i // 2]
  8. Start first round, auto-advance bye winners
- **Round naming**: Last round = "Finals", second-to-last = "Semifinals", third-to-last = "Quarterfinals", earlier rounds = "Round N"
- **Match advancement**: Winner placed in next match slot based on `position_in_round % 2 + 1` (slot 1 or 2)
- **tokeCOIN tournament rewards** (from constants): 1st = 500, 2nd = 250, 3rd = 125, top 8 = 50
- **Prize distribution** records final_placement on TournamentRegistration records and grants currency via CurrencyService with reason "TOURNAMENT_PRIZE"
- **Entry fee currency operations** use reason codes: `TOURNAMENT_ENTRY_FEE`, `TOURNAMENT_WITHDRAWAL_REFUND`, `TOURNAMENT_REFUND`
