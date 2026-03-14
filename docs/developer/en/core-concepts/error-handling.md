# Error Handling

Every API error follows a single JSON format and maps to a specific HTTP status code. This document explains the exception hierarchy, the response shape, and how to raise errors in service code.

## AppError Hierarchy

All application exceptions inherit from `AppError`. Each subclass sets its own `status_code` and default `detail` message.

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

The constructor accepts an optional `detail` string and arbitrary `**kwargs`. If `detail` is `None`, the class-level default is used. Extra keyword arguments are stored in `self.extra` and included in the JSON response.

### Subclasses

| Exception                | HTTP Status | Default `detail`           |
|--------------------------|-------------|----------------------------|
| `AuthenticationError`    | 401         | `Authentication failed`    |
| `ForbiddenError`         | 403         | `Forbidden`                |
| `NotFoundError`          | 404         | `Resource not found`       |
| `ConflictError`          | 409         | `Resource already exists`  |
| `ValidationError`        | 422         | `Validation error`         |
| `RateLimitExceededError` | 429         | `Rate limit exceeded`      |

All classes live in `src/core/exceptions.py` and are re-exported via `__all__`.

## JSON Error Format

Every error response has the same shape:

```json
{
  "error": "NotFoundError",
  "detail": "Character not found",
  "request_id": "a1b2c3d4-...",
  "extra": {}
}
```

| Field        | Type             | Present       | Description                           |
|--------------|------------------|---------------|---------------------------------------|
| `error`      | `string`         | always        | Exception class name                  |
| `detail`     | `string`         | always        | Human-readable message                |
| `request_id` | `string`         | when available| UUID assigned by `RequestIDMiddleware`|
| `extra`      | `object \| null` | when non-empty| Additional context from `**kwargs`    |

The `request_id` field links the response to server-side logs. Clients can include it in bug reports.

## Exception Handlers in asgi.py

Three exception handlers are registered in `src/core/asgi.py` during application startup:

```python
# src/core/asgi.py

app.add_exception_handler(AppError, app_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)
```

### AppError handler

Catches any `AppError` subclass. Uses the exception's `status_code`, `detail`, and `extra` to build the response.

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

### RequestValidationError handler

Catches Pydantic/FastAPI request validation errors. Returns HTTP 422 with the list of validation errors in `extra.errors`.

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

Catches all unhandled exceptions. Returns HTTP 500 without leaking internal details.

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

## Usage in Services

Services raise exceptions to signal errors. The router does not catch them -- the exception handlers convert them to JSON responses automatically.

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

### AuthenticationError and ForbiddenError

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

### Pattern: assign message to `msg` first

The codebase always assigns the error message to a local `msg` variable before raising. This satisfies the `ruff` linter rule that forbids inline string expressions in `raise` statements.

```python
# Correct
msg = "Character not found"
raise NotFoundError(msg)

# Wrong -- triggers ruff EM101/EM102
raise NotFoundError("Character not found")
```

## Pydantic ValidationError vs Custom ValidationError

Two different `ValidationError` classes exist in the project. They serve different purposes and are handled by different exception handlers.

| Class | Source | When raised | Handler | HTTP Status |
|-------|--------|-------------|---------|-------------|
| `fastapi.exceptions.RequestValidationError` | FastAPI/Pydantic | Invalid request body, query params, path params | `validation_exception_handler` | 422 |
| `src.core.exceptions.ValidationError` | Application | Business rule violations in service code | `app_exception_handler` | 422 |

Both return HTTP 422, but the response format differs:

**Pydantic `RequestValidationError` response:**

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

**Custom `ValidationError` response:**

```json
{
  "error": "ValidationError",
  "detail": "Insufficient funds",
  "request_id": "..."
}
```

The key difference: Pydantic errors include a structured `errors` array in `extra`. Custom validation errors carry a single `detail` message that describes the business rule violation.

When importing, use the full path to avoid confusion:

```python
from src.core.exceptions import ValidationError  # business logic
```

FastAPI handles `RequestValidationError` internally -- you never raise it manually.

## See Also

- [Architecture Overview](../../../architecture/overview.md) -- request lifecycle, middleware stack
- [Transactions and Sessions](../../../architecture/transactions-and-sessions.md) -- session boundaries, commit rules
- [Testing Strategy](../../../architecture/testing.md) -- testing error paths in services
