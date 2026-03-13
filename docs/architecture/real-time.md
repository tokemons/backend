# Real-Time Architecture

WebSocket-based real-time communication for battles and trades. Single endpoint with message type routing. See [ADR-002](adr/002-single-websocket-endpoint.md).

## WebSocket Endpoint

```
ws://host/v1/ws/game?token=<access_token>
```

All real-time features go through a single WebSocket endpoint. The `token` query parameter carries the JWT access token for authentication.

## Connection Lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant WS as WebSocket Handler
    participant Auth as Auth Service
    participant CM as ConnectionManager
    participant BH as Battle Handler
    participant TH as Trade Handler

    C->>WS: WS Connect + ?token=jwt
    WS->>WS: Accept connection
    WS->>Auth: Validate JWT
    alt Auth failed
        Auth-->>WS: Invalid token
        WS-->>C: Close 4001 (Auth failed)
    end
    Auth-->>WS: User
    WS->>WS: Get character for user
    alt No character
        WS-->>C: Close 4004 (Character not found)
    end
    WS->>CM: connect(character_id, websocket)
    alt Duplicate connection
        CM->>CM: Close old connection (4009)
    end

    alt Character in active battle (reconnect)
        WS->>WS: build_battle_state_payload()
        WS-->>C: battle.start (current state)
    end

    loop Message Loop
        C->>WS: {"type": "battle.action", "payload": {...}}
        WS->>WS: Parse message envelope
        alt type starts with "battle"
            WS->>BH: handle(character_id, message)
        else type starts with "trade"
            WS->>TH: handle(character_id, message)
        else unknown type
            WS-->>C: {"type": "error", "payload": {"code": "UNKNOWN_TYPE"}}
        end
    end

    C->>WS: Disconnect
    WS->>CM: disconnect(character_id)
    WS->>WS: Cleanup active sessions
```

## Connection Manager

Tracks active WebSocket connections by `character_id`. Singleton stored in the DI container.

```python
class ConnectionManager:
    _connections: dict[UUID, WebSocket]  # character_id -> WebSocket

    async def connect(self, character_id: UUID, websocket: WebSocket) -> None:
        """Register connection. Disconnects existing connection for same character (4009)."""
        if character_id in self._connections:
            old_ws = self._connections[character_id]
            await old_ws.close(code=4009, reason="Duplicate connection")
        self._connections[character_id] = websocket

    async def disconnect(self, character_id: UUID) -> None:
        """Remove connection."""
        self._connections.pop(character_id, None)

    async def send_to(self, character_id: UUID, message: dict) -> None:
        """Send message to a specific character."""
        ws = self._connections.get(character_id)
        if ws:
            await ws.send_json(message)

    def is_connected(self, character_id: UUID) -> bool:
        return character_id in self._connections
