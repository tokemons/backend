# WebSocket Protocol

Все real-time функции -- battles и trades -- работают через один WebSocket endpoint. Эта страница описывает жизненный цикл соединения, формат сообщений, механику таймеров и поведение при reconnect.

## Endpoint

```
ws://host/v1/ws/game?token=<jwt>
```

Query-параметр `token` содержит JWT access token. Endpoint зарегистрирован вне стека HTTP middleware, поэтому rate limiting и CORS к нему не применяются.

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

Handler сначала принимает соединение, затем аутентифицирует. При ошибке аутентификации сокет закрывается с соответствующим кодом. После успешной аутентификации handler входит в message loop до отключения.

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

`ConnectionManager` связывает каждый `character_id` ровно с одним `WebSocket`. Живет как module-level singleton в `src/core/ws/connection_manager.py`.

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

Ключевое поведение:

- Одно соединение на персонажа. Второе соединение от того же персонажа закрывает первое с кодом `4009`.
- `disconnect()` принимает опциональный параметр `websocket`. Если сохраненный сокет отличается от переданного, вызов игнорируется. Это предотвращает вытеснение нового соединения устаревшим disconnect.
- `send_to()` молча пропускает отправку, если персонаж offline. Неудачные отправки логируются на уровне debug.

## Message Protocol

### Envelope

Каждое сообщение -- от клиента к серверу и обратно -- использует единый envelope. Определен в `src/core/ws/models.py`:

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

Клиент отправляет:

```json
{
  "type": "battle.action",
  "payload": {"action": "attack", "move_id": "uuid"},
  "request_id": "client-uuid-123"
}
```

Сервер отвечает:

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
| `type` | string | Yes | Namespace через точку: `battle.action`, `trade.offer` |
| `payload` | object | Yes | Данные, специфичные для типа |
| `request_id` | string | No | ID от клиента для корреляции запрос-ответ |
| `error` | bool | No | `true` при ошибке. Отсутствует или `null` при успехе |

### Message Routing

Handler разбивает `type` по первой точке и маршрутизирует по namespace.

```python
# src/core/ws/handler.py

namespace = message.type.split(".")[0]
match namespace:
    case "battle":
        await battle_ws_handler.handle(character_id, message, websocket, container)
    case _:
        # Send error: UNKNOWN_TYPE
```

Неизвестные namespace возвращают error envelope. Невалидный JSON или непарсящиеся сообщения возвращают `INVALID_MESSAGE`.

## Battle Message Types

### Client to Server

| Type | Payload | Description |
|------|---------|-------------|
| `battle.action` | `{action, move_id?, switch_to_creature_id?, item_id?}` | Отправить действие хода |
| `battle.forfeit` | `{}` | Сдаться |
| `battle.run` | `{}` | Попытка сбежать из wild battle |

### Server to Client

| Type | Payload | Description |
|------|---------|-------------|
| `battle.start` | Full battle state | Battle начат или состояние при reconnect |
| `battle.turn_result` | `{turn_number, events[], battle_ended, winner_character_id?, your_creature, opponent_creature}` | Ход разрешен |
| `battle.end` | `{winner_character_id?, reason, battle_id}` | Battle завершен |
| `battle.waiting` | `{message, battle_id?}` | Ожидание действия оппонента |
| `battle.opponent_ready` | `{battle_id}` | Оппонент отправил свое действие |
| `battle.forfeit_result` | `{battle_id, status, winner_character_id?}` | Вы сдались |
| `battle.opponent_forfeit` | `{battle_id, status, winner_character_id?}` | Оппонент сдался |
| `battle.escape_result` | `{success, escape_chance}` | Результат попытки побега |

## Trade Message Types

### Client to Server

| Type | Payload | Description |
|------|---------|-------------|
| `trade.request` | `{partner_character_id}` | Инициировать trade request |
| `trade.accept` | `{trade_id}` | Принять trade request |
| `trade.reject` | `{trade_id}` | Отклонить trade request |
| `trade.offer` | `{items[], currency_amount}` | Обновить предложение |
| `trade.confirm` | `{trade_id}` | Подтвердить текущее предложение |
| `trade.cancel` | `{trade_id}` | Отменить trade |

### Server to Client

