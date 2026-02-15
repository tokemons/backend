# ADR-001: In-Memory Battle State

**Status**: Accepted
**Date**: 2026-02-14

## Context

Battle sessions involve rapidly changing transient state: stat stages (-6 to +6), weather turns remaining, status effects (burn, paralysis), pending player actions. This state changes multiple times per turn and is meaningless after the battle ends.

The question is whether to persist every state change to the database or keep transient state in memory.

## Decision

Keep battle state in an in-memory `BattleSession` dataclass. Only persist:

1. **`BattleTurn` records** (events as JSONB) on each turn resolution — for replays
2. **Final creature stats** (HP, EV changes) on battle end — permanent outcomes

### What Goes Where

| Data | Storage | Rationale |
|------|---------|-----------|
| Stat stages (-6 to +6) | In-memory | Reset on switch, battle-scoped |
| Weather + turns remaining | In-memory | Transient, 5 turns max |
| Status effects (burn, poison) | In-memory | Battle-scoped, not worth persisting |
| Escape attempts counter | In-memory | Only relevant during battle |
| Pending actions | In-memory | Consumed on turn resolution |
| Turn events | DB (`battle_turns.events` JSONB) | Audit trail, replay support |
| Battle outcome (winner) | DB (`battles` table) | Permanent record |
| HP changes | DB (`player_creatures`) | Persisted at battle end |
| EV gains | DB (`player_creatures`) | Persisted at battle end |

## Consequences

### Positive

- **Performance**: no DB writes during the fast-paced battle loop (2-4 per turn per player avoided)
- **Simplicity**: transient state is a plain Python dataclass, no ORM mapping needed
- **WebSocket alignment**: in-memory state matches the real-time WebSocket architecture
- **History preserved**: `battle_turns` table captures all events for replays

### Negative

- **Server crash loses battle state**: an in-progress battle is lost if the server restarts
- **Single-server constraint**: battle participants must be on the same server instance
- **No mid-battle recovery**: if a player disconnects and the server restarts, the battle cannot resume

### Risk Assessment

The crash risk is acceptable because:
- Battles are short (5-20 minutes)
- No real assets are at stake during battle (only outcomes matter: EXP, EVs, currency)
- Both players would need to restart the battle
- The `battles` table records the battle as interrupted (not a win/loss)

## Alternatives Considered

### Alternative A: Persist every state change

Write all stat stage changes, weather updates, and status effects to the database on every action.

Why rejected: 2-4 DB writes per turn per player adds unacceptable latency to a real-time WebSocket flow. The data is transient and valueless after battle end.

### Alternative B: Redis for battle state

Store `BattleSession` in Redis for crash recovery.

Why rejected: adds infrastructure complexity for a low-probability scenario. Redis would need custom serialization, TTL management, and consistency guarantees. If crash recovery becomes critical (e.g., tournament battles with prizes), this alternative should be reconsidered.

### Alternative C: Event sourcing for battle state

Store every action as an event, reconstruct state by replaying events.

Why rejected: over-engineering for the current scope. Event sourcing adds complexity in serialization, replay logic, and schema evolution. The `battle_turns.events` JSONB column already captures turn-level events for replays without full event sourcing.
