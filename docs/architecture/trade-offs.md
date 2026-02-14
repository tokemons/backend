# Architectural Trade-offs

Key decisions and their rationale. Each section presents the problem, the chosen approach, alternatives considered, and why.

---

## 1. In-Memory Battle State vs Persist Every Change

**Problem**: Battle sessions involve rapidly changing transient state (stat stages, weather turns, status effects, pending actions).

**Chosen**: In-memory `BattleSession` dataclass. Only persist `BattleTurn` records (events JSONB) on turn resolution and final creature stats on battle end.

**Alternative**: Persist every state change to DB (full audit).

**Why in-memory**:
- Stat stages (-6 to +6) and weather turns are battle-scoped; meaningless after battle ends
- Persisting every intermediate state would mean 2-4 DB writes per turn per player
- In-memory is faster for real-time WebSocket battles
- Battle history (turns) is preserved for replays

**Risk**: Server crash loses in-progress battle state. Acceptable because:
- Battles are short (5-20 minutes)
- No real assets at stake during battle (only outcomes matter)
- Both players would need to restart the battle

---

## 2. Single WS Endpoint vs Per-Feature Endpoints

**Problem**: Multiple real-time features (battles, trades) need WebSocket connectivity.

**Chosen**: Single endpoint `/v1/ws/game?token=<access_token>` with message type routing.

**Alternative**: Separate endpoints (`/v1/ws/battle`, `/v1/ws/trade`).

**Why single**:
- One connection per client, simpler client-side management
- One auth flow, one connection lifecycle
- Features can interact (e.g., trade request during exploration)
- Reduces server-side connection count
- Mobile clients benefit from fewer open sockets

**Trade-off**: Handler routing logic is slightly more complex. The message `type` field (dot-separated namespace) provides clear routing without ambiguity.

---

## 3. Event Bus vs Direct Service Calls

**Problem**: Game actions (catching a creature, winning a battle) trigger side effects across multiple modules (quest progress, currency rewards, daily challenges).

**Chosen**: Hybrid approach.
- **Direct calls** for clear 1:1 dependencies (character creation -> currency setup)
- **Event bus** for 1:N fan-out (creature captured -> quest progress + daily challenge + achievement)

**Alternative A**: Always direct calls (tight coupling).
**Alternative B**: Always event bus (over-abstraction).

**Why hybrid**:
- Direct calls are simpler when there's one clear consumer
- Event bus shines when multiple independent modules react to the same event
- Adding a new listener (e.g., analytics) doesn't require modifying the emitter
- In-process event bus (not external queue) keeps transactional integrity

---

## 4. Computed Stats: Stored vs Calculate on Read

**Problem**: Creature stats (HP, Attack, etc.) depend on base stats, IVs, EVs, level, and nature. Should we store computed values or calculate every time?

**Chosen**: Store computed stats in `player_creatures` table (`max_hp`, `attack`, `defense`, etc.).

**Alternative**: Calculate on every read from base stats + IVs + EVs + level + nature.

**Why store**:
- Stats are read far more often than updated (every battle turn, every party view)
- Recalculation triggers are well-defined: level up, evolution, EV change
- Formula is non-trivial: `((2 * base + IV + EV/4) * level / 100 + 5) * nature_modifier`
- Database queries can filter/sort by computed stats (e.g., "strongest creatures")
- Avoids JOINing with species table on every creature read

**Trade-off**: Must ensure recalculation runs on every stat-affecting change. Enforced by making recalculation part of the level_up / evolve / add_evs service methods.

---

## 5. Balance Field + Audit Log vs Derive from Transaction Sum

**Problem**: Currency accounts need both a current balance and a transaction history.

**Chosen**: Store `balance` field on `currency_accounts` + log every change as a `currency_transaction` row.

**Alternative**: No balance field; calculate `SUM(amount)` from `currency_transactions` table.

**Why stored balance**:
- `SUM()` over all transactions gets slower as history grows
- Balance check is needed on every spend operation (battles, shops, breeding, tournaments)
- Database-level `CHECK(balance >= 0)` constraint prevents negative balances atomically
- Transaction log provides full audit trail independently

**Trade-off**: Balance and sum-of-transactions could theoretically drift. Mitigated by:
- All operations go through `CurrencyService` which updates both atomically
- Periodic reconciliation job can verify `balance == SUM(amount)` if needed
- Both updates happen in the same flush/transaction

