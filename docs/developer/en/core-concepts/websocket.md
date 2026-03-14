# WebSocket Protocol

All real-time features -- battles and trades -- run through a single WebSocket endpoint. This page covers the connection lifecycle, message format, timer mechanics, and reconnect behavior.

## Endpoint

```
ws://host/v1/ws/game?token=<jwt>
```

The `token` query parameter carries the JWT access token. The endpoint is registered outside the HTTP middleware stack, so rate limiting and CORS do not apply.

```python
# src/core/asgi.py

app.add_api_websocket_route("/v1/ws/game", websocket_handler)
```

## Connection Lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant WS as WebSocket Handler
    participant Auth as Auth Service
    participant CM as ConnectionManager
    participant DM as DisconnectManager

    C->>WS: WS Connect + ?token=jwt
    WS->>WS: Accept connection
    WS->>Auth: Validate JWT, resolve user + character
    alt Auth failed
        Auth-->>C: Close 4001
    end
    alt Banned user
        WS-->>C: Close 4003
    end
    alt No character
        WS-->>C: Close 4004
    end

    WS->>CM: connect(character_id, websocket)
    alt Duplicate connection
        CM->>CM: Close old connection (4009)
    end
    WS->>DM: cancel_forfeit(character_id)

    alt Character in active battle
        WS-->>C: battle.start (current state)
    end

    loop Message Loop
        C->>WS: JSON message
        WS->>WS: Parse + route by namespace
    end

    C->>WS: Disconnect
    WS->>CM: disconnect(character_id)
    alt Character in active battle
        WS->>DM: schedule_forfeit(character_id, 30s)
    end
```

The handler accepts the connection first, then authenticates. Authentication failure closes the socket with an appropriate code. After auth, the handler enters a message loop until disconnect.

```python
# src/core/ws/handler.py

@inject
async def websocket_handler(
    websocket: WebSocket,
    jwt_service: FromDishka[JWTService],
    container: FromDishka[AsyncContainer],
) -> None:
    await websocket.accept()

    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=WS_CLOSE_AUTH_FAILED, reason="Token required")
        return

    character_id = await _authenticate(websocket, token, container, jwt_service)
    if character_id is None:
        return

    await connection_manager.connect(character_id, websocket)
    # ...message loop...
```

## ConnectionManager

`ConnectionManager` maps each `character_id` to exactly one `WebSocket`. It lives as a module-level singleton in `src/core/ws/connection_manager.py`.

```python
# src/core/ws/connection_manager.py

class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[UUID, WebSocket] = {}

    async def connect(self, character_id: UUID, websocket: WebSocket) -> None:
        existing = self._connections.get(character_id)
        if existing is not None:
            await existing.close(code=WS_CLOSE_DUPLICATE, reason="Duplicate connection")
        self._connections[character_id] = websocket

    def disconnect(self, character_id: UUID, websocket: WebSocket | None = None) -> None:
        if websocket is not None and self._connections.get(character_id) is not websocket:
            return  # Newer connection replaced this one
        self._connections.pop(character_id, None)

    async def send_to(self, character_id: UUID, message: WSResponse) -> None:
        websocket = self._connections.get(character_id)
        if websocket is None:
            return
        await websocket.send_text(message.model_dump_json())

    def is_connected(self, character_id: UUID) -> bool:
        return character_id in self._connections
```

Key behaviors:

- One connection per character. A second connection from the same character closes the first with code `4009`.
- `disconnect()` accepts an optional `websocket` parameter. If the stored socket differs from the passed one, the call is a no-op. This prevents a stale disconnect from evicting a newer reconnection.
- `send_to()` silently skips if the character is offline. Failed sends are logged at debug level.

## Message Protocol

### Envelope

Every message -- client-to-server and server-to-client -- uses the same envelope. Defined in `src/core/ws/models.py`:

```python
# src/core/ws/models.py

class WSMessage(BaseDTO):
    type: str
    payload: dict[str, Any]
    request_id: str | None = None

class WSResponse(BaseDTO):
    type: str
    payload: dict[str, Any]
    request_id: str | None = None
    error: bool | None = None
