# Authentication & Security

Multi-provider auth (TON wallet + Telegram), JWT tokens in HTTP-only cookies, RBAC with cached permissions. See [ADR-008](adr/008-cookie-based-jwt.md) and [ADR-009](adr/009-permissions-in-jwt-claims.md).

## TON Auth Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    participant TON as TON Blockchain

    C->>C: TON Connect: generate proof payload
    C->>S: POST /v1/auth/ton-proof {proof}
    S->>S: Parse TON Connect proof payload
    S->>S: Validate state_init (first-time)
    S->>S: Verify Ed25519 signature
    S->>S: Check proof TTL (300s)
    S->>S: Find or create User by public_key
    S->>S: Auto-assign "player" role (new users)
    S->>S: Check ban status
    S->>S: Resolve permissions from roles
    S->>S: Generate access + refresh JWT
    S-->>C: Set-Cookie: access_token, refresh_token
```

## Telegram Auth Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant TG as Telegram
    participant S as Server

    C->>TG: Telegram Login Widget
    TG-->>C: Auth data (id, first_name, hash, auth_date)
    C->>S: POST /v1/auth/telegram {auth_data}
    S->>S: Compute HMAC-SHA256(data_check_string, SHA256(bot_token))
    S->>S: Verify hash matches
    S->>S: Check auth_date TTL (300s)
    S->>S: Find or create User by telegram_id
    S->>S: Auto-assign "player" role (new users)
    S->>S: Check ban status
    S->>S: Resolve permissions from roles
    S->>S: Generate access + refresh JWT
    S-->>C: Set-Cookie: access_token, refresh_token
```

## Token Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Login: POST /v1/auth/ton-proof or /telegram
    Login --> Active: Set access_token + refresh_token cookies

    state Active {
        [*] --> ValidToken
        ValidToken --> ValidToken: Normal requests (Cookie: access_token)
        ValidToken --> Expired: Access token TTL (30 min)
        Expired --> Refreshed: POST /v1/auth/refresh (Cookie: refresh_token)
        Refreshed --> ValidToken: New access_token + refresh_token
        Expired --> LoggedOut: Refresh token also expired (7 days)
    }

    Active --> LoggedOut: POST /v1/auth/logout
    LoggedOut --> [*]: Clear cookies
```

### Token Configuration

| Token | TTL | Claims | Storage |
|-------|-----|--------|---------|
| Access token | 30 minutes | `sub`, `permissions[]`, `exp`, `iat`, `type` | HTTP-only cookie |
| Refresh token | 7 days | `sub`, `exp`, `iat`, `type` | HTTP-only cookie |

### Access Token Claims

```json
{
  "sub": "user-uuid",
  "permissions": ["users.list", "species.create"],
  "exp": 1700000000,
  "iat": 1699998200,
  "type": "access"
}
```

### Cookie Configuration

| Attribute | Value | Rationale |
|-----------|-------|-----------|
| `HttpOnly` | `true` | Prevent XSS token theft |
| `Secure` | `true` (production) | HTTPS-only transmission |
| `SameSite` | `Lax` | CSRF protection for mutations |
| `Path` | `/` | Available for all endpoints |
| `Max-Age` | Token TTL | Auto-expire with token |

## FastAPI Dependencies

### CurrentUser (required auth)

```python
async def get_current_user(request: Request) -> User:
    """Extract and validate JWT from cookie or Authorization header.
    Cookie takes priority. Raises 401 if missing/invalid, 403 if banned."""
    ...

CurrentUser = Annotated[User, Depends(get_current_user)]
```

```python
@router.get("/me")
async def get_me(user: CurrentUser) -> UserReadDTO:
    return UserReadDTO.model_validate(user)
```

### OptionalUser (optional auth)

```python
async def get_optional_user(request: Request) -> User | None:
    """Extract JWT if present, return None if missing.
    Still raises 401 if token is present but invalid.
    Still raises 403 if user is banned."""
    ...

OptionalUser = Annotated[User | None, Depends(get_optional_user)]
```

```python
@router.get("/species")
async def list_species(user: OptionalUser) -> list[SpeciesDTO]:
    # user may be None for public access
    ...
```

### Permission Guard

```python
def require_permission(user: User, permission: str) -> None:
    """Check if user has the required permission.
    Raises ForbiddenError if missing. Permission slugs: "module.action"."""
    if permission not in user.permissions:
        raise ForbiddenError(f"Missing permission: {permission}")
```

```python
@router.post("/{user_id}/ban")
async def ban_user(user_id: UUID, user: CurrentUser, ...) -> UserReadDTO:
    require_permission(user, "users.ban")
    ...
