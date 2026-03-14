# Authentication and Authorization

The API supports three auth providers, issues JWT tokens in HttpOnly cookies, and enforces access via RBAC. Read this to understand how users authenticate, how endpoints are protected, and how permissions work.

## Auth Providers

Three providers verify user identity. Each returns a `TokenResponse` with JWT cookies set on the response.

| Provider | Endpoint | Verification method |
|----------|----------|---------------------|
| TON Proof | `POST /v1/auth/ton-proof` | Ed25519 signature over proof payload |
| Telegram HMAC | `POST /v1/auth/telegram` | HMAC-SHA256 with `SHA256(bot_token)` |
| Telegram Mini App | `POST /v1/auth/telegram-mini-app` | HMAC-SHA256 with `HMAC("WebAppData", bot_token)` |
| Telegram OAuth | `GET /v1/auth/telegram/login` | OIDC id_token validated via JWKS |

### TON Proof

The client generates a TON Connect proof payload. The server validates the domain, checks proof TTL (300s), builds the proof message, and verifies the Ed25519 signature against the public key.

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

For returning users the server looks up the stored `public_key`, skipping `state_init` parsing. New users must provide `state_init` to extract the key.

### Telegram HMAC

The Telegram Login Widget sends auth data with a hash. The server computes `HMAC-SHA256(data_check_string, SHA256(bot_token))` and compares.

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

Mini Apps send `initData` from `window.Telegram.WebApp`. The server uses `HMAC("WebAppData", bot_token)` as the secret key.

```python
# src/modules/auth/services/telegram_mini_app_service.py

class TelegramMiniAppService:
    def __init__(self, bot_token: str, auth_ttl_seconds: int) -> None:
        self._secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
```

### Telegram OAuth

Full OIDC flow with PKCE (S256). The server redirects to `oauth.telegram.org`, exchanges the authorization code for tokens, and validates the `id_token` via Telegram's JWKS endpoint.

```python
# src/modules/auth/services/telegram_oauth_service.py

class TelegramOAuthService:
    def build_authorization_url(self, state: str, code_challenge: str, host: str) -> str: ...
    async def exchange_code(self, code: str, code_verifier: str, host: str) -> dict[str, object]: ...
    def validate_id_token(self, id_token: str) -> TelegramOAuthProfile: ...
```

### Common Login Flow

All providers follow the same flow after identity verification:

1. Find or create `User` by provider identity (`public_key`, `telegram_id`)
2. Auto-assign `player` role to new users
3. Check ban status (clear expired temp bans)
4. Issue access + refresh JWT tokens
5. Set HttpOnly cookies on the response

## JWT Tokens

Two tokens are issued on every successful login.

| Token | TTL | Claims | Cookie name |
|-------|-----|--------|-------------|
| Access | 30 minutes | `sub`, `permissions[]`, `exp`, `iat`, `type` | `access_token` |
| Refresh | 7 days | `sub`, `exp`, `iat`, `type` | `refresh_token` |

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

### Token Creation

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

### Cookie Configuration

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

| Attribute | Value | Purpose |
|-----------|-------|---------|
| `HttpOnly` | `true` | Prevents XSS token theft |
| `Secure` | `true` (production) | HTTPS-only transmission |
| `SameSite` | configurable (`none` default) | CSRF protection |
| `Path` | `/` | Available to all endpoints |
| `Max-Age` | Matches token TTL | Auto-expires with token |

### Token Refresh

`POST /v1/auth/refresh` reads `refresh_token` from cookies, validates it, and issues a new token pair.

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

### JWT Configuration

Settings are in `src/config.py` under `JWTSettings`.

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

Environment variables use `__` delimiter: `JWT__SECRET`, `JWT__ACCESS_TOKEN_TTL_MINUTES`, `JWT__REFRESH_TOKEN_TTL_DAYS`.

## Auth Dependencies

The auth module provides three tools for protecting endpoints. All are wired through Dishka DI.

### Required User

Inject `FromDishka[User]` to require authentication. Returns 401 if no valid token is present, 403 if the user is banned.

```python
# src/modules/auth/routers/auth.py

@auth_router.get("/me")
async def get_me(user: FromDishka[User]) -> UserReadDTO:
    return UserReadDTO.model_validate(user)
```

### Optional User

Inject `FromDishka[User | None]` for endpoints that work with or without auth. Returns `None` if no token is present. Still returns 401 for invalid tokens and 403 for banned users.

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

Call `require_permission(user, "module.action")` after injecting a required user. Raises `ForbiddenError` if the permission is missing.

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

### Token Extraction

The token is extracted from the `access_token` cookie first, then from the `Authorization: Bearer ...` header as fallback.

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

