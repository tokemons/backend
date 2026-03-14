# Обработка ошибок

Каждая ошибка API возвращается в едином JSON-формате и привязана к конкретному HTTP status code. Этот документ описывает иерархию exception, формат ответа и правила вызова ошибок в service-коде.

## Иерархия AppError

Все application exception наследуются от `AppError`. Каждый subclass задает собственный `status_code` и сообщение `detail` по умолчанию.

```python
# src/core/exceptions.py

class AppError(Exception):
    status_code: int = 500
    detail: str = "Internal server error"

    def __init__(self, detail: str | None = None, **kwargs: Any) -> None:
        self.detail = detail or self.__class__.detail
        self.extra = kwargs
        super().__init__(self.detail)
```

Конструктор принимает опциональную строку `detail` и произвольные `**kwargs`. Если `detail` равен `None`, используется значение по умолчанию из класса. Дополнительные keyword-аргументы сохраняются в `self.extra` и включаются в JSON-ответ.

### Subclass-ы

| Exception                | HTTP Status | Default `detail`           |
|--------------------------|-------------|----------------------------|
| `AuthenticationError`    | 401         | `Authentication failed`    |
| `ForbiddenError`         | 403         | `Forbidden`                |
| `NotFoundError`          | 404         | `Resource not found`       |
| `ConflictError`          | 409         | `Resource already exists`  |
| `ValidationError`        | 422         | `Validation error`         |
| `RateLimitExceededError` | 429         | `Rate limit exceeded`      |

Все классы находятся в `src/core/exceptions.py` и экспортируются через `__all__`.

## JSON-формат ошибок

Каждый error response имеет одинаковую структуру:

```json
{
  "error": "NotFoundError",
  "detail": "Character not found",
  "request_id": "a1b2c3d4-...",
  "extra": {}
}
```

| Поле         | Тип              | Наличие       | Описание                              |
|--------------|------------------|---------------|---------------------------------------|
| `error`      | `string`         | всегда        | Имя класса exception                  |
| `detail`     | `string`         | всегда        | Человекочитаемое сообщение            |
| `request_id` | `string`         | при наличии   | UUID, назначенный `RequestIDMiddleware`|
| `extra`      | `object \| null` | при наличии   | Дополнительный контекст из `**kwargs` |

Поле `request_id` связывает ответ с серверными логами. Клиенты могут использовать его в bug report-ах.

## Exception handler-ы в asgi.py

Три exception handler-а регистрируются в `src/core/asgi.py` при старте приложения:

```python
# src/core/asgi.py

app.add_exception_handler(AppError, app_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)
```

### Handler для AppError

Перехватывает любой subclass `AppError`. Использует `status_code`, `detail` и `extra` из exception для формирования ответа.

```python
async def app_exception_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_build_error_response(
            error=exc.__class__.__name__,
            detail=exc.detail,
            request_id=_get_request_id(request),
            extra=exc.extra or None,
        ),
    )
```

### Handler для RequestValidationError

Перехватывает Pydantic/FastAPI validation error. Возвращает HTTP 422 со списком ошибок валидации в `extra.errors`.

```python
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=_build_error_response(
            error="ValidationError",
            detail="Request validation failed",
            request_id=_get_request_id(request),
            extra={"errors": exc.errors()},
        ),
    )
```

### Generic handler

Перехватывает все необработанные exception. Возвращает HTTP 500 без раскрытия внутренних деталей.

```python
async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content=_build_error_response(
            error="InternalServerError",
            detail="An unexpected error occurred",
            request_id=_get_request_id(request),
        ),
    )
```

## Использование в service-ах

Service-ы бросают exception для сигнализации об ошибках. Router их не перехватывает -- exception handler-ы автоматически конвертируют их в JSON-ответы.

### NotFoundError

```python
# src/modules/characters/services.py

async def get_character_for_user(session: AsyncSession, user: User) -> PlayerCharacter:
    repo = PlayerCharacterRepository(session)
    character = await repo.get_by_user_id(user.id)
    if character is None:
        msg = "Character not found"
        raise NotFoundError(msg)
    return character
```

### ConflictError

```python
# src/modules/characters/services.py

existing = await character_repo.get_by_user_id(user_id)
if existing is not None:
    msg = "User already has a character"
    raise ConflictError(msg)
```

### ValidationError

```python
# src/modules/currency/services.py

async def debit(session: AsyncSession, op: CurrencyOperationDTO) -> None:
    if op.amount <= 0:
        msg = "Debit amount must be positive"
        raise ValidationError(msg)

    account = await account_repo.get_account(op.character_id, op.currency_code)
    if account is None:
        msg = "No currency account found"
        raise ValidationError(msg)

    if account.balance < op.amount:
        msg = "Insufficient funds"
        raise ValidationError(msg)
```

### AuthenticationError и ForbiddenError

```python
# src/modules/auth/dependencies.py

async def resolve_current_user(request: Request, session: AsyncSession, jwt_service: JWTService) -> User:
    token = _extract_token(request)
    if token is None:
        msg = "No authentication token provided"
        raise AuthenticationError(msg)
    return await _resolve_user_from_token(token, session, jwt_service)


def require_permission(user: User, permission: str) -> None:
    if permission not in user.permission_slugs:
        msg = f"Missing required permission: {permission}"
        raise ForbiddenError(msg)
```

### Паттерн: сначала `msg`, потом `raise`

В кодовой базе сообщение об ошибке всегда присваивается в локальную переменную `msg` перед вызовом `raise`. Это требование ruff linter (правила EM101/EM102), запрещающего inline-строки в `raise`.

```python
# Правильно
msg = "Character not found"
raise NotFoundError(msg)

# Неправильно -- ruff EM101/EM102
raise NotFoundError("Character not found")
```

## Pydantic ValidationError vs Custom ValidationError

В проекте существуют два разных класса `ValidationError`. Они решают разные задачи и обрабатываются разными exception handler-ами.

| Класс | Источник | Когда бросается | Handler | HTTP Status |
|-------|----------|-----------------|---------|-------------|
| `fastapi.exceptions.RequestValidationError` | FastAPI/Pydantic | Невалидный request body, query params, path params | `validation_exception_handler` | 422 |
| `src.core.exceptions.ValidationError` | Application | Нарушение бизнес-правил в service-коде | `app_exception_handler` | 422 |

Оба возвращают HTTP 422, но формат ответа отличается:

**Ответ Pydantic `RequestValidationError`:**

```json
{
  "error": "ValidationError",
  "detail": "Request validation failed",
  "request_id": "...",
  "extra": {
    "errors": [
      {
        "loc": ["body", "amount"],
        "msg": "Input should be a valid integer",
        "type": "int_parsing"
      }
    ]
  }
}
```

**Ответ custom `ValidationError`:**

```json
{
  "error": "ValidationError",
  "detail": "Insufficient funds",
  "request_id": "..."
}
```

Ключевое отличие: Pydantic-ошибки содержат структурированный массив `errors` в `extra`. Custom validation error несет одно сообщение `detail`, описывающее нарушение бизнес-правила.

При импорте используйте полный путь, чтобы избежать путаницы:

```python
from src.core.exceptions import ValidationError  # бизнес-логика
```

FastAPI обрабатывает `RequestValidationError` самостоятельно -- вручную его бросать не нужно.

## Смотрите также

- [Архитектура проекта](../../../architecture/overview.md) -- жизненный цикл запроса, middleware stack
- [Транзакции и сессии](../../../architecture/transactions-and-sessions.md) -- границы сессий, правила commit
- [Стратегия тестирования](../../../architecture/testing.md) -- тестирование error path в service-ах
