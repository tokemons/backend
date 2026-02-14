# Authentication & Users

## Overview

Multi-method authentication supporting TON wallet (Ed25519 + TON Proof) and Telegram Login. Users are identified by a UUID. The authentication flow depends on method: TON wallet uses two-step connect + proof verification; Telegram Login uses Telegram's auth widget with HMAC validation. Both methods issue JWT token pairs. User records are auto-created on first successful authentication. Access control uses a role-based system (RBAC) with roles and permissions. Users can be temporarily or permanently banned.

## Domain Entities

### User
**Table**: `users`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique user identifier |
| public_key | String(64) | UNIQUE, nullable, indexed | Ed25519 public key in hex format (TON auth) |
| telegram_id | BigInteger | UNIQUE, nullable, indexed | Telegram user ID (Telegram auth) |
| wallet_addresses | JSONB | default=[] | List of linked TON wallet addresses |
| username | String(50) | nullable | Optional display username |
| is_banned | Boolean | default=False | Whether the user is currently banned |
| banned_until | DateTime | nullable | Ban expiration (null = permanent ban when is_banned=True) |
| ban_reason | String(500) | nullable | Reason for the ban |
| created_at | DateTime | NOT NULL | Record creation timestamp |
| updated_at | DateTime | NOT NULL | Last update timestamp |

### Role
**Table**: `roles`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique role identifier |
| slug | String(50) | UNIQUE, indexed | Role identifier (e.g., "admin", "moderator", "player") |
| name | String(100) | NOT NULL | Display name |
| description | Text | nullable | Role description |
| created_at | DateTime | NOT NULL | Record creation timestamp |

### Permission
**Table**: `permissions`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique permission identifier |
| slug | String(100) | UNIQUE, indexed | Permission identifier (e.g., "users.ban", "species.create") |
| name | String(100) | NOT NULL | Display name |
| description | Text | nullable | Permission description |

### RolePermission
**Table**: `role_permissions`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| role_id | UUID | FK(roles.id) CASCADE | Role reference |
| permission_id | UUID | FK(permissions.id) CASCADE | Permission reference |

**Constraints**: UNIQUE(role_id, permission_id)

### UserRole
**Table**: `user_roles`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| user_id | UUID | FK(users.id) CASCADE | User reference |
| role_id | UUID | FK(roles.id) CASCADE | Role reference |
| granted_at | DateTime | NOT NULL | When the role was assigned |

**Constraints**: UNIQUE(user_id, role_id)

### Default Roles

| Slug | Description |
|------|-------------|
| player | Default role for all users, basic game access |
| moderator | Can ban/unban users, manage chat |
| admin | Full system access, all permissions |

## Business Rules

| ID | Rule |
|----|------|
| BR-AUTH-001 | Users can authenticate via TON wallet (Ed25519 public key) or Telegram Login |
| BR-AUTH-002 | TON proof verification requires state_init for first-time wallet connections |
| BR-AUTH-003 | Proof payload has configurable TTL expiration |
| BR-AUTH-004 | Signature verified using Ed25519 against TON Connect message format |
| BR-AUTH-005 | Multiple wallet addresses can be linked to one user (tracked in JSONB array) |
| BR-AUTH-006 | JWT tokens use user UUID as primary identifier (sub claim) |
| BR-AUTH-007 | Access + refresh token pair issued per session |
| BR-AUTH-008 | Tokens extracted from cookies (access_token) or Authorization: Bearer header, cookie takes priority |
| BR-AUTH-009 | Access control checked via user roles and permissions; raises 403 ForbiddenError if permission missing |
| BR-AUTH-010 | User record auto-created on first successful authentication |
| BR-AUTH-011 | Telegram Login validated via HMAC-SHA256 with bot token as secret key |
| BR-AUTH-012 | Telegram auth data has configurable TTL (default 300 seconds) |
| BR-AUTH-013 | Banned users cannot authenticate; returns 403 with ban reason and expiration |
| BR-AUTH-014 | Temporary bans auto-expire when banned_until is in the past |
| BR-AUTH-015 | Permanent ban: is_banned=True, banned_until=null |
| BR-AUTH-016 | New users automatically receive the "player" role |