```

Client sends:

```json
{
  "type": "battle.action",
  "payload": {"action": "attack", "move_id": "uuid"},
  "request_id": "client-uuid-123"
}
```

Server responds:

```json
{
  "type": "battle.turn_result",
  "payload": {"turn_number": 3, "events": []},
  "request_id": "client-uuid-123",
  "error": null
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `type` | string | Yes | Dot-separated namespace: `battle.action`, `trade.offer` |
| `payload` | object | Yes | Type-specific data |
| `request_id` | string | No | Client-generated ID for request-response correlation |
| `error` | bool | No | `true` on error responses. Absent or `null` on success |

### Message Routing

The handler splits `type` on the first dot and routes by namespace.

```python
# src/core/ws/handler.py

namespace = message.type.split(".")[0]
match namespace:
    case "battle":
        await battle_ws_handler.handle(character_id, message, websocket, container)
    case _:
        # Send error: UNKNOWN_TYPE
```

Unknown namespaces return an error envelope. Invalid JSON or unparseable messages return `INVALID_MESSAGE`.

## Battle Message Types

### Client to Server

| Type | Payload | Description |
|------|---------|-------------|
| `battle.action` | `{action, move_id?, switch_to_creature_id?, item_id?}` | Submit turn action |
| `battle.forfeit` | `{}` | Forfeit the battle |
| `battle.run` | `{}` | Attempt to run from a wild battle |

### Server to Client

| Type | Payload | Description |
|------|---------|-------------|
| `battle.start` | Full battle state | Battle initiated or reconnect state |
| `battle.turn_result` | `{turn_number, events[], battle_ended, winner_character_id?, your_creature, opponent_creature}` | Turn resolved |
| `battle.end` | `{winner_character_id?, reason, battle_id}` | Battle finished |
| `battle.waiting` | `{message, battle_id?}` | Waiting for opponent action |
| `battle.opponent_ready` | `{battle_id}` | Opponent submitted their action |
| `battle.forfeit_result` | `{battle_id, status, winner_character_id?}` | You forfeited |
| `battle.opponent_forfeit` | `{battle_id, status, winner_character_id?}` | Opponent forfeited |
| `battle.escape_result` | `{success, escape_chance}` | Run attempt result |

## Trade Message Types

### Client to Server

| Type | Payload | Description |
|------|---------|-------------|
| `trade.request` | `{partner_character_id}` | Initiate trade request |
| `trade.accept` | `{trade_id}` | Accept trade request |
| `trade.reject` | `{trade_id}` | Reject trade request |
| `trade.offer` | `{items[], currency_amount}` | Update your offer |
| `trade.confirm` | `{trade_id}` | Confirm current offer |
| `trade.cancel` | `{trade_id}` | Cancel trade |

### Server to Client

| Type | Payload | Description |
|------|---------|-------------|
| `trade.incoming` | `{trade_id, from_character}` | Trade request received |
| `trade.started` | `{trade_id, partner}` | Trade session started |
| `trade.offer_updated` | `{trade_id, partner_offer}` | Partner updated their offer |
| `trade.partner_confirmed` | `{trade_id}` | Partner confirmed offer |
| `trade.completed` | `{trade_id, received_items, received_currency}` | Trade settled |
| `trade.cancelled` | `{trade_id, reason}` | Trade cancelled |

## Session Per Message

WebSocket connections are long-lived. Holding a database session for the entire connection would exhaust the pool. Each message that requires DB access opens its own scoped session via `container()`.

```python
# src/modules/battles/ws_handler.py

async def _handle_action(
    character_id: UUID,
    message: WSMessage,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    action_dto = SubmitActionDTO(**message.payload)

    async with container() as request_scope:
        session = await request_scope.get(AsyncSession)
        result = await battle_service.submit_action(
            session, battle_session_manager, event_bus,
            character_id, action_dto,
        )
        await session.commit()

    # Send results via WebSocket (outside transaction)
    await _send_turn_result(character_id, battle_session, result, websocket, message.request_id)
```

The `commit()` call sits inside the scope block. WebSocket messages are sent after the scope closes -- outside the transaction boundary.

## TurnTimerManager

Each active battle gets a 60-second `asyncio.Task`. If a player does not submit an action in time, the server auto-forfeits them. Defined in `src/modules/battles/services/turn_timer.py`.

```python
# src/modules/battles/services/turn_timer.py

class TurnTimerManager:
    def __init__(self, on_timeout: Callable[[UUID], Awaitable[None]]) -> None:
        self._timers: dict[UUID, asyncio.Task[None]] = {}
        self._on_timeout = on_timeout

    def start(self, battle_id: UUID, timeout: int = 60) -> None:
        self.cancel(battle_id)
        self._timers[battle_id] = asyncio.create_task(
            self._run(battle_id, timeout),
            name=f"turn_timer_{battle_id}",
        )

    def cancel(self, battle_id: UUID) -> None:
        task = self._timers.pop(battle_id, None)
        if task is not None:
            task.cancel()

    def cancel_all(self) -> None:
        for task in self._timers.values():
            task.cancel()
        self._timers.clear()
```

| Event | Timer action |
|-------|-------------|
| Battle created | `start(battle_id)` |
| Turn resolved, battle continues | `start(battle_id)` -- restart |
| Battle ended or forfeit | `cancel(battle_id)` |
| Timeout fires | Auto-forfeit the idle player |
| App shutdown | `cancel_all()` |

The timeout callback receives its own DI scope with a fresh database session. It commits independently from any player action.

## DisconnectManager

When a player disconnects during a battle, they get a 30-second grace period to reconnect. If they do not return, the server forfeits them. Defined in `src/core/ws/disconnect_manager.py`.

```python
# src/core/ws/disconnect_manager.py

class DisconnectManager:
    def __init__(self, on_timeout: Callable[[UUID], Awaitable[None]]) -> None:
        self._tasks: dict[UUID, asyncio.Task[None]] = {}
        self._on_timeout = on_timeout

    def schedule_forfeit(self, character_id: UUID, timeout: int = 30) -> None:
        self.cancel_forfeit(character_id)
        self._tasks[character_id] = asyncio.create_task(
            self._run(character_id, timeout),
            name=f"disconnect_forfeit_{character_id}",
        )

    def cancel_forfeit(self, character_id: UUID) -> None:
        task = self._tasks.pop(character_id, None)
        if task is not None:
            task.cancel()
```

The handler schedules a forfeit on disconnect and cancels it on reconnect:

```python
# src/core/ws/handler.py

# On reconnect (inside websocket_handler):
disconnect_manager.cancel_forfeit(character_id)

# On disconnect (inside _cleanup_on_disconnect):
if battle_session_manager.is_in_battle(character_id):
    disconnect_manager.schedule_forfeit(character_id)
```

## Reconnect Logic

Reconnect is transparent. The client opens a new WebSocket connection. The server detects the character is already in a battle and pushes the current `battle.start` payload.

```python
# src/core/ws/handler.py

if battle_session_manager.is_in_battle(character_id):
    await _send_reconnect_battle_state(character_id, websocket, container)
```

The reconnect flow:

1. Client opens a new WS connection with a valid JWT.
2. `ConnectionManager.connect()` replaces the old socket (if any) and closes it with `4009`.
3. `DisconnectManager.cancel_forfeit()` cancels the pending auto-forfeit.
4. Server calls `build_battle_state_payload()` and sends `battle.start` with the current state.
5. Client resumes from the latest turn.

REST fallback: `GET /v1/battles/{battle_id}/state` returns the same payload for clients that lost WS state entirely.

## Close Codes

| Code | Constant | Meaning |
|------|----------|---------|
| `4001` | `WS_CLOSE_AUTH_FAILED` | Missing or invalid JWT |
| `4003` | `WS_CLOSE_BANNED` | User is banned |
| `4004` | `WS_CLOSE_NO_CHARACTER` | No character found for user |
| `4008` | `WS_CLOSE_TIMEOUT` | Connection timeout (idle) |
| `4009` | `WS_CLOSE_DUPLICATE` | Duplicate connection from same character |

Constants are defined in `src/core/ws/constants.py`.

## See Also

- [request-lifecycle.md](request-lifecycle.md) -- HTTP request flow and session-per-message comparison
- [real-time.md](../../../architecture/real-time.md) -- full message catalog, battle state payloads, turn resolution flow
- [transactions-and-sessions.md](../../../architecture/transactions-and-sessions.md) -- transaction boundaries, session lifecycle
- [auth-and-security.md](../../../architecture/auth-and-security.md) -- JWT format, token validation
