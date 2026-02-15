# ADR-008: Cookie-Based JWT

**Status**: Accepted
**Date**: 2026-02-14

## Context

JWT tokens must be transmitted between client and server on every authenticated request. Two standard approaches exist:

1. **HTTP-only cookies**: browser automatically sends cookies with every request
2. **Authorization header**: client manually attaches `Bearer <token>` to each request

The application serves browser-based clients (primary) and non-browser clients (API tools, mobile apps).

## Decision

Use **HTTP-only cookies** as the primary JWT transport, with **Authorization header** as a fallback. Cookie takes priority when both are present.

### Cookie Configuration

| Attribute | Value | Rationale |
|-----------|-------|-----------|
| `HttpOnly` | `true` | Prevent XSS token theft — JavaScript cannot access |
| `Secure` | `true` (production) | HTTPS-only transmission |
| `SameSite` | `Lax` | CSRF protection for mutations while allowing navigation |
| `Path` | `/` | Available for all endpoints |
| `Max-Age` | Token TTL | Auto-expire with token |

### Token Resolution Order

```python
def extract_token(request: Request) -> str | None:
    # 1. Cookie (priority)
    if token := request.cookies.get("access_token"):
        return token
    # 2. Authorization header (fallback)
    if auth := request.headers.get("Authorization"):
        if auth.startswith("Bearer "):
            return auth[7:]
    return None
```

### WebSocket Auth

WebSocket connections cannot send cookies during the handshake in all browsers. JWT is passed as a query parameter:

```
ws://host/v1/ws/game?token=<access_token>
```

## Consequences

### Positive

- **XSS protection**: JavaScript cannot access HTTP-only cookies (unlike localStorage tokens)
- **Automatic transmission**: browser sends cookies with every request (no client-side auth logic)
- **SameSite=Lax**: provides CSRF protection for state-changing requests
- **Non-browser support**: Authorization header fallback covers API tools and mobile apps

### Negative

- **Cookie size**: JWT with permissions may grow large (mitigated by short permission slugs)
- **CORS complexity**: `allow_credentials=true` required for cross-origin cookie transmission
- **WebSocket query param**: token in URL may appear in server logs (mitigated by not logging query params)

## Alternatives Considered

### Alternative A: Header-only (Bearer token)

Store JWT in localStorage, send via Authorization header on every request.

Why rejected: localStorage is accessible to JavaScript, making tokens vulnerable to XSS attacks. Any third-party script or DOM injection can read and exfiltrate the token.

### Alternative B: Cookie-only (no header fallback)

Require cookies for all clients.

Why rejected: non-browser clients (API testing tools, mobile apps, CLI scripts) have poor cookie support. The header fallback costs nothing to implement.

### Alternative C: Token in request body

Send JWT as a field in the request body.

Why rejected: doesn't work for GET requests, violates REST conventions, and requires custom client logic for every request.
