# ADR-009: Permissions in JWT Claims

**Status**: Accepted
**Date**: 2026-02-14

## Context

RBAC permissions must be checked on every authenticated request. The `require_permission()` guard runs in route handlers to verify the user has the required permission slug (e.g., `"users.ban"`, `"species.create"`).

Two approaches for resolving permissions at request time:

1. **JWT claims**: resolve permissions from roles at token issuance, cache permission slugs in the access token
2. **DB lookup**: query `user_roles` + `role_permissions` tables on every request

## Decision

Resolve permissions from roles at **token issuance time** and cache permission slugs in the access token JWT claims.

### Access Token Claims

```json
{
  "sub": "user-uuid",
  "permissions": ["users.list", "species.create", "characters.manage"],
  "exp": 1700000000,
  "iat": 1699998200,
  "type": "access"
}
```

### Staleness Mitigation

Permission changes don't take effect immediately — only after the current access token expires. Mitigations:

| Concern | Mitigation |
|---------|------------|
| Short staleness window | Access token TTL is 30 minutes |
| Permission upgrades | User gets new permissions on next token refresh |
| Permission revocations | 30-minute maximum delay (acceptable for rare admin operations) |
| Critical actions (ban) | Ban check queries the `users` table directly, bypasses JWT claims |
| Token refresh | Refresh endpoint re-resolves permissions from current roles |

## Consequences

### Positive

- **Zero DB queries** for permission checks on most requests
- **Constant-time lookups**: O(1) set membership check in Python
- **Reduced DB load**: no JOIN across 3 tables (users → user_roles → role_permissions) per request
- **Offline validation**: permission checks work without DB availability (JWT is self-contained)

### Negative

- **Stale permissions**: changes take effect only after token expires/refreshes (30-min window)
- **Token size growth**: each permission slug adds ~15-20 bytes (manageable with short slugs)
- **Cannot revoke instantly**: unlike DB lookup, where a permission change is immediate

## Alternatives Considered

### Alternative A: DB lookup per request

Query `user_roles` + `role_permissions` on every authenticated request.

Why rejected:
- 2-3 JOINs per request adds significant DB load at scale
- Latency increase on every request (even cached, it's an extra query)
- Most requests don't need permission checks (only admin/moderation endpoints)
- Permissions change rarely (admin operations), so staleness is acceptable

### Alternative B: Redis-cached permissions

Store permissions in Redis, keyed by user_id. Invalidate on permission change.

Why rejected: adds Redis as a dependency for a problem that JWT claims solve natively. Redis cache invalidation logic adds complexity. The 30-minute staleness window from JWT claims is acceptable.

### Alternative C: Short-lived tokens (5 minutes) to reduce staleness

Reduce access token TTL to minimize the window of stale permissions.

Why rejected: increases token refresh frequency, adding load and latency. 30 minutes is the right balance between freshness and efficiency.
