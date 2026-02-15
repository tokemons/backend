# ADR-014: JSONB Condition Semantics

**Status**: Proposed
**Date**: 2026-02-14

## Context

Multiple tables use JSONB columns to store conditions that determine access, eligibility, or trigger logic:

- `maps.access_conditions` — map entry requirements
- `map_portals.conditions` — portal traversal requirements
- `dialogue_nodes.condition` — dialogue node visibility
- `quest_templates.prerequisites` — quest availability
- `quest_steps.trigger_conditions` — quest step completion criteria
- `quest_templates.auto_start_trigger` — auto-start conditions

The behavior when these JSONB fields contain `null`, `{}` (empty object), or `[]` (empty array) is **not formally defined**. Different interpretations lead to different game behavior:

| Value | Interpretation A | Interpretation B |
|-------|-----------------|-----------------|
| `null` | No condition (always passes) | Error / undefined |
| `{}` | No condition (always passes) | Error / empty conditions |
| `[]` | No conditions (always passes) | No conditions match (always fails) |

Without a clear convention, each module may implement its own interpretation, leading to inconsistent behavior.

## Decision

Establish a universal convention for JSONB condition evaluation:

| Value | Meaning | Evaluation |
|-------|---------|------------|
| `null` | No condition defined | **Always passes** |
| `{}` | Empty condition set | **Always passes** |
| `[]` | Empty condition list | **Always passes** |
| `{"key": "value"}` | Concrete condition | Evaluate against context |

**Rule**: absence of conditions means unrestricted access. A condition must be explicitly defined to restrict access.

### Implementation Pattern

```python
def evaluate_conditions(conditions: dict | list | None, context: dict) -> bool:
    """Evaluate JSONB conditions against a context.

    null, {}, and [] all mean 'no conditions' and always pass.
    """
    if conditions is None:
        return True
    if isinstance(conditions, dict) and not conditions:
        return True
    if isinstance(conditions, list) and not conditions:
        return True

    # Evaluate concrete conditions...
    return _evaluate(conditions, context)
```

### Documentation Requirements

Each JSONB condition column must document:
1. The supported condition keys and their types
2. Whether conditions are AND-ed or OR-ed
3. Example values for common use cases

## Consequences

### Positive

- Consistent behavior across all modules
- `null`/`{}` as "unrestricted" is intuitive and safe
- New maps, portals, and quests are accessible by default until conditions are added
- Simple code: `if not conditions: return True`

### Negative

- Cannot distinguish between "no conditions defined yet" and "intentionally unrestricted"
- Changing semantics later would require auditing all existing JSONB data
- Application-layer validation only (no database constraint for JSONB structure)

## Alternatives Considered

### Alternative A: Strict schema — reject null and empty

Require every JSONB condition field to contain valid conditions. Use a separate boolean column (`has_conditions`) to indicate whether conditions apply.

Why rejected: doubles the number of fields, adds complexity to every query, and makes creating new records more verbose. Most entities start without conditions.

### Alternative B: null = unrestricted, {} = always fails

Distinguish between "not set" (null) and "set but empty" (empty object means "no valid conditions, so deny").

Why rejected: subtle distinction that is easy to get wrong. A game designer adding a new map would need to know that `{}` blocks access — unintuitive and error-prone.

See also: [ADR-006](006-jsonb-vs-normalized.md) for the JSONB vs normalized decision.
