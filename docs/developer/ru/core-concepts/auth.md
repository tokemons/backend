# Аутентификация и авторизация

API поддерживает три auth provider, выдает JWT token в HttpOnly cookies и контролирует доступ через RBAC. Этот документ объясняет, как пользователи проходят аутентификацию, как защищены endpoint и как работают permissions.

## Auth Providers

Три provider проверяют личность пользователя. Каждый возвращает `TokenResponse` с JWT cookies, установленными в response.

| Provider | Endpoint | Метод верификации |
|----------|----------|-------------------|
| TON Proof | `POST /v1/auth/ton-proof` | Ed25519 подпись proof payload |
| Telegram HMAC | `POST /v1/auth/telegram` | HMAC-SHA256 с `SHA256(bot_token)` |
| Telegram Mini App | `POST /v1/auth/telegram-mini-app` | HMAC-SHA256 с `HMAC("WebAppData", bot_token)` |
| Telegram OAuth | `GET /v1/auth/telegram/login` | OIDC id_token через JWKS |

### TON Proof

Клиент генерирует TON Connect proof payload. Сервер проверяет домен, TTL доказательства (300 секунд), собирает proof message и верифицирует Ed25519 подпись по public key.

```python
# src/modules/auth/services/ton_proof_service.py

class TonProofService:
    def verify(self, request: TonProofRequest, *, known_public_key: str | None = None) -> str:
        # 1. Check TTL
        # 2. Check domain against allowed_domains
        # 3. Parse address "workchain:hash_hex"
        # 4. Build proof_item (ton-proof-item-v2/)
        # 5. SHA256 hash chain
        # 6. Verify Ed25519 signature
        ...
```

Для возвращающихся пользователей сервер берет сохраненный `public_key`, пропуская парсинг `state_init`. Новые пользователи должны предоставить `state_init` для извлечения ключа.

### Telegram HMAC

Telegram Login Widget отправляет auth data с hash. Сервер вычисляет `HMAC-SHA256(data_check_string, SHA256(bot_token))` и сравнивает результат.

```python
# src/modules/auth/services/telegram_auth_service.py

class TelegramAuthService:
    def verify(self, auth_data: TelegramAuthRequest) -> int:
        # 1. Check auth_date TTL (300s)
        # 2. Sort fields, build data_check_string
        # 3. HMAC-SHA256 compare
        # 4. Return telegram_id
        ...
```

### Telegram Mini App

Mini App отправляет `initData` из `window.Telegram.WebApp`. Сервер использует `HMAC("WebAppData", bot_token)` как secret key.

```python
# src/modules/auth/services/telegram_mini_app_service.py

class TelegramMiniAppService:
    def __init__(self, bot_token: str, auth_ttl_seconds: int) -> None:
        self._secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
```

### Telegram OAuth

Полный OIDC flow с PKCE (S256). Сервер перенаправляет на `oauth.telegram.org`, обменивает authorization code на token и валидирует `id_token` через Telegram JWKS endpoint.

```python
# src/modules/auth/services/telegram_oauth_service.py

class TelegramOAuthService:
    def build_authorization_url(self, state: str, code_challenge: str, host: str) -> str: ...
    async def exchange_code(self, code: str, code_verifier: str, host: str) -> dict[str, object]: ...
    def validate_id_token(self, id_token: str) -> TelegramOAuthProfile: ...
```

### Общий flow логина

Все provider следуют единому flow после верификации личности:

1. Найти или создать `User` по идентификатору provider (`public_key`, `telegram_id`)
2. Назначить роль `player` новым пользователям
3. Проверить ban status (очистить истекшие временные баны)
4. Выпустить access + refresh JWT token
5. Установить HttpOnly cookies в response

## JWT Tokens

Два token выпускаются при каждом успешном логине.

| Token | TTL | Claims | Cookie name |
|-------|-----|--------|-------------|
| Access | 30 минут | `sub`, `permissions[]`, `exp`, `iat`, `type` | `access_token` |
| Refresh | 7 дней | `sub`, `exp`, `iat`, `type` | `refresh_token` |

### Access Token Payload

```json
{
  "sub": "550e8400-e29b-41d4-a716-446655440000",
  "permissions": ["users.list", "species.create"],
  "type": "access",
  "iat": 1699998200,
  "exp": 1700000000
}
```

### Создание token

```python
# src/modules/auth/services/jwt_service.py

class JWTService:
    def create_access_token(self, user_id: uuid.UUID, permissions: list[str]) -> str:
        payload = {
            "sub": str(user_id),
            "permissions": permissions,
            "type": "access",
            "iat": now,
            "exp": now + self._access_ttl,
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)
```

### Конфигурация cookies

```python
# src/modules/auth/services/jwt_service.py

def set_auth_cookies(self, response: Response, access_token: str, refresh_token: str) -> None:
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=self._cookie_secure,
        samesite=self._cookie_samesite,
        path="/",
        max_age=int(self._access_ttl.total_seconds()),
    )
```