---

## 6. JSONB vs Normalized Tables

**Problem**: Several fields contain semi-structured data (collision maps, dialogue conditions, quest prerequisites, battle turn events).

**Chosen**: Use JSONB for data that is:
- Read as a blob (collision_data, turn events)
- Variable schema (dialogue conditions, quest prerequisites)
- Never used in WHERE clauses or JOINs for regular queries

**Alternative**: Normalize everything into relational tables.

**Why JSONB**:
- `collision_data`: 2D array of tile states — normalizing into rows would mean millions of rows per map
- `battle_turns.events`: write-once audit log, read as a list — no need to query individual events
- `dialogue_nodes.condition`: variable schema (quest_id, time_period, min_level) — separate table would need many nullable columns or EAV pattern
- `quest_templates.prerequisites`: complex logic (AND/OR operators, nested conditions) — relational representation would be awkward
- `eggs.inherited_moves`: small list, read once at hatch — a join table for 0-4 moves is overhead

**Where we normalize instead**:
- `party_slots`: separate table (not JSONB array) because we need UNIQUE constraints and FK to creature
- `shop_items`: separate table because we need stock tracking and price overrides per item
- `wild_spawn_species`: separate table because we need weight-based queries and per-species level overrides

**Rule of thumb**: if a field needs a WHERE clause, UNIQUE constraint, or FK reference, normalize it. If it's read as a blob, use JSONB.

---

## 7. In-Process Event Bus vs External Message Queue

**Problem**: Cross-module communication needs a mechanism for decoupled event delivery.

**Chosen**: In-process async event bus (Python `await` calls within the same process).

**Alternative**: External message queue (Redis Pub/Sub, RabbitMQ, Kafka).

**Why in-process**:
- Transactional integrity: handlers run in the same DB transaction as the emitter
- No infrastructure overhead: no external service to deploy and monitor
- Simpler debugging: stack traces show the full call chain
- Lower latency: no serialization/deserialization, no network hop
- Current scale (single-server) doesn't need distributed messaging

**When to reconsider**: If the system scales to multiple server instances, some events (WebSocket notifications to users on different servers) would need an external pub/sub. At that point, add Redis Pub/Sub alongside (not replacing) the in-process bus.

---

## 8. Cookie-Based JWT vs Header-Only JWT

**Problem**: How to transmit JWT tokens between client and server.

**Chosen**: HTTP-only cookies (primary), Authorization header (fallback). Cookie takes priority.

**Alternative**: Header-only (Bearer token).

**Why cookies**:
- XSS protection: JavaScript cannot access HTTP-only cookies
- Automatic transmission: browser sends cookies with every request
- WebSocket auth: can fall back to query param for initial WS connection
- SameSite=Lax provides CSRF protection for mutations

**Why also support header**: Non-browser clients (API tools, scripts, mobile apps) may prefer header-based auth.

---

## 9. Permissions in JWT Claims vs DB Lookup per Request

**Problem**: RBAC permissions need to be checked on every authenticated request.

**Chosen**: Resolve permissions from roles at token issuance time. Cache permission slugs in access token JWT claims.

**Alternative**: Query `user_roles` + `role_permissions` tables on every request.

**Why JWT claims**:
- Zero DB queries for permission checks on most requests
- Access tokens are short-lived (15-30 min), so stale permissions are bounded
- Permission changes take effect on next token refresh

**Trade-off**: Revoking a permission doesn't take effect immediately (only after token expires). Acceptable because:
- Permission changes are rare (admin operations)
- Short access token TTL limits the window
- Critical actions (ban) check the user table directly

---

## 10. One AsyncSession per Request vs Session Pool per Service

**Problem**: How to manage database sessions across services within a request.

**Chosen**: One `AsyncSession` created in the route handler, passed to all services.

**Alternative**: Each service creates its own session from a pool.

**Why shared session**:
- Atomicity: all changes across services commit or rollback together
- No distributed transaction complexity
- Services can see each other's uncommitted changes (within the same transaction)
- Simpler mental model: "one request = one transaction"

**Trade-off**: Services cannot operate independently (they share transaction state). This is a feature, not a bug — cross-module operations must be atomic.
