# ADR-002: Single WebSocket Endpoint

**Status**: Accepted
**Date**: 2026-02-14

## Context

Multiple real-time features need WebSocket connectivity: battles (turn submission, turn results) and trades (offer negotiation, confirmation). Future features may also need real-time communication (chat, notifications).

Two approaches:
1. **Single endpoint** with message type routing
2. **Per-feature endpoints** (`/v1/ws/battle`, `/v1/ws/trade`, etc.)

## Decision

Use a single WebSocket endpoint with message type routing:

```
ws://host/v1/ws/game?token=<access_token>
```

Messages use a dot-separated `type` field for routing:

```json
{
  "type": "battle.action",
  "payload": { "action": "attack", "move_id": "uuid" },
  "request_id": "client-uuid"
}
```

Routing logic:

```python
match message.type.split(".")[0]:
    case "battle":
        await battle_ws_handler.handle(character_id, message)
    case "trade":
        await trade_ws_handler.handle(character_id, message)
    case _:
        await send_error("UNKNOWN_TYPE", f"Unknown: {message.type}")
```

## Consequences

### Positive

- **One connection per client**: simpler client-side connection management
- **One auth flow**: single token validation on connect
- **Feature interaction**: different features can interact over the same connection (e.g., trade request during exploration)
- **Reduced server load**: fewer open sockets per client
- **Mobile friendly**: mobile clients benefit from fewer open connections (battery, network)

### Negative

- **Handler routing complexity**: message dispatch logic is slightly more complex than dedicated endpoints
- **Shared connection lifecycle**: a bug in the trade handler could affect the battle connection
- **Larger handler surface**: single handler function must route to all feature handlers

### Mitigation

The routing complexity is minimal — the `type` field's dot-separated namespace provides clear, unambiguous routing. Each feature has its own handler module (`ws_handler.py`), so business logic remains isolated.

## Alternatives Considered

### Alternative A: Per-feature WebSocket endpoints

Separate endpoints for each feature: `/v1/ws/battle`, `/v1/ws/trade`.

Why rejected:
- Requires multiple connections per client (one per active feature)
- Each connection needs its own auth flow
- Cannot send cross-feature messages (e.g., "you received a trade request" during a battle)
- Higher server-side connection count
- Client must manage multiple WebSocket lifecycles

### Alternative B: REST polling for real-time features

Use polling (every 1-2 seconds) instead of WebSocket.

Why rejected: battles require sub-second latency for turn submission and results. Polling adds unacceptable latency and server load for a turn-based combat system with two concurrent players.

### Alternative C: Server-Sent Events (SSE) for server-to-client, REST for client-to-server

Use SSE for push notifications and REST POST for actions.

Why rejected: SSE is unidirectional. Battle actions require bidirectional communication. Using SSE + REST would require two different transport mechanisms, adding client complexity without benefit over WebSocket.