| Атрибут | Значение | Назначение |
|---------|----------|------------|
| `HttpOnly` | `true` | Защита от XSS-кражи token |
| `Secure` | `true` (production) | Передача только по HTTPS |
| `SameSite` | настраиваемый (`none` по умолчанию) | Защита от CSRF |
| `Path` | `/` | Доступен для всех endpoint |
| `Max-Age` | Совпадает с TTL token | Автоистечение вместе с token |

### Обновление token

`POST /v1/auth/refresh` читает `refresh_token` из cookies, валидирует его и выпускает новую пару token.

```python
# src/modules/auth/routers/auth.py

@auth_router.post("/refresh")
async def refresh_token(request: Request, response: Response, service: FromDishka[AuthService], ...):
    refresh_tok = request.cookies.get("refresh_token")
    if not refresh_tok:
        raise AuthenticationError("No refresh token provided")
    result = await service.refresh(refresh_tok, response)
    await session.commit()
    return result
```

### Конфигурация JWT

Настройки находятся в `src/config.py` в классе `JWTSettings`.

```python
# src/config.py

class JWTSettings(BaseModel):
    secret: SecretStr = SecretStr("dev-secret-change-in-production!")
    algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_ttl_minutes: int = 30
    refresh_token_ttl_days: int = 7
    cookie_secure: bool = True
    cookie_samesite: Literal["strict", "lax", "none"] = "none"
```

Переменные окружения используют разделитель `__`: `JWT__SECRET`, `JWT__ACCESS_TOKEN_TTL_MINUTES`, `JWT__REFRESH_TOKEN_TTL_DAYS`.

## Auth Dependencies

Модуль auth предоставляет три инструмента для защиты endpoint. Все подключены через Dishka DI.

### Required User

Инъекция `FromDishka[User]` требует аутентификации. Возвращает 401 при отсутствии валидного token, 403 если пользователь забанен.

```python
# src/modules/auth/routers/auth.py

@auth_router.get("/me")
async def get_me(user: FromDishka[User]) -> UserReadDTO:
    return UserReadDTO.model_validate(user)
```

### Optional User

Инъекция `FromDishka[User | None]` для endpoint, работающих с аутентификацией и без неё. Возвращает `None` при отсутствии token. При наличии невалидного token возвращает 401, при бане -- 403.

```python
# src/modules/auth/routers/auth.py

@auth_router.post("/ton-proof")
async def login_ton(
    data: TonProofRequest,
    response: Response,
    service: FromDishka[AuthService],
    session: FromDishka[AsyncSession],
    current_user: FromDishka[User | None],  # optional: enables account linking
) -> TokenResponse:
    result = await service.login_ton(data, response, current_user=current_user)
    ...
```

### Permission Guard

Вызов `require_permission(user, "module.action")` после инъекции required user. Выбрасывает `ForbiddenError` при отсутствии permission.

```python
# src/modules/auth/dependencies.py

def require_permission(user: User, permission: str) -> None:
    if permission not in user.permission_slugs:
        raise ForbiddenError(f"Missing required permission: {permission}")
```

```python
# src/modules/auth/routers/users.py

@users_router.post("/{user_id}/ban")
async def ban_user(user_id: uuid.UUID, data: BanRequestDTO, user: FromDishka[User], ...):
    require_permission(user, "users.ban")
    ...
```

### Извлечение token

Token извлекается сначала из cookie `access_token`, затем из заголовка `Authorization: Bearer ...` как fallback.

```python
# src/modules/auth/dependencies.py

def _extract_token(request: Request) -> str | None:
    token = request.cookies.get("access_token")
    if token:
        return token
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header[len("Bearer "):]
    return None
```

## RBAC

Пользователям назначаются роли. Роли содержат permissions. Permissions проверяются на уровне endpoint.

```
User  -->>  UserRole  -->>  Role  -->>  RolePermission  -->>  Permission
```

### Модели

```python
# src/modules/auth/models.py

class User(SAModel):
    @property
    def permission_slugs(self) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for role in self.roles:
            for slug in role.permission_slugs:
                if slug not in seen:
                    seen.add(slug)
                    result.append(slug)
        return result
```

Permissions загружаются жадно: `User.roles` использует `lazy="selectin"`, `Role.permissions` тоже использует `lazy="selectin"`.

### Роли по умолчанию

| Роль | Автоназначение | Типичные permissions |
|------|----------------|----------------------|
| `player` | Да (при первом логине) | Базовые игровые операции |
| `moderator` | Нет (назначает admin) | Управление игроками, модерация контента |
| `admin` | Нет (ручная настройка) | Полный доступ к системе |

### Endpoint управления ролями

| Endpoint | Требуемый permission |
|----------|----------------------|
| `GET /v1/roles` | `roles.list` |
| `POST /v1/users/{id}/roles` | `roles.assign` |
| `DELETE /v1/users/{id}/roles/{role_id}` | `roles.assign` |