Users are assigned roles. Roles contain permissions. Permissions are checked at the endpoint level.

```
User  -->>  UserRole  -->>  Role  -->>  RolePermission  -->>  Permission
```

### Models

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

Permissions are loaded eagerly: `User.roles` uses `lazy="selectin"`, and `Role.permissions` also uses `lazy="selectin"`.

### Default Roles

| Role | Auto-assigned | Typical permissions |
|------|---------------|---------------------|
| `player` | Yes (on first login) | Basic game operations |
| `moderator` | No (admin grants) | Player management, content moderation |
| `admin` | No (manual setup) | Full system access |

### Role Management Endpoints

| Endpoint | Permission required |
|----------|---------------------|
| `GET /v1/roles` | `roles.list` |
| `POST /v1/users/{id}/roles` | `roles.assign` |
| `DELETE /v1/users/{id}/roles/{role_id}` | `roles.assign` |

### Permission Slugs

Permission slugs follow the `module.action` pattern: `users.list`, `users.ban`, `roles.assign`, `species.create`.

## Ban System

Bans are stored directly on the `User` model. The ban check runs during token resolution -- every request with auth is checked.

| State | `is_banned` | `banned_until` | Behavior |
|-------|-------------|----------------|----------|
| Not banned | `false` | `null` | Normal access |
| Temporary ban | `true` | future datetime | Blocked until expiry |
| Permanent ban | `true` | `null` | Blocked indefinitely |
| Expired temp ban | `true` | past datetime | Auto-cleared on next request |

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

Banned users receive HTTP 403 with the `ban_reason` in the response. Ban and unban endpoints require the `users.ban` permission.

```python
# src/modules/auth/routers/users.py

@users_router.post("/{user_id}/ban")
async def ban_user(user_id: uuid.UUID, data: BanRequestDTO, user: FromDishka[User], ...):
    require_permission(user, "users.ban")
    target = await ban_service.ban_user(session, user_id, data.reason, data.duration_hours)
    ...
```

## WebSocket Auth

WebSocket connections authenticate via a query parameter. Browsers may not send cookies during WS handshake.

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

The `_authenticate` function reuses `_resolve_user_from_token` from `dependencies.py` -- the same validation logic as HTTP endpoints.

### WS Close Codes

| Code | Constant | Meaning |
|------|----------|---------|
| 4001 | `WS_CLOSE_AUTH_FAILED` | Missing or invalid token |
| 4003 | `WS_CLOSE_BANNED` | User is banned |
| 4004 | `WS_CLOSE_NO_CHARACTER` | User has no game character |

These codes are defined in `src/core/ws/constants.py`.

## Auth Levels

| Level | Mechanism | HTTP status on failure | Example endpoints |
|-------|-----------|------------------------|-------------------|
| Public | No auth dependency | -- | `GET /v1/creatures/species` |
| Optional | `FromDishka[User \| None]` | 401 if token invalid | `POST /v1/auth/ton-proof` (account linking) |
| Required | `FromDishka[User]` | 401 if no token, 403 if banned | `GET /v1/auth/me`, `POST /v1/breeding/breed` |
| Permission-guarded | `FromDishka[User]` + `require_permission()` | 401/403 as above, 403 if missing permission | `POST /v1/users/{id}/ban`, `GET /v1/roles` |

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `JWT__SECRET` | `dev-secret-change-in-production!` | HMAC signing key |
| `JWT__ALGORITHM` | `HS256` | JWT algorithm (`HS256`, `HS384`, `HS512`) |
| `JWT__ACCESS_TOKEN_TTL_MINUTES` | `30` | Access token lifetime |
| `JWT__REFRESH_TOKEN_TTL_DAYS` | `7` | Refresh token lifetime |
| `JWT__COOKIE_SECURE` | `true` | Set `Secure` flag on cookies |
| `JWT__COOKIE_SAMESITE` | `none` | `SameSite` policy |
| `TON__PROOF_TTL_SECONDS` | `300` | TON proof expiration window |
| `TON__ALLOWED_DOMAINS` | `[]` | Allowed domains for TON proof |
| `TELEGRAM__BOT_TOKEN` | -- | Telegram bot token (used by all Telegram providers) |
| `TELEGRAM__AUTH_TTL_SECONDS` | `300` | Telegram auth data expiration |
| `TELEGRAM__OAUTH_CLIENT_SECRET` | -- | Telegram OAuth client secret |
| `TELEGRAM__OAUTH_ALLOWED_HOSTS` | `[]` | Allowed redirect hosts for OAuth |

## See Also

- `dependency-injection.md` -- how Dishka wires auth providers and request-scoped dependencies
- `websocket.md` -- WebSocket message routing and battle sessions