```

## Auth Levels

| Level | Dependency | Behavior | Example Endpoints |
|-------|------------|----------|-------------------|
| Public | None | No auth required | `GET /v1/creatures/species`, `GET /v1/maps` |
| Optional | `OptionalUser` | Auth extracted if present | `GET /v1/creatures/species` (user-specific data) |
| Required | `CurrentUser` | 401 if no valid token | `GET /v1/characters/me`, `POST /v1/breeding/breed` |
| Permission | `CurrentUser` + `require_permission()` | 401 if no token, 403 if missing perm | `POST /v1/users/{id}/ban` |

## RBAC Model

```mermaid
erDiagram
    users ||--o{ user_roles : has
    roles ||--o{ user_roles : assigned_to
    roles ||--o{ role_permissions : has
    permissions ||--o{ role_permissions : granted_by

    users {
        uuid id PK
        string public_key UK
        bigint telegram_id UK
        bool is_banned
        datetime banned_until
        string ban_reason
    }
    roles {
        uuid id PK
        string name UK
    }
    permissions {
        uuid id PK
        string slug UK
    }
```

### Default Roles

| Role | Permissions | Auto-assigned |
|------|------------|---------------|
| `player` | Basic game operations | Yes (on first auth) |
| `moderator` | Player management, content moderation | No (admin grants) |
| `admin` | Full system access | No (manual setup) |

## Ban System

| State | `is_banned` | `banned_until` | Effect |
|-------|-------------|---------------|--------|
| Not banned | `false` | `null` | Normal access |
| Temporary ban | `true` | future DateTime | Blocked until `banned_until` |
| Permanent ban | `true` | `null` | Blocked indefinitely |
| Expired temp ban | `true` | past DateTime | Auto-allowed (checked during token validation) |

Ban check runs during token validation. Banned users receive 403 with `ban_reason` and `banned_until` in the response.

## Auth Module Structure

```
src/modules/auth/
├── __init__.py
├── models.py                    # User, Role, Permission, UserRole, RolePermission
├── dto.py                       # TonProofRequest, TelegramAuthRequest, TokenResponse
├── repositories.py              # UserRepository, RoleRepository
├── services/
│   ├── __init__.py
│   ├── auth_service.py          # Login orchestration, user creation
│   ├── jwt_service.py           # Token create/validate, cookie management
│   ├── ton_proof_service.py     # TON Connect proof verification (Ed25519)
│   ├── telegram_auth_service.py # Telegram Login HMAC-SHA256 verification
│   └── rbac_service.py          # Role/permission CRUD, user role assignment
├── dependencies.py              # CurrentUser, OptionalUser, require_permission
└── routers.py                   # Auth + user management endpoints
```

### Service Responsibilities

| Service | Responsibility |
|---------|---------------|
| `AuthService` | Login orchestration: verify → find/create user → check ban → issue tokens |
| `JWTService` | Token creation/validation, cookie setting/clearing, token extraction |
| `TonProofService` | TON Connect proof payload parsing, Ed25519 signature verification |
| `TelegramAuthService` | Telegram Login HMAC-SHA256 verification, auth data TTL check |
| `RBACService` | Role/permission CRUD, user role assignment, permission resolution |

## WebSocket Auth

WebSocket connections authenticate via query parameter (cookies may not be sent during WS handshake):

```
ws://host/v1/ws/game?token=<access_token>
```

Close codes for auth failures:

| Code | Meaning |
|------|---------|
| 4001 | Authentication failed (missing/invalid token) |
| 4003 | User is banned |

## Threat Model

### XSS (Cross-Site Scripting)

| Vector | Mitigation |
|--------|------------|
| Token theft via DOM injection | HTTP-only cookies — JavaScript cannot access tokens |
| Stored XSS in user-generated content | No user-generated HTML; all responses are JSON |
| DOM manipulation | SPA client should use framework escaping (React/Vue auto-escape) |

### CSRF (Cross-Site Request Forgery)

| Vector | Mitigation |
|--------|------------|
| Cross-origin state-changing requests | `SameSite=Lax` on cookies blocks cross-origin POST/PUT/DELETE |
| GET-based state changes | No state changes on GET endpoints (REST convention) |

### Token Theft

| Vector | Mitigation |
|--------|------------|
| XSS token extraction | HTTP-only cookies (see above) |
| Network interception | `Secure` flag ensures HTTPS-only transmission |
| Token in URL (WebSocket) | Server logs should not log query parameters |
| Refresh token theft | Short access token TTL (30 min) limits damage window |

### Replay Attacks

| Vector | Mitigation |
|--------|------------|
| Captured token reuse | Short TTL (30 min) limits replay window |
| TON proof replay | Proof TTL (300s) + `proof.timestamp` validation |
| Telegram auth replay | `auth_date` TTL (300s) |

### Rate Limit Bypass

| Vector | Mitigation |
|--------|------------|
| IP rotation | Per-IP rate limiting with token bucket; see [ADR-011](adr/011-rate-limiter-strategy.md) |
| Distributed attack | Phase 2: Redis sliding window for multi-instance support |
| Health endpoint abuse | `/v1/health` excluded from rate limiting |

### Privilege Escalation

| Vector | Mitigation |
|--------|------------|
| JWT claim tampering | HS256 signature verification with server-side secret |
| Role modification | Role changes require `admin` permission |
| Permission caching staleness | 30-min access token TTL; ban check queries DB directly |

### Environment Variables

```env
JWT__SECRET=your-secret-key
JWT__ACCESS_TOKEN_TTL_MINUTES=30
JWT__REFRESH_TOKEN_TTL_DAYS=7
TON__NETWORK=mainnet
TON__ALLOWED_DOMAINS=["tokemons.io"]
TON__PROOF_TTL_SECONDS=300
TELEGRAM__BOT_TOKEN=123456:ABC-DEF
TELEGRAM__AUTH_TTL_SECONDS=300
```