| Type | Payload | Description |
|------|---------|-------------|
| `trade.incoming` | `{trade_id, from_character}` | Получен trade request |
| `trade.started` | `{trade_id, partner}` | Trade session начата |
| `trade.offer_updated` | `{trade_id, partner_offer}` | Партнер обновил предложение |
| `trade.partner_confirmed` | `{trade_id}` | Партнер подтвердил предложение |
| `trade.completed` | `{trade_id, received_items, received_currency}` | Trade завершен |
| `trade.cancelled` | `{trade_id, reason}` | Trade отменен |

## Session Per Message

WebSocket соединения долгоживущие. Удержание database session на все время соединения исчерпало бы пул. Каждое сообщение, требующее доступа к БД, открывает собственную scoped session через `container()`.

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

Вызов `commit()` находится внутри scope block. WebSocket сообщения отправляются после закрытия scope -- вне границ транзакции.

## TurnTimerManager

Каждый активный battle получает 60-секундный `asyncio.Task`. Если игрок не отправляет действие за это время, сервер автоматически засчитывает ему forfeit. Определен в `src/modules/battles/services/turn_timer.py`.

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
| Battle создан | `start(battle_id)` |
| Ход разрешен, battle продолжается | `start(battle_id)` -- перезапуск |
| Battle завершен или forfeit | `cancel(battle_id)` |
| Timeout сработал | Auto-forfeit бездействующего игрока |
| App shutdown | `cancel_all()` |

Timeout callback получает собственный DI scope со свежей database session. Он коммитит независимо от действий игрока.

## DisconnectManager

Когда игрок отключается во время battle, ему дается 30-секундный grace period для reconnect. Если он не вернется, сервер засчитывает forfeit. Определен в `src/core/ws/disconnect_manager.py`.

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

Handler планирует forfeit при отключении и отменяет его при reconnect:

```python
# src/core/ws/handler.py

# On reconnect (inside websocket_handler):
disconnect_manager.cancel_forfeit(character_id)

# On disconnect (inside _cleanup_on_disconnect):
if battle_session_manager.is_in_battle(character_id):
    disconnect_manager.schedule_forfeit(character_id)
```

## Reconnect Logic

Reconnect прозрачен. Клиент открывает новое WebSocket соединение. Сервер обнаруживает, что персонаж уже в battle, и отправляет текущий `battle.start` payload.

```python
# src/core/ws/handler.py

if battle_session_manager.is_in_battle(character_id):
    await _send_reconnect_battle_state(character_id, websocket, container)
```

Порядок reconnect:

1. Клиент открывает новое WS соединение с валидным JWT.
2. `ConnectionManager.connect()` заменяет старый socket (если есть) и закрывает его с кодом `4009`.
3. `DisconnectManager.cancel_forfeit()` отменяет ожидающий auto-forfeit.
4. Сервер вызывает `build_battle_state_payload()` и отправляет `battle.start` с текущим состоянием.
5. Клиент продолжает с последнего хода.

REST fallback: `GET /v1/battles/{battle_id}/state` возвращает тот же payload для клиентов, полностью потерявших WS state.

## Close Codes

| Code | Constant | Meaning |
|------|----------|---------|
| `4001` | `WS_CLOSE_AUTH_FAILED` | Отсутствует или невалидный JWT |
| `4003` | `WS_CLOSE_BANNED` | Пользователь забанен |
| `4004` | `WS_CLOSE_NO_CHARACTER` | У пользователя нет персонажа |
| `4008` | `WS_CLOSE_TIMEOUT` | Connection timeout (idle) |
| `4009` | `WS_CLOSE_DUPLICATE` | Дублирующее соединение от того же персонажа |

Константы определены в `src/core/ws/constants.py`.

## See Also

- [request-lifecycle.md](request-lifecycle.md) -- HTTP request flow и сравнение session-per-message
- [real-time.md](../../../architecture/real-time.md) -- полный каталог сообщений, payload battle state, turn resolution flow
- [transactions-and-sessions.md](../../../architecture/transactions-and-sessions.md) -- границы транзакций, жизненный цикл session
- [auth-and-security.md](../../../architecture/auth-and-security.md) -- формат JWT, валидация токенов
