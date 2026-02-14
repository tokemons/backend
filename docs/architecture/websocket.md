# WebSocket Architecture

## Single Endpoint

```
ws://host/v1/ws/game?token=<access_token>
```

All real-time features (battles, trades) go through a single WebSocket endpoint. The `token` query parameter carries the JWT access token for authentication.

## Authentication

```python
async def websocket_auth(websocket: WebSocket) -> User:
    """Authenticate WebSocket connection via query parameter token.

    1. Extract token from ?token= query param
    2. Validate JWT (same logic as HTTP auth)
    3. Check user ban status
    4. Return User object

    Raises WebSocketDisconnect(code=4001) if auth fails.
    """
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001, reason="Missing token")
        raise WebSocketDisconnect(code=4001)

    user = await validate_jwt(token)
    if user.is_banned:
        await websocket.close(code=4003, reason="Banned")
        raise WebSocketDisconnect(code=4003)

    return user
```

### Close Codes

| Code | Meaning |
|------|---------|
| 4001 | Authentication failed (missing/invalid token) |
| 4003 | User is banned |
| 4004 | Character not found |
| 4008 | Connection timeout (idle) |
| 4009 | Duplicate connection (same character) |

## Connection Manager

Tracks active WebSocket connections by `character_id`.

```python
class ConnectionManager:
    _connections: dict[UUID, WebSocket]  # character_id -> WebSocket

    async def connect(self, character_id: UUID, websocket: WebSocket) -> None:
        """Register a connection. Disconnects existing connection for same character."""
        if character_id in self._connections:
            old_ws = self._connections[character_id]
            await old_ws.close(code=4009, reason="Duplicate connection")
        self._connections[character_id] = websocket

    async def disconnect(self, character_id: UUID) -> None:
        """Remove a connection."""
        self._connections.pop(character_id, None)

    async def send_to(self, character_id: UUID, message: dict) -> None:
        """Send a message to a specific character."""
        ws = self._connections.get(character_id)
        if ws:
            await ws.send_json(message)

    def is_connected(self, character_id: UUID) -> bool:
        return character_id in self._connections
```

The ConnectionManager is a singleton, stored in the DI container.

## Message Envelope

All WebSocket messages (client-to-server and server-to-client) follow this envelope:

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

| Field | Type | Description |
|-------|------|-------------|
| type | string | Message type, dot-separated namespace (e.g., `battle.action`, `trade.offer`) |
| payload | object | Type-specific data |
| request_id | string? | Optional client-generated ID for request-response correlation |

### Server Response Envelope

```json
{
  "type": "battle.turn_result",
  "payload": { ... },
  "request_id": "client-generated-uuid",
  "error": null
}
```

Error responses:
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

## Message Types

### Battle Messages

**Client -> Server**:

| Type | Payload | Description |
|------|---------|-------------|
| `battle.action` | `{action, move_id?, switch_to_creature_id?, item_id?}` | Submit turn action |
| `battle.forfeit` | `{}` | Forfeit the battle |
| `battle.run` | `{}` | Attempt to run from wild battle |

**Server -> Client**:

| Type | Payload | Description |
|------|---------|-------------|
| `battle.start` | `{battle_id, opponent, your_creature, opponent_creature, weather}` | Battle initiated |
| `battle.turn_result` | `{turn_number, events[], your_creature_state, opponent_creature_state}` | Turn resolved |
| `battle.end` | `{winner_id, rewards, exp_gained}` | Battle finished |
| `battle.waiting` | `{waiting_for}` | Waiting for opponent action |
| `battle.escape_result` | `{success, escape_chance}` | Result of escape attempt |

### Trade Messages

**Client -> Server**:

| Type | Payload | Description |
|------|---------|-------------|
| `trade.request` | `{partner_character_id}` | Initiate trade request |
| `trade.accept` | `{trade_id}` | Accept trade request |
| `trade.reject` | `{trade_id}` | Reject trade request |
| `trade.offer` | `{items[], currency_amount}` | Update offer |
| `trade.confirm` | `{trade_id}` | Confirm current offer |
| `trade.cancel` | `{trade_id}` | Cancel trade |

**Server -> Client**:

| Type | Payload | Description |
|------|---------|-------------|
| `trade.incoming` | `{trade_id, from_character}` | Trade request received |
| `trade.started` | `{trade_id, partner}` | Trade session started |
| `trade.offer_updated` | `{trade_id, partner_offer}` | Partner updated their offer |
| `trade.partner_confirmed` | `{trade_id}` | Partner confirmed offer |
| `trade.completed` | `{trade_id, received_items, received_currency}` | Trade settled |
| `trade.cancelled` | `{trade_id, reason}` | Trade cancelled |

