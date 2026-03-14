# Request Lifecycle

Каждый HTTP-запрос проходит через фиксированную цепочку middleware, получает сессию базы данных, делегирует работу сервисам и делает ровно один commit в роутере. На этой странице описан каждый этап и поведение при ошибках.

## Полный цикл запроса

```mermaid
sequenceDiagram
    participant C as Client
    participant RID as RequestIDMiddleware
    participant RL as RateLimitMiddleware
    participant CORS as CORSMiddleware
    participant R as Router
    participant DI as Dishka (DI)
    participant S as Service
    participant Repo as Repository
    participant DB as PostgreSQL

    C->>RID: HTTP Request
    RID->>RID: Генерация/извлечение X-Request-ID
    RID->>RID: Привязка request_id к loguru context

    RID->>RL: Forward request
    RL->>RL: Проверка IP bucket
    alt IP rate limited
        RL-->>C: 429 + Retry-After
    end
    RL->>RL: Декодирование JWT, проверка account bucket
    RL->>RL: Поиск endpoint rule, проверка endpoint bucket
    alt Account или endpoint rate limited
        RL-->>C: 429 + Retry-After
    end

    RL->>CORS: Forward request
    CORS->>R: Forward request

    R->>DI: Разрешение AsyncSession, User, сервисов
    DI-->>R: session, user, ...

    R->>S: service.do_work(session, ...)
    S->>Repo: repo.create(data) / repo.get(id)
    Repo->>DB: INSERT/UPDATE (flush)
    DB-->>Repo: rows + PKs
    Repo-->>S: ReadDTO
    S-->>R: result

    R->>DB: session.commit()
    DB-->>R: Transaction committed
    R-->>C: JSON Response + X-Request-ID + X-RateLimit-*
```

## Middleware Stack

Middleware добавляется в `src/core/asgi.py` через `app.add_middleware()`. Starlette выполняет middleware в обратном порядке регистрации: последний добавленный запускается первым при входящем запросе.

```python
# src/core/asgi.py

# Порядок middleware: последний добавленный выполняется первым
# 1. CORS (innermost - обработка preflight)
app.add_middleware(CORSMiddleware, ...)

# 2. Rate limiting (раннее отклонение при превышении лимита)
app.add_middleware(RateLimitMiddleware, counter=counter, config=rl_config)

# 3. Request ID (outermost - выполняется первым, генерирует/отслеживает ID)
app.add_middleware(RequestIDMiddleware)
```

Порядок выполнения для входящего запроса:

| Порядок | Middleware | Назначение | Файл |
|---------|-----------|------------|------|
| 1 | `RequestIDMiddleware` | Генерация UUID, сохранение в `request.state`, привязка к loguru | `src/core/middleware/request_id.py` |
| 2 | `RateLimitMiddleware` | Трёхуровневая проверка sliding window: IP, account, endpoint | `src/core/middleware/rate_limit.py` |
| 3 | `CORSMiddleware` | CORS-заголовки, обработка preflight | Встроенный в Starlette |

Ответ проходит через ту же цепочку в обратном направлении. `RequestIDMiddleware` добавляет `X-Request-ID` в ответ. `RateLimitMiddleware` добавляет заголовки `X-RateLimit-*`.

## Получение сессии

Роутер не создаёт сессии вручную. Dishka внедряет `AsyncSession` как request-scoped зависимость.

```python
# src/modules/characters/routers.py

@router.post("/me", status_code=status.HTTP_201_CREATED)
async def create_character(
    data: PlayerCharacterCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    result = await services.create_character(session, user.id, data)
    await session.commit()
    return result
```

`AsyncSessionMaker` настраивает engine с `autoflush=False` и `autocommit=False`. Никакой SQL не выполняется, пока код явно не вызовет `flush()` или `commit()`.

```python
# src/db/session.py

class AsyncSessionMaker:
    _engine = create_async_engine(
        url=settings.db.get_url().get_secret_value(),
        pool_pre_ping=True,
        pool_size=8, max_overflow=4,
        pool_timeout=10, pool_recycle=300,
    )
    _sessionmaker = async_sessionmaker(
        bind=_engine, autoflush=False, autocommit=False,
    )
```

## Вызовы сервисов: flush, а не commit

Сервисы получают сессию, выполняют бизнес-логику и вызывают `flush()` для отправки SQL в базу. Они никогда не вызывают `commit()`.

`flush()` отправляет SQL-запросы и назначает primary keys, но оставляет транзакцию открытой. Данные видны внутри той же сессии, но ещё не записаны на диск.