### Permission Slugs

Slug permissions следуют паттерну `module.action`: `users.list`, `users.ban`, `roles.assign`, `species.create`.

## Система банов

Баны хранятся непосредственно в модели `User`. Проверка бана выполняется при резолве token -- каждый запрос с аутентификацией проверяется.

| Состояние | `is_banned` | `banned_until` | Поведение |
|-----------|-------------|----------------|-----------|
| Не забанен | `false` | `null` | Обычный доступ |
| Временный бан | `true` | будущая дата | Заблокирован до истечения |
| Перманентный бан | `true` | `null` | Заблокирован навсегда |
| Истекший временный бан | `true` | прошедшая дата | Автоочистка при следующем запросе |

```python
# src/modules/auth/models.py

def clear_expired_ban(self) -> bool:
    if not self.is_banned:
        return False
    if self.banned_until is not None and self.banned_until <= datetime.now(tz=UTC):
        self.is_banned = False
        self.banned_until = None
        self.ban_reason = None
        return True
    raise ForbiddenError(f"User is banned: {self.ban_reason}")
```

Забаненные пользователи получают HTTP 403 с `ban_reason` в ответе. Endpoint бана и разбана требуют permission `users.ban`.

```python
# src/modules/auth/routers/users.py

@users_router.post("/{user_id}/ban")
async def ban_user(user_id: uuid.UUID, data: BanRequestDTO, user: FromDishka[User], ...):
    require_permission(user, "users.ban")
    target = await ban_service.ban_user(session, user_id, data.reason, data.duration_hours)
    ...
```

## WebSocket Auth

WebSocket соединения аутентифицируются через query parameter. Браузеры могут не отправлять cookies при WS handshake.

```
ws://host/v1/ws/game?token=<access_token>
```

```python
# src/core/ws/handler.py

async def websocket_handler(websocket: WebSocket, jwt_service: FromDishka[JWTService], ...):
    await websocket.accept()
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=WS_CLOSE_AUTH_FAILED, reason="Token required")
        return
    character_id = await _authenticate(websocket, token, container, jwt_service)
    ...
```

Функция `_authenticate` переиспользует `_resolve_user_from_token` из `dependencies.py` -- та же логика валидации, что и для HTTP endpoint.

### WS Close Codes

| Code | Константа | Значение |
|------|-----------|----------|
| 4001 | `WS_CLOSE_AUTH_FAILED` | Отсутствует или невалидный token |
| 4003 | `WS_CLOSE_BANNED` | Пользователь забанен |
| 4004 | `WS_CLOSE_NO_CHARACTER` | У пользователя нет игрового персонажа |

Коды определены в `src/core/ws/constants.py`.

## Уровни аутентификации

| Уровень | Механизм | HTTP status при ошибке | Примеры endpoint |
|---------|----------|------------------------|------------------|
| Public | Нет auth dependency | -- | `GET /v1/creatures/species` |
| Optional | `FromDishka[User \| None]` | 401 при невалидном token | `POST /v1/auth/ton-proof` (привязка аккаунта) |
| Required | `FromDishka[User]` | 401 без token, 403 при бане | `GET /v1/auth/me`, `POST /v1/breeding/breed` |
| Permission-guarded | `FromDishka[User]` + `require_permission()` | 401/403 как выше, 403 без permission | `POST /v1/users/{id}/ban`, `GET /v1/roles` |

## Переменные окружения

| Переменная | Значение по умолчанию | Описание |
|------------|----------------------|----------|
| `JWT__SECRET` | `dev-secret-change-in-production!` | Ключ подписи HMAC |
| `JWT__ALGORITHM` | `HS256` | Алгоритм JWT (`HS256`, `HS384`, `HS512`) |
| `JWT__ACCESS_TOKEN_TTL_MINUTES` | `30` | Время жизни access token |
| `JWT__REFRESH_TOKEN_TTL_DAYS` | `7` | Время жизни refresh token |
| `JWT__COOKIE_SECURE` | `true` | Флаг `Secure` для cookies |
| `JWT__COOKIE_SAMESITE` | `none` | Политика `SameSite` |
| `TON__PROOF_TTL_SECONDS` | `300` | Окно валидности TON proof |
| `TON__ALLOWED_DOMAINS` | `[]` | Разрешенные домены для TON proof |
| `TELEGRAM__BOT_TOKEN` | -- | Token бота Telegram (используется всеми Telegram provider) |
| `TELEGRAM__AUTH_TTL_SECONDS` | `300` | Время валидности auth data Telegram |
| `TELEGRAM__OAUTH_CLIENT_SECRET` | -- | Client secret для Telegram OAuth |
| `TELEGRAM__OAUTH_ALLOWED_HOSTS` | `[]` | Разрешенные redirect host для OAuth |

## See Also

- `dependency-injection.md` -- как Dishka связывает auth provider и request-scoped dependencies
- `websocket.md` -- маршрутизация WebSocket сообщений и battle sessions