## User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-AUTH-001 | As a player, I want to connect my TON wallet so that I can authenticate | Wallet connects, proof payload sent to server |
| US-AUTH-002 | As a player, I want to receive JWT tokens after proof verification so I can access protected endpoints | Access + refresh tokens returned in cookies |
| US-AUTH-003 | As a player, I want my session to persist across page loads via cookies | Cookie-based token storage with configurable TTL |
| US-AUTH-004 | As a player, I want to link multiple wallet addresses so I can switch wallets | wallet_addresses JSONB array updated on each new wallet connection |
| US-AUTH-005 | As a player, I want to log in via Telegram so that I can play without a crypto wallet | Telegram auth widget data validated, JWT tokens issued |
| US-AUTH-006 | As an admin, I want to assign roles to users so that I can delegate moderation | Roles assigned/revoked via admin endpoints |
| US-AUTH-007 | As an admin, I want to ban users temporarily or permanently so that I can enforce rules | Ban applied with reason and optional expiration; user cannot authenticate while banned |
| US-AUTH-008 | As a moderator, I want to restrict certain actions based on permissions | 403 ForbiddenError raised if user lacks required permission |

## API Endpoints

| Method | Path | Auth | Description | Request | Response |
|--------|------|------|-------------|---------|----------|
| POST | `/v1/auth/ton-proof` | None | Verify TON proof and issue JWT tokens | TonProofRequest | TokenResponse |
| POST | `/v1/auth/telegram` | None | Verify Telegram Login and issue JWT tokens | TelegramAuthRequest | TokenResponse |
| POST | `/v1/auth/refresh` | Refresh token | Refresh the access token using a valid refresh token | Refresh token cookie | TokenResponse |
| POST | `/v1/auth/logout` | Required | Clear authentication cookies and invalidate session | - | 200 OK |
| GET | `/v1/auth/me` | Required | Get current authenticated user info | - | UserReadDTO |
| GET | `/v1/users` | Permission: users.list | List all users with pagination | limit, offset query params | PaginatedResponse[UserReadDTO] |
| GET | `/v1/users/{id}` | Permission: users.read | Get a specific user by UUID | - | UserReadDTO |
| POST | `/v1/users/{id}/ban` | Permission: users.ban | Ban a user (temporary or permanent) | BanRequestDTO | UserReadDTO |
| POST | `/v1/users/{id}/unban` | Permission: users.ban | Unban a user | - | UserReadDTO |
| GET | `/v1/roles` | Permission: roles.list | List all roles | - | list[RoleReadDTO] |
| POST | `/v1/users/{id}/roles` | Permission: roles.assign | Assign a role to a user | RoleAssignDTO | UserReadDTO |
| DELETE | `/v1/users/{id}/roles/{role_id}` | Permission: roles.assign | Revoke a role from a user | - | UserReadDTO |

## Dependencies

- Depends on: none (foundational module)
- Required by: core-02-characters, and all modules with protected endpoints

## Implementation Hints

- Services: `TonProofService`, `TelegramAuthService`, `JWTService`, `AuthService`, `RBACService`
- Configuration: `JWT__*` env vars (secret, algorithm, access/refresh TTL), `TON__*` env vars (network, allowed domains), `TELEGRAM__*` env vars (bot_token, auth_ttl)
- Authentication dependencies: `CurrentUser` (required auth), `OptionalUser` (optional auth)
- Permission guard: `require_permission(user, "permission.slug")`
- Role-based checks: permissions are resolved from user's roles at authentication time and cached in JWT claims
- Telegram Login: validates `hash` field using HMAC-SHA256(data_check_string, SHA256(bot_token))