| Операция | Эффект | Состояние транзакции |
|----------|--------|----------------------|
| `flush()` | Отправляет SQL, назначает PK | Открыта, откат возможен |
| `commit()` | Завершает транзакцию | Закрыта, изменения постоянны |

Такое разделение позволяет роутеру координировать несколько сервисов атомарно. Если любой сервис выбросит исключение, всё откатится.

## Граница commit в роутере

Роутер -- единственное место, где вызывается `session.commit()`. Один запрос, один commit, одна граница транзакции.

```python
# src/modules/characters/routers.py

@router.patch("/me")
async def update_character(
    data: PlayerCharacterUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    result = await services.update_character(session, user.id, data)
    await session.commit()
    return result
```

Эндпоинты только для чтения не вызывают `commit()`. Сессия закрывается без сохранения.

```python
@router.get("/me")
async def get_my_character(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    return await services.get_my_character(session, user.id)
```

## Обработка ошибок: rollback и exception handlers

Когда сервис или репозиторий выбрасывает исключение, context manager сессии автоматически откатывает транзакцию. Затем исключение попадает в один из трёх зарегистрированных обработчиков.

```python
# src/core/asgi.py

app.add_exception_handler(AppError, app_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)
```

```mermaid
flowchart TD
    A[Сервис выбрасывает исключение] --> B{Тип исключения?}
    B -->|Наследник AppError| C[app_exception_handler]
    B -->|RequestValidationError| D[validation_exception_handler]
    B -->|Любой другой Exception| E[generic_exception_handler]

    C --> F["JSON: status из exc.status_code, имя класса, detail, request_id"]
    D --> G["JSON: 422, список ошибок валидации, request_id"]
    E --> H["JSON: 500, общее сообщение, request_id"]

    A --> R[session.__aexit__ rollback]
    R --> B
```

Иерархия исключений определена в `src/core/exceptions.py`:

| Exception | HTTP Status | Default detail |
|-----------|-------------|----------------|
| `NotFoundError` | 404 | Resource not found |
| `ConflictError` | 409 | Resource already exists |
| `ValidationError` | 422 | Validation error |
| `RateLimitExceededError` | 429 | Rate limit exceeded |
| `AuthenticationError` | 401 | Authentication failed |
| `ForbiddenError` | 403 | Forbidden |

Каждый ответ об ошибке содержит `request_id` для трассировки.

## WebSocket: Session Per Message

WebSocket-соединения долгоживущие. Удержание сессии БД на всё время соединения исчерпало бы пул. Вместо этого каждое сообщение, обращающееся к базе, открывает собственную сессию через `container()`.

```python
# src/modules/battles/ws_handler.py

async def _handle_action(
    character_id: UUID,
    message: WSMessage,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    # ...
    async with container() as request_scope:
        session = await request_scope.get(AsyncSession)
        try:
            result = await battle_service.submit_action(
                session, battle_session_manager, event_bus,
                character_id, action_dto,
            )
            await session.commit()
        except Exception as exc:
            await _send_error(websocket, "ACTION_FAILED", str(exc), message.request_id)
            return
    # Отправка результатов через WebSocket (за пределами транзакции)
```

Ключевые отличия от HTTP:

| Аспект | HTTP | WebSocket |
|--------|------|-----------|
| Время жизни сессии | Одна на запрос | Одна на сообщение |
| Источник сессии | Dishka request scope | `container()` -- ручной scope |
| Middleware | Полный стек (RequestID, RateLimit, CORS) | Не применяется (WS-маршрут вне HTTP middleware) |
| Аутентификация | На каждый запрос через Dishka providers | Один раз при подключении, далее переиспользуется `character_id` |
| Ответ об ошибке | JSON через exception handlers | `WSResponse` с `error=True` |

WS-эндпоинт регистрируется вне стека middleware:

```python
# src/core/asgi.py

app.add_api_websocket_route("/v1/ws/game", websocket_handler)
```

Аутентификация происходит один раз при открытии соединения. Обработчик извлекает JWT из query params, разрешает пользователя и персонажа, затем входит в цикл обработки сообщений. Каждое сообщение маршрутизируется по namespace (`battle.*`) к соответствующему обработчику.

## See Also

- [transactions-and-sessions.md](../../../architecture/transactions-and-sessions.md) -- границы транзакций, savepoints, антипаттерны
- [database.md](../../../architecture/database.md) -- ER-диаграмма, индексы, миграции
- [auth-and-security.md](../../../architecture/auth-and-security.md) -- JWT-флоу, RBAC, TON/Telegram auth
- [error-handling.md](error-handling.md) -- иерархия исключений, формат ответов об ошибках
- [real-time.md](../../../architecture/real-time.md) -- WebSocket-протокол, battle sessions
