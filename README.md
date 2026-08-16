# messaging-service

1:1 чат trainer-client для Fitboddy.

## Stack

- FastAPI + Pydantic
- SQLAlchemy + Alembic
- Poetry
- Postgres (prod) / SQLite (local tests)
- Redis pub/sub (optional; in-memory fallback)

## API

- `GET /health`
- `GET /ready`
- `GET /api/v1/messages/conversations`
- `POST /api/v1/messages/conversations`
- `GET /api/v1/messages/conversations/{conversation_id}/messages`
- `POST /api/v1/messages/conversations/{conversation_id}/messages`
- `POST /api/v1/messages/conversations/{conversation_id}/read`
- `GET /api/v1/messages/unread-count`
- `GET /api/v1/messages/ws`

## Environment

- `DATABASE_URL`
- `AUTH_SERVICE_URL`
- `TENANT_SERVICE_URL`
- `INTERNAL_SERVICE_TOKEN`
- `REDIS_URL` (optional)
- `HTTP_TIMEOUT_SECONDS`
- `RATE_LIMIT_PER_MINUTE`
- `ALEMBIC_INI_PATH`

## Local run

```bash
poetry install
poetry run uvicorn --app-dir lib presentation.http.main:app --reload --port 8000
```

## Migrations

```bash
poetry run alembic upgrade head
```

## Tests

```bash
poetry run pytest tests/unit -q
```
