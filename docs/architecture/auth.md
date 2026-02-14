# Authentication & Authorization

## JWT Flow

```
Client                        Server
  │                              │
  ├── POST /v1/auth/ton-proof ──>│  (or /v1/auth/telegram)
  │   {proof payload}            │
  │                              ├── Verify signature/HMAC
  │                              ├── Find or create User
  │                              ├── Auto-assign "player" role
  │                              ├── Generate access + refresh JWT
  │<── Set-Cookie: access_token ─┤
  │    Set-Cookie: refresh_token │
  │                              │
  ├── GET /v1/characters/me ────>│  (any protected endpoint)
  │   Cookie: access_token       │
  │                              ├── Extract token from cookie (priority) or Authorization header
  │                              ├── Validate JWT, extract user_id + permissions
  │<── 200 OK ───────────────────┤
  │                              │
  ├── POST /v1/auth/refresh ────>│  (when access token expired)
  │   Cookie: refresh_token      │
  │                              ├── Validate refresh token
  │                              ├── Issue new access + refresh tokens
  │<── Set-Cookie (new tokens) ──┤
  │                              │
  ├── POST /v1/auth/logout ─────>│
  │                              ├── Clear cookies
  │<── Set-Cookie: (cleared) ────┤
```

## Token Configuration

```python
class JWTSettings(BaseModel):
    secret: SecretStr                    # JWT signing secret
    algorithm: str = "HS256"             # Signing algorithm
    access_token_ttl_minutes: int = 30   # Access token lifetime
    refresh_token_ttl_days: int = 7      # Refresh token lifetime
```

### Cookie Settings

| Attribute | Value | Rationale |
|-----------|-------|-----------|
| HttpOnly | True | Prevent XSS token theft |
| Secure | True (production) | HTTPS-only transmission |
| SameSite | Lax | CSRF protection while allowing navigation |
| Path | / | Available for all endpoints |
| Max-Age | Token TTL | Auto-expire with token |

### Token Claims

**Access Token**:
```json
{
  "sub": "user-uuid",
  "permissions": ["users.list", "species.create"],
  "exp": 1700000000,
  "iat": 1699998200,
  "type": "access"
}
```

**Refresh Token**:
```json
{
  "sub": "user-uuid",
  "exp": 1700604200,
  "iat": 1699998200,
  "type": "refresh"
}
```

Permissions are resolved from the user's roles at token issuance time and cached in access token claims. This avoids a DB lookup on every request.

## FastAPI Dependencies

### CurrentUser (required auth)

```python
from fastapi import Depends, Request
from src.modules.auth.models import User

async def get_current_user(request: Request) -> User:
    """Extract and validate JWT from cookie or Authorization header.

    Cookie takes priority over header.
    Raises 401 UnauthorizedError if token is missing or invalid.
    Raises 403 ForbiddenError if user is banned.
    """
    ...

CurrentUser = Annotated[User, Depends(get_current_user)]
```

Usage in routes:
```python
@router.get("/me")
async def get_me(user: CurrentUser) -> UserReadDTO:
    return UserReadDTO.model_validate(user)
```

### OptionalUser (optional auth)

```python
async def get_optional_user(request: Request) -> User | None:
    """Extract JWT if present, return None if missing.

    Returns None (not error) if no token provided.
    Still raises 401 if token is present but invalid.
    Still raises 403 if user is banned.
    """
    ...

OptionalUser = Annotated[User | None, Depends(get_optional_user)]
```

Usage in routes:
```python
@router.get("/species")
async def list_species(user: OptionalUser) -> list[SpeciesDTO]:
    # user may be None for public access
    ...
```

### Permission Guard

```python
from src.core.exceptions import ForbiddenError

def require_permission(user: User, permission: str) -> None:
    """Check if user has the required permission.

    Raises ForbiddenError if permission is missing.
    Permission slugs are dot-separated: "module.action"
    """
    if permission not in user.permissions:
        raise ForbiddenError(f"Missing permission: {permission}")
```

Usage in routes:
```python
@router.post("/{user_id}/ban")
async def ban_user(user_id: UUID, user: CurrentUser, ...) -> UserReadDTO:
    require_permission(user, "users.ban")
    ...
```

## 4 Auth Levels

| Level | Dependency | Behavior | Example Endpoints |
|-------|------------|----------|-------------------|
| **Public** | None | No auth required | `GET /v1/creatures/species`, `GET /v1/maps` |
| **Optional** | `OptionalUser` | Auth extracted if present, None if absent | `GET /v1/creatures/species` (may show user-specific data) |
| **Required** | `CurrentUser` | 401 if no valid token | `GET /v1/characters/me`, `POST /v1/breeding/breed` |
| **Permission** | `CurrentUser` + `require_permission()` | 401 if no token, 403 if missing permission | `POST /v1/users/{id}/ban`, `POST /v1/creatures/species` |

## Auth Module Structure

```
src/modules/auth/
├── __init__.py
├── models.py                    # User, Role, Permission, UserRole, RolePermission
├── dto.py                       # TonProofRequest, TelegramAuthRequest, TokenResponse, etc.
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

**AuthService**:
- Orchestrates login flow: verify credentials -> find/create user -> check ban -> issue tokens
- User lookup by public_key (TON) or telegram_id (Telegram)
- Auto-create user on first auth (BR-AUTH-010)
- Auto-assign "player" role to new users (BR-AUTH-016)
- Ban validation: check is_banned + banned_until (BR-AUTH-013, BR-AUTH-014)

**JWTService**:
- Create access/refresh token pairs
- Validate and decode tokens
- Manage cookie setting/clearing
- Token extraction from cookie (priority) or Authorization header (BR-AUTH-008)

**TonProofService**:
- Parse TON Connect proof payload
- Verify Ed25519 signature against message format (BR-AUTH-004)
- Validate state_init for first-time connections (BR-AUTH-002)
- Check proof TTL expiration (BR-AUTH-003)
- Track wallet addresses in JSONB array (BR-AUTH-005)

**TelegramAuthService**:
- Validate HMAC-SHA256 hash: `HMAC(data_check_string, SHA256(bot_token))` (BR-AUTH-011)
- Check auth data TTL (default 300s) (BR-AUTH-012)
- Extract telegram_id for user lookup

**RBACService**:
- Role and permission CRUD
- Assign/revoke roles to users
- Resolve permissions from user's roles (for JWT claims)
- Default roles seeding (player, moderator, admin)

## Ban System

| State | is_banned | banned_until | Effect |
|-------|-----------|--------------|--------|
| Not banned | False | null | Normal access |
| Temporary ban | True | future DateTime | Blocked until banned_until |
| Permanent ban | True | null | Blocked indefinitely |
| Expired temp ban | True | past DateTime | Auto-allowed (BR-AUTH-014) |

Ban check runs during token validation. Banned users receive 403 with `ban_reason` and `banned_until` in the response.

## Configuration

```env
# JWT
JWT__SECRET=your-secret-key
JWT__ALGORITHM=HS256
JWT__ACCESS_TOKEN_TTL_MINUTES=30
JWT__REFRESH_TOKEN_TTL_DAYS=7

# TON
TON__NETWORK=mainnet
TON__ALLOWED_DOMAINS=["tokemons.io"]
TON__PROOF_TTL_SECONDS=300

# Telegram
TELEGRAM__BOT_TOKEN=123456:ABC-DEF
TELEGRAM__AUTH_TTL_SECONDS=300
```
