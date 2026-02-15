# ADR-013: Pagination Bounds

**Status**: Proposed
**Date**: 2026-02-14

## Context

The current `BaseRepository.get_paginated()` accepts `limit: int = 20` and `offset: int = 0` without any upper bound validation. A client can request `?limit=1000000` and force the server to:

1. Load a massive result set into memory
2. Transfer a huge JSON response over the network
3. Hold a database connection for an extended period

This is both a performance risk and a potential denial-of-service vector.

## Decision

Enforce `MAX_PAGE_SIZE = 100` at the API layer using FastAPI's `Query()` validation:

```python
from fastapi import Query

MAX_PAGE_SIZE: int = 100

@router.get("/")
async def list_items(
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[ItemReadDTO]:
    ...
```

Additionally, add a `MAX_PAGE_SIZE` constant to configuration:

```python
class PaginationSettings(BaseModel):
    default_page_size: int = 20
    max_page_size: int = 100
```

The repository layer does not enforce this — validation happens at the boundary (router). This follows the principle of validating at system boundaries.

## Consequences

### Positive

- Prevents memory exhaustion from unbounded queries
- Automatic 422 response for out-of-range values (FastAPI validation)
- Consistent behavior across all list endpoints
- Configurable via `PAGINATION__MAX_PAGE_SIZE` env var

### Negative

- Clients that need more than 100 items must paginate (this is intentional)
- Breaking change for any existing client sending `limit > 100` (no clients exist yet)

## Alternatives Considered

### Alternative A: Enforce at repository level

Add `limit = min(limit, MAX_PAGE_SIZE)` inside `get_paginated()`.

Why rejected: silently clamping the value hides the mistake from the client. Returning a 422 error is more explicit and follows REST conventions.

### Alternative B: No limit, rely on database timeouts

Set a `statement_timeout` on the database connection.

Why rejected: does not prevent memory usage on the application side. The timeout would kill the query but the client would get a 500 error instead of a clear validation message.

### Alternative C: Cursor-based pagination

Replace offset pagination with cursor-based (keyset) pagination for better performance on deep pages.

Why rejected for now: offset pagination is simpler to implement and sufficient for the current data volumes. Cursor-based pagination can be added later for high-volume endpoints (e.g., auction listings) without changing the overall pattern.