## Battle Sessions

Battle state is kept in-memory during the battle, persisted to DB only on turn resolution and battle end.

```python
@dataclass
class BattleSession:
    battle_id: UUID
    initiator_id: UUID
    opponent_id: UUID
    weather: Weather
    weather_turns_remaining: int
    turn_number: int
    escape_attempts: int  # for wild battles

    # Per-creature state (reset on switch)
    initiator_state: CreatureBattleState
    opponent_state: CreatureBattleState

    # Pending actions for current turn
    initiator_action: TurnAction | None
    opponent_action: TurnAction | None

@dataclass
class CreatureBattleState:
    creature_id: UUID
    current_hp: int
    max_hp: int
    stat_stages: dict[str, int]  # {"attack": 0, "defense": -1, "speed": 2, ...}
    status_effect: StatusEffect | None
    status_turns: int
    ability_id: UUID | None
    held_item_id: UUID | None
    is_fainted: bool
```

### State Management

| What | Where | Why |
|------|-------|-----|
| Stat stages (-6 to +6) | In-memory (BattleSession) | Reset on switch, not worth persisting |
| Weather + turns remaining | In-memory | Transient, 5 turns max |
| Status effects | In-memory | Transient, battle-scoped |
| Escape attempts counter | In-memory | Only relevant during battle |
| Pending actions | In-memory | Consumed immediately on turn resolution |
| Turn events | DB (battle_turns.events JSONB) | Audit trail, history |
| Battle outcome | DB (battles table) | Permanent record |
| HP changes | DB (player_creatures) | Persisted at battle end |

### Turn Resolution Flow

```
1. Both players submit actions via WebSocket
2. Server stores actions in BattleSession
3. When both actions received:
   a. Determine turn order (Speed-based)
   b. Resolve first action (damage, switch, item, run)
   c. Check for faint → force switch if party has alive creatures
   d. Resolve second action
   e. Apply end-of-turn effects (weather damage, poison, burn, leftovers)
   f. Persist turn to DB (battle_turns table)
   g. Send turn_result to both players
   h. Check win condition → end battle if met
```

## Trade Sessions

Trade sessions are real-time offer negotiation.

```python
@dataclass
class ActiveTrade:
    trade_id: UUID
    initiator_id: UUID
    partner_id: UUID
    initiator_offer: TradeOffer
    partner_offer: TradeOffer
    initiator_confirmed: bool
    partner_confirmed: bool

@dataclass
class TradeOffer:
    items: list[TradeItemOffer]  # [{item_template_id, quantity}]
    currency_amount: int
```

### Trade Flow

```
1. Player A sends trade.request to Player B
2. Player B receives trade.incoming notification
3. Player B sends trade.accept
4. Both receive trade.started
5. Either player sends trade.offer (updates their side)
   - Partner receives trade.offer_updated
   - Any offer change resets both confirmations
6. Player A sends trade.confirm
   - Player B receives trade.partner_confirmed
7. Player B sends trade.confirm
   - Settlement executes (atomic DB transaction)
   - Both receive trade.completed with received items/currency
```

### Offer Change Resets Confirmation

When either player updates their offer, both `initiator_confirmed` and `partner_confirmed` reset to `false`. This prevents a player from confirming, then the partner sneaking in an offer change.

## WebSocket Handler Structure

```python
# src/core/ws/handler.py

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
                        "payload": {"code": "UNKNOWN_TYPE", "detail": f"Unknown message type: {message.type}"},
                        "error": True,
                    })
    except WebSocketDisconnect:
        pass
    finally:
        await connection_manager.disconnect(character.id)
        # Clean up any active battle/trade sessions
        await cleanup_active_sessions(character.id)
```

## Session Per Message

Each WebSocket message that requires DB access creates a new `AsyncSession`:

```python
async def handle_battle_action(character_id: UUID, message: WSMessage) -> None:
    async with db_session_maker() as session:
        battle_service = BattleService(session)
        result = await battle_service.submit_action(character_id, message.payload)

        if result.turn_resolved:
            # Persist turn
            await session.commit()
            # Send results to both players
            await send_turn_result(result)
```

This ensures each message is its own transaction boundary. See [transactions.md](transactions.md) for details.
