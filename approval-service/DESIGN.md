# DESIGN.md

## Data model

Two tables.

**approval_requests**

| Column | Type | Notes |
|---|---|---|
| id | String(36) | UUID, PK |
| workspace_id | String(255) | All queries filter by this |
| source_type | Enum | publication / scenario / edit / external |
| source_id | String(255) | External reference, opaque |
| title | String(512) | |
| description | Text | Nullable |
| status | Enum | pending → approved / rejected / cancelled |
| reviewer_user_ids | JSON | List of external user IDs |
| idempotency_key | String(255) | Client-supplied, nullable. Unique per workspace. Not returned to clients |
| created_by | String(255) | User ID from auth token |
| created_at | DateTime | UTC |
| updated_at | DateTime | UTC, updated on each state change |

**audit_events**

| Column | Type | Notes |
|---|---|---|
| id | String(36) | UUID, PK |
| request_id | String(36) | FK → approval_requests |
| workspace_id | String(255) | Denormalized for fast workspace-scoped audit queries |
| actor_user_id | String(255) | Who performed the action |
| action | Enum | created / approved / rejected / cancelled |
| comment | Text | Nullable. Used on approve |
| reason | Text | Nullable. Used on reject / cancel |
| created_at | DateTime | UTC, immutable |

Audit events are append-only. No row is ever updated or deleted.

## Service boundaries

The service owns the approval lifecycle only. `sourceId`, `reviewerUserIds`, and `workspaceId` are external identifiers — the service stores them as strings and never resolves them. Neighboring services (publications, users, workspaces) are called only when this service emits events that those services might consume.

## Idempotency

Clients supply an optional `Idempotency-Key` header on creation requests. The key is stored alongside the request with a unique constraint on `(workspace_id, idempotency_key)`.

On a duplicate key:
- A pre-commit lookup returns the existing record (200 OK).
- If two concurrent requests race past the lookup, the constraint violation is caught, the transaction is rolled back, and the loser re-reads and returns the winner (200 OK).

No separate idempotency cache table is needed because the request itself is the canonical record.

Decision endpoints (approve/reject/cancel) are naturally idempotent with respect to the terminal-state guard: a second identical call returns 409, not a new state.

## State machine

```
         approve
pending ─────────► approved  (terminal)
   │
   │ reject
   └──────────────► rejected  (terminal)
   │
   │ cancel
   └──────────────► cancelled (terminal)
```

Any attempt to transition from a terminal state returns HTTP 409. The check runs inside the same DB transaction as the state update, so concurrent decisions see a consistent state (last writer wins with a 409 on the others, given row-level locking on PostgreSQL; SQLite uses WAL and achieves the same effect serialization).

## Events and integration

Every state change publishes a `DomainEvent` through `app/events.py`. The interface is:

```python
class EventPublisher(ABC):
    def publish(self, event: DomainEvent) -> None: ...
```

The default implementation (`LoggingEventPublisher`) writes structured JSON to the application log. To integrate with Kafka or RabbitMQ, implement `EventPublisher` and call `events.set_publisher(...)` at startup — no other code changes required.

Event payload fields: `eventId`, `eventType`, `occurredAt`, `workspaceId`, `requestId`, `actorUserId`, `sourceType`, `sourceId`, `status`. No secrets, emails, tokens, storage keys, or raw provider payloads are included.

Event types:
- `approval_request.created`
- `approval_request.approved`
- `approval_request.rejected`
- `approval_request.cancelled`

## Auth design

The auth stub decodes a base64 JSON token without signature verification. The token carries `workspace_id`, `user_id`, and `actions`. Every endpoint checks two things:

1. Token `workspace_id` matches the path `workspace_id` — prevents cross-workspace access.
2. The required action is in `actions` — enforces least-privilege per call.

To move to production: replace `app/auth.py::get_auth_context` with a JWKS-based JWT validator. The `AuthContext` shape stays the same; no other code changes required.

## Known trade-offs

**SQLite in tests, PostgreSQL in production.** SQLite's locking model differs from PostgreSQL's row-level locking. The idempotency race condition is handled correctly for both, but load testing should be done against PostgreSQL.

**Synchronous SQLAlchemy.** The service uses sync I/O with thread-pool concurrency (uvicorn default). Switching to `asyncpg` + `sqlalchemy[asyncio]` would improve throughput under high concurrency but adds complexity that isn't justified at this stage.

**No pagination cursor.** The list endpoint uses offset pagination. For large workspaces with frequent inserts, keyset pagination (by `created_at, id`) would be more stable. Offset is simpler and sufficient for the current scope.

**Audit events are write-only.** There is no API to query the audit log directly. It's accessible via the `auditEvents` field on a single request. A dedicated audit endpoint would be the next addition.

**Events are fire-and-forget.** The logging publisher doesn't guarantee delivery. A production integration would use transactional outbox or at-least-once delivery via a message broker.
