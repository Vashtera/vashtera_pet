# CLAUDE.md

# Rules for every session
- Talk to me in English only.
- NEVER open, read, print, create, edit, copy or commit any .env file or secret. Never create .env.example. Variable NAMES only, from backend/app/core/config.py.
- No hardcoded credentials, tokens or secrets anywhere.
- No git commit/push/branch operations. I do that myself.
- No destructive actions (rm -rf outside your own build artifacts, docker system prune, DROP ... CASCADE, volume deletion) without asking.
- The project is deployed (https://vashtera.digital). NEVER use `docker compose down -v`. NEVER run commands against the production server.
- Do not change money logic, the exclusion constraint, auth/roles logic, or existing test assertions without my OK. Roles/permissions are written by me; do not implement them.
- Small diffs, no drive-by refactors. Ask instead of guessing.
- English docstrings/comments. TypeScript strict.
- Backend tests, ruff and CI must stay green; report real results.
- Token discipline: pipe command output through head/tail/grep, never cat large files or dump the OpenAPI schema (extract needed paths with jq), don't re-read files already in context, keep messages short.

## Project

Booking platform for renting premises with fictional money. FastAPI backend (`backend/app/`, async SQLAlchemy, PostgreSQL, Redis, APScheduler, S3) and React + TypeScript frontend (`frontend/`). `src/vashtera/` is an empty placeholder.

Read [README.md](README.md) for features, roles, environment variables, API, seed script and deployment, and [docs/rate_limiting.md](docs/rate_limiting.md) (Russian) before touching rate limits, nginx or proxy headers.

## Commands

`uv` for Python (>=3.12, Docker image 3.14).

```bash
uv sync
uv run ruff check                                   # repo root
cd backend/app && uv run pytest -v                  # must run from backend/app
cd backend/app && uv run uvicorn main:app --reload

docker compose --env-file backend/app/.env up --build    # full local stack

uv run alembic revision --autogenerate -m "message"      # repo root
uv run alembic upgrade head

cd frontend && npm run lint && npm run typecheck && npm test && npm run build
cd frontend && npm run gen:api                      # after API changes; backend must be running
```

Tests need PostgreSQL (`TEST_DATABASE_URL`) and Redis. CI (`.github/workflows/ci.yaml`) runs backend lint and tests, frontend checks and both Docker builds. It uses `uv sync --frozen`, so keep `uv.lock` in sync.

## Conventions

- **Flat imports:** `from database import get_db`, never `backend.app...`. The path is `backend/app`.
- **Layers:** `routers/` → `services/` → `repositories/` → `models/`; schemas in `schemas/*_scheme.py`.
- Services raise `HTTPException` and own multi-step transactions. `get_db` does not commit; some repos (users, premises) commit themselves.
- Auth lives in `auth.py` (header token first, then cookie). `core/security.py` has an older, second `oauth2_scheme`.
- `main.py` mounts only the premises, users and bookings routers.
- Ids are UUID4. Money is `Decimal` / `Numeric`, never float.
- Redis is never needed for correctness: errors are logged and the feature degrades.

## Core domain rules

- Booking: `pending` → `confirmed` → `completed`, or `cancelled` / `expired`. Payment: `frozen` → `released` or `refunded`.
- `POST /api/bookings` only holds the dates. `pay` checks expiry itself in a conditional UPDATE and never relies on a job. Keep state changes conditional and idempotent.
- Only `available` premises appear in search and can be booked.
- Double booking is blocked by the exclusion constraint `bookings_premise_id_during_excl` (needs `btree_gist`). Alembic autogenerate does not see it: change it by hand. `INACTIVE_STATUSES` in `bookings_repo.py` mirrors its rule.
- Scheduler (`services/scheduler_service.py`, `Asia/Aqtobe`): finished bookings are completed daily at 15:00; stale holds expire every minute.

## Tests

- `tests/conftest.py` sets test env vars before importing `main`, builds the schema with `create_all` (not Alembic) and truncates tables after each test.
- Async tests use `@pytest.mark.anyio`. `client` shares one session; use `concurrent_client` for race tests.
- S3 is always a fake; Redis uses DB 15 (or `TEST_REDIS_URL`) and is flushed after each test.