```

### Close Codes

| Code | Meaning |
|------|---------|
| 4001 | Authentication failed (missing/invalid token) |
| 4003 | User is banned |
| 4004 | Character not found |
| 4008 | Connection timeout (idle) |
| 4009 | Duplicate connection (same character) |

## Message Protocol

### Client → Server Envelope

```json
{
  "type": "battle.action",
  "payload": {
    "action": "attack",
    "move_id": "uuid"
  },
  "request_id": "client-generated-uuid"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `type` | string | Yes | Dot-separated namespace (e.g., `battle.action`, `trade.offer`) |
| `payload` | object | Yes | Type-specific data |
| `request_id` | string | No | Client-generated ID for request-response correlation |

### Server → Client Envelope

```json
{
  "type": "battle.turn_result",
  "payload": { "..." },
  "request_id": "client-generated-uuid",
  "error": null
}
```

### Error Envelope

```json
{
  "type": "error",
  "payload": {
    "code": "INVALID_ACTION",
    "detail": "Not your turn"
  },
  "request_id": "client-generated-uuid",
  "error": true
}
```

## Reconnect

On WS connect, the server checks if the authenticated character has an active battle in `BattleSessionManager`. If so, it immediately sends the current `battle.start` payload — same structure as the initial push. This handles page refreshes, network drops, and app restarts.

```
connect → authenticate → connection_manager.connect()
  → if battle_session_manager.is_in_battle(character_id):
      → build_battle_state_payload(session, battle_session, character_id)
      → send WSResponse(type="battle.start", payload=...)
```

REST fallback: `GET /v1/battles/{battle_id}/state` returns the same payload for clients that lost WS state entirely.

## Message Type Catalog

### Battle Messages

**Client → Server**:

| Type | Payload | Description |
|------|---------|-------------|
| `battle.action` | `{action, move_id?, switch_to_creature_id?, item_id?}` | Submit turn action. Server resolves move power/type/category from DB, validates creature knows the move, and decrements PP |
| `battle.forfeit` | `{}` | Forfeit the battle |
| `battle.run` | `{}` | Attempt to run from wild battle |

**Server → Client**:

| Type | Payload | Description |
|------|---------|-------------|
| `battle.start` | See payload below | Battle initiated or reconnect state |
| `battle.turn_result` | `{turn_number, events[], battle_ended, winner_character_id?, initiator_creature, opponent_creature}` | Turn resolved |
| `battle.end` | `{winner_character_id?, reason?}` | Battle finished |
| `battle.waiting` | `{message}` | Waiting for opponent action |
| `battle.opponent_ready` | `{}` | Opponent submitted their action |
| `battle.forfeit_result` | `{battle_id, status, winner_character_id?}` | You forfeited |
| `battle.opponent_forfeit` | `{battle_id, status, winner_character_id?}` | Opponent forfeited |
| `battle.escape_result` | `{success, escape_chance}` | Run attempt result |

### `battle.start` Payload

Personalized per player — includes moves with PP for "your" creature, hides moves for opponent.

```json
{
  "battle_id": "uuid",
  "status": "active",
  "battle_type": "pvp",
  "weather": "clear",
  "turn_number": 0,
  "your_creature": {
    "creature_id": "uuid",
    "species_id": "uuid",
    "level": 25,
    "current_hp": 80,
    "max_hp": 80,
    "types": ["grass", "poison"],
    "status_effect": null,
    "moves": [
      {
        "move_id": "uuid",
        "name": "Vine Whip",
        "move_type": "grass",
        "category": "physical",
        "power": 45,
        "current_pp": 25,
        "max_pp": 25
      }
    ]
  },
  "opponent_creature": {
    "creature_id": "uuid",
    "species_id": "uuid",
    "level": 23,
    "current_hp": 70,
    "max_hp": 70,
    "types": ["fire"],
    "status_effect": null,
    "moves": null
  },
  "entry_events": [{"event_type": "ability_trigger", "...": "..."}]
}
```

Built by `build_battle_state_payload()` in `battle_service.py` — single source of truth used in three places:
1. WS push after challenge accept (initial `battle.start`)
2. WS reconnect on connect
3. REST `GET /battles/{id}/state`

### `battle.turn_result` Payload

Includes creature HP and status after resolution:

```json
{
  "turn_number": 3,
  "events": [{"event_type": "damage", "...": "..."}],
  "battle_ended": false,
  "winner_character_id": null,
  "initiator_creature": {
    "current_hp": 45,
    "max_hp": 80,
    "status_effect": "poison"
  },
  "opponent_creature": {
    "current_hp": 30,
    "max_hp": 70,
    "status_effect": null
  }
}
```

Both players receive the same payload — the client maps initiator/opponent using info from the initial `battle.start`.

## Turn Timer

60-second `asyncio.Task` per active battle. Managed by `TurnTimerManager` (initialized in app lifespan).

| Trigger | Action |
|---------|--------|
| Battle created | `timer.start(battle_id)` |
| Turn resolved (not ended) | `timer.start(battle_id)` (restart) |
| Battle ended / forfeit | `timer.cancel(battle_id)` |
| Timeout fires | Auto-forfeit the player who didn't submit → `battle.end` to both |
| App shutdown | `timer.cancel_all()` |

The timeout callback runs in its own DI scope (closed over container + event_bus at lifespan init) and commits independently.

### Trade Messages

**Client → Server**:

| Type | Payload | Description |
|------|---------|-------------|
| `trade.request` | `{partner_character_id}` | Initiate trade request |
| `trade.accept` | `{trade_id}` | Accept trade request |
| `trade.reject` | `{trade_id}` | Reject trade request |
| `trade.offer` | `{items[], currency_amount}` | Update offer |
| `trade.confirm` | `{trade_id}` | Confirm current offer |
| `trade.cancel` | `{trade_id}` | Cancel trade |

**Server → Client**:

| Type | Payload | Description |
|------|---------|-------------|
| `trade.incoming` | `{trade_id, from_character}` | Trade request received |
| `trade.started` | `{trade_id, partner}` | Trade session started |
| `trade.offer_updated` | `{trade_id, partner_offer}` | Partner updated their offer |
| `trade.partner_confirmed` | `{trade_id}` | Partner confirmed offer |
| `trade.completed` | `{trade_id, received_items, received_currency}` | Trade settled |
| `trade.cancelled` | `{trade_id, reason}` | Trade cancelled |

## Battle Session State

Battle state is kept in-memory. See [ADR-001](adr/001-in-memory-battle-state.md).

```python
@dataclass
class BattleSession:
    battle_id: UUID
    initiator_id: UUID
    opponent_id: UUID
    weather: Weather
    weather_turns_remaining: int
    turn_number: int
    escape_attempts: int

    initiator_state: CreatureBattleState
    opponent_state: CreatureBattleState

    initiator_action: TurnAction | None
    opponent_action: TurnAction | None

@dataclass
class CreatureBattleState:
    creature_id: UUID
    current_hp: int
    max_hp: int
    stat_stages: dict[str, int]  # {"attack": 0, "defense": -1, "speed": 2}
    status_effect: StatusEffect | None
    status_turns: int
    ability_id: UUID | None
    held_item_id: UUID | None
    is_fainted: bool
```

### State Storage Summary

| Data | Storage | Reason |
|------|---------|--------|
| Stat stages (-6 to +6) | In-memory | Reset on switch, battle-scoped |
| Weather + turns remaining | In-memory | Transient, 5 turns max |
| Status effects | In-memory | Transient, battle-scoped |
| Escape attempts | In-memory | Only during battle |
| Pending actions | In-memory | Consumed on turn resolution |
| Turn events | DB (`battle_turns.events`) | Audit trail, replay |
| Battle outcome | DB (`battles`) | Permanent record |
| HP/EV changes | DB (`player_creatures`) | Persisted at battle end |

### Turn Resolution Flow

```mermaid
sequenceDiagram
    participant P1 as Player 1
    participant S as Server
    participant P2 as Player 2
    participant DB as PostgreSQL

    P1->>S: battle.action {action, move_id}
    S->>DB: Validate creature knows move + PP > 0
    S->>DB: Decrement PP (flush, not commit)
    S->>S: Resolve move data (power, type, category) from DB
    S->>S: Store TurnAction in BattleSession
    S-->>P2: battle.opponent_ready

    P2->>S: battle.action {action, move_id}
    S->>DB: Validate + resolve move (same as above)
    S->>S: Both actions received

    S->>S: Determine turn order (Speed)
    S->>S: Resolve action 1 (damage calc)
    S->>S: Check faint → force switch
    S->>S: Resolve action 2
    S->>S: Apply end-of-turn effects
    S->>DB: Persist battle_turn (events JSONB)

    S-->>P1: battle.turn_result
    S-->>P2: battle.turn_result

    alt Win condition met
        S->>DB: Update battle (winner), creature stats
        S-->>P1: battle.end
        S-->>P2: battle.end
    end
```

## Trade Session Flow

```mermaid
sequenceDiagram
    participant A as Player A
    participant S as Server
    participant B as Player B

    A->>S: trade.request {partner_id: B}
    S-->>B: trade.incoming {trade_id, from: A}

    B->>S: trade.accept {trade_id}
    S-->>A: trade.started {trade_id, partner: B}
    S-->>B: trade.started {trade_id, partner: A}

    A->>S: trade.offer {items, currency}
    S-->>B: trade.offer_updated {partner_offer}
    Note over A,B: Any offer change resets both confirmations

    A->>S: trade.confirm {trade_id}
    S-->>B: trade.partner_confirmed

    B->>S: trade.confirm {trade_id}
    S->>S: Both confirmed → atomic settlement
    S-->>A: trade.completed {received_items, received_currency}
    S-->>B: trade.completed {received_items, received_currency}
```

### Offer Change Resets Confirmation

When either player updates their offer, both `initiator_confirmed` and `partner_confirmed` reset to `false`. This prevents a player from confirming, then the partner sneaking in an offer change.

## Session Per Message

Each WebSocket message that requires DB access creates a new `AsyncSession`. See [transactions-and-sessions.md](transactions-and-sessions.md).

```python
async def handle_battle_action(character_id: UUID, message: WSMessage) -> None:
    async with db_session_maker() as session:
        # submit_action resolves move from DB (validates creature knows move, checks PP,
        # decrements PP via flush). Returns None if waiting for opponent.
        result = await battle_service.submit_action(session, session_manager, character_id, action_dto)

        if result is not None:
            await session.commit()  # PP decrement + turn persistence committed together
        # If result is None (waiting for opponent), session closes without commit → PP flush rolled back

    # Send results via WebSocket (outside transaction)
    await send_turn_result(result)
```

## WebSocket Handler Structure

```python
async def websocket_handler(websocket: WebSocket):
    await websocket.accept()

    user = await websocket_auth(websocket)
    character = await get_character(user)
    await connection_manager.connect(character.id, websocket)

    try:
        while True:
            data = await websocket.receive_json()
            message = WSMessage.model_validate(data)

            match message.type.split(".")[0]:
                case "battle":
                    await battle_ws_handler.handle(character.id, message)
                case "trade":
                    await trade_ws_handler.handle(character.id, message)
                case _:
                    await websocket.send_json({
                        "type": "error",
                        "payload": {"code": "UNKNOWN_TYPE", "detail": f"Unknown: {message.type}"},
                        "error": True,
                    })
    except WebSocketDisconnect:
        pass
    finally:
        await connection_manager.disconnect(character.id)
        await cleanup_active_sessions(character.id)
```

## Scaling Considerations

The current architecture is single-server. Scaling to multiple instances requires:

1. **Redis Pub/Sub for cross-instance messaging**: WebSocket notifications to users on other servers go through Redis, not the in-process event bus
2. **Sticky sessions or shared battle state**: battle participants must be on the same server (or battle state must be shared via Redis — see [ADR-001](adr/001-in-memory-battle-state.md))
3. **ConnectionManager backed by Redis**: track which character is connected to which server instance
4. **In-process event bus remains for transactional handlers**: same-transaction guarantees cannot go through Redis

See [ADR-007](adr/007-in-process-event-bus.md) for the full scaling boundary analysis.
