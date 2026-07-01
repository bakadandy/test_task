# approval-service

Backend service for content approval workflows. Accepts approval requests, tracks state transitions, and emits domain events.

## Quick start (SQLite, no Docker)

```bash
cd approval-service
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows
.venv\Scripts\activate

pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Service is available at http://localhost:8000. Docs at http://localhost:8000/docs.

## Quick start (Docker Compose, PostgreSQL)

```bash
cd approval-service
docker compose up --build
```

Service is available at http://localhost:8000.

## Running tests

```bash
pip install -r requirements.txt
pytest -v
```

With coverage:

```bash
pytest --cov=app --cov-report=term-missing
```

Tests use an in-memory SQLite database and reset between each test case.

## Auth

The service uses a stub authenticator for local development. Production should swap `app/auth.py` for a real JWT/JWKS validator.

**Token format:** `Authorization: Bearer <base64(JSON)>`

JSON payload:
```json
{
  "workspace_id": "ws_1",
  "user_id": "usr_1",
  "actions": ["approval:read", "approval:create", "approval:decide", "approval:cancel"]
}
```

Generate a token:
```python
import base64, json
payload = {"workspace_id": "ws_1", "user_id": "usr_1", "actions": ["approval:read", "approval:create", "approval:decide", "approval:cancel"]}
token = base64.b64encode(json.dumps(payload).encode()).decode()
print(token)
```

Use it:
```
Authorization: Bearer eyJ3b3Jrc3BhY2VfaWQiOiAid3NfMSIsICJ1c2VyX2lkIjogInVzcl8xIiwgImFjdGlvbnMiOiBbImFwcHJvdmFsOnJlYWQiLCAiYXBwcm92YWw6Y3JlYXRlIiwgImFwcHJvdmFsOmRlY2lkZSIsICJhcHByb3ZhbDpjYW5jZWwiXX0=
```

**Actions:**

| Action | Grants |
|---|---|
| `approval:read` | GET requests (list, single) |
| `approval:create` | POST create |
| `approval:decide` | approve / reject |
| `approval:cancel` | cancel |

The token's `workspace_id` must match the `{workspace_id}` path parameter — mismatches return 403.

## API examples

**Create a request:**
```bash
curl -X POST http://localhost:8000/api/v1/workspaces/ws_1/approval-requests \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: client-generated-uuid" \
  -d '{
    "sourceType": "publication",
    "sourceId": "pub_123",
    "title": "Instagram reel draft",
    "description": "Needs final approval",
    "reviewerUserIds": ["usr_1", "usr_2"]
  }'
```

**Approve:**
```bash
curl -X POST http://localhost:8000/api/v1/workspaces/ws_1/approval-requests/<id>/approve \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"comment": "Looks good"}'
```

**Reject:**
```bash
curl -X POST http://localhost:8000/api/v1/workspaces/ws_1/approval-requests/<id>/reject \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"reason": "Brand tone is wrong"}'
```

**Cancel:**
```bash
curl -X POST http://localhost:8000/api/v1/workspaces/ws_1/approval-requests/<id>/cancel \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"reason": "Draft was removed"}'
```

## Migrations

```bash
# Apply all migrations
alembic upgrade head

# Rollback one step
alembic downgrade -1

# Create a new migration after model changes
alembic revision --autogenerate -m "describe the change"
```

When using Docker Compose, migrations run automatically on container start.
