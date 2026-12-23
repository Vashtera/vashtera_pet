# CLAUDE.md

# Rules for every session
- Talk to me in English only.
- NEVER open, read, print, create, copy or commit any .env file or secret. Never create .env.example. Variable NAMES only, from backend/app/core/config.py.
- No hardcoded credentials, tokens or secrets anywhere.
- No git commit/push/branch operations. I do that myself.
- No destructive actions (rm -rf outside your own build artifacts, docker system prune, DROP ... CASCADE, volume deletion) without asking.
- Do not change money logic, the exclusion constraint, auth/roles logic, or existing test assertions without my OK. Roles/permissions are written by me; do not implement them.
- Small diffs, no drive-by refactors. Ask instead of guessing.
- English docstrings/comments. TypeScript strict.
- Backend tests, ruff and CI must stay green; report real results.
- Token discipline: pipe command output through head/tail/grep, never cat large files or dump the OpenAPI schema (extract needed paths with jq), don't re-read files already in context, keep messages short.

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Vashtera is a FastAPI backend for renting premises: users list premises, other users book them for a date range, and money moves between user balances through an escrow-like payment record. It is async throughout: SQLAlchemy 2.0 async with psycopg, PostgreSQL, Redis, and APScheduler. The backend code is in `backend/app/`. `frontend/` is a working React + TypeScript app (Vite, React Router, TanStack Query) with API types generated from the OpenAPI schema (`npm run gen:api`). `src/vashtera/` is an empty placeholder.

## Commands

The project uses `uv` for dependencies. Python is >=3.12, and the Docker image uses 3.14.

```bash
uv sync                                   # install deps (incl. dev group: ruff)
uv run ruff check                         # lint (run from repo root; CI runs this)

# Tests: must run from backend/app (pytest.ini sets pythonpath=. there)
cd backend/app && uv run pytest -v
cd backend/app && uv run pytest tests/test_bookings.py::test_cancel_before_arrival_refunds_renter -v

# Run the API locally (modules import each other flat, so cwd/PYTHONPATH must be backend/app)
cd backend/app && uv run uvicorn main:app --reload

# Full stack (backend + postgres + redis); reads backend/app/.env
docker compose up --build

# Migrations: run from repo root; alembic.ini prepends backend/app to sys.path
uv run alembic revision --autogenerate -m "message"
uv run alembic upgrade head
```

Configuration comes from `backend/app/.env` (template: `backend/.env.example`) through pydantic-settings in `core/config.py`. You must set `DATABASE_URL`, `REDIS_URL` and `SECRET_KEY`. Tests also need `TEST_DATABASE_URL`, a real PostgreSQL URL. The test fixtures create that database if it is missing and enable the `btree_gist` extension.

## Architecture

**Flat imports.** Code in `backend/app` imports its modules as top-level packages, for example `from database import get_db` and `from services.bookings_service import ...`, never `backend.app....`. This is why every entry point sets the path to `backend/app`: pytest.ini, the Dockerfile's `PYTHONPATH`, and alembic.ini's `prepend_sys_path`. Ruff ignores `F821` and `N999` under `backend/app/**`.

**Layering.** `routers/` → `services/` → `repositories/` → `models/`. Pydantic schemas live in `schemas/` (files are named `*_scheme.py`).
- Routers build services through small `Depends` factories (for example, `get_booking_service(session=Depends(get_db))`) and take the user from `auth.CurrentUser` or `auth.OptionalCurrentUser`.
- Services raise `HTTPException` directly and own the transaction for multi-step flows. `BookingService` uses one session across the booking, payment, premise and user repos, then commits or rolls back once. Some simpler repos, such as users and premises, commit on their own.
- `get_db` yields a session without committing. Whoever writes must commit explicitly.
- `main.py` mounts only the premises, users and bookings routers. The disputes and payments routers exist but are not included.
- Auth issues JWTs from `POST /api/users/auth/sign-in`, an OAuth2 password form where `username` is the email. The token is returned in the body and also set as an httpOnly `access_token` cookie; `auth.get_current_user_optional` reads the `Authorization` header first, then the cookie. Use `auth.py` for auth; `core/security.py` holds a second, older `oauth2_scheme`.
- All ids are UUID4 (`default=uuid.uuid4`). The JWT `sub` is the user UUID as a string.

**Booking/payment lifecycle (the core domain logic):**
- Booking status: `pending` → `confirmed` → `completed`, or `cancelled` / `expired`. Payment status: `frozen` → `released` (paid to the landlord, minus `COMMISSION_RATE`) or `refunded`.
- Booking is two steps. `POST /api/bookings` creates a `pending` hold: no money moves, `total_price` is calculated on the server and stored, `expires_at = now() + booking_hold_minutes` uses the DB clock. Before inserting, it locks the renter row (`FOR UPDATE`) to enforce `max_active_holds` and expires stale holds of that premise. `POST /api/bookings/{id}/pay` does, in one transaction: a conditional UPDATE (`renter_id = me AND status = 'pending' AND expires_at > now()`) to `confirmed`, the balance deduction, the `frozen` payment, and setting `payment_id`. Pay never relies on the background job for expiry.
- Double booking is prevented by the PostgreSQL exclusion constraint `bookings_premise_id_during_excl` on `(premise_id =, during &&)` over a `DATERANGE`, which ignores completed, cancelled and expired bookings (`INACTIVE_STATUSES` in `bookings_repo.py` is the same rule, used by search availability). A violation surfaces as `IntegrityError` with sqlstate `23P01`, a deadlock as `OperationalError` `40P01`; both become 409. Alembic autogenerate does not see exclusion constraints: change them by hand, and keep `btree_gist`. `tests/test_schema.py` guards against model/migration drift.
- Cancelling a pending hold just sets `cancelled`. Cancelling a paid booking before the arrival date refunds the renter. Cancelling on or after it pays the landlord minus commission. State transitions use conditional updates (for example, only when the payment is still `frozen`) so they are idempotent; tests check that a second cancel does not refund twice.
- `services/scheduler_service.py` runs an in-process `AsyncIOScheduler` (timezone `Asia/Aqtobe`), started and stopped in `main.py`'s lifespan. Its jobs complete finished bookings and expire stale holds (one conditional UPDATE). `SCHEDULER_ENABLED=false` turns it off (tests do). Each booking is handled in its own session, so one failure does not roll back the others. The jobs currently run every minute; a TODO says to change this to a daily 15:00 cron.

**Redis** (`cache/redis.py`) stores per-user viewing history and search history (lists, deduplicated, last 5, no TTL) and the fixed-window rate limit on `POST /api/bookings` (`dependencies/rate_limit.py`). It is never needed for correctness: every Redis error is logged and degrades (empty history, rate limit skipped). One shared client is injected with the `get_cache` dependency and closed in the lifespan.

**Money** uses `Decimal` and Numeric columns. Many migrations exist only to fix decimal types, so never use floats for money.

## Tests

- `tests/conftest.py` sets `DATABASE_URL` and `SECRET_KEY` before it imports `main`. It builds the schema with `Base.metadata.create_all`, not Alembic, and truncates every table after each test.
- Async tests use `@pytest.mark.anyio`.
- The `client` fixture shares a single `db_session` with the test. `concurrent_client` gives each request its own session, for race-condition tests such as concurrent double booking.
- `tests/helpers.py` has sign-up/sign-in, premise, top-up and hold helpers. `register_and_login` clears the cookie the sign-in sets, so tests authenticate only through explicit headers.
- The autouse `test_cache` fixture points `get_cache` at Redis DB 15 (or `TEST_REDIS_URL`) and flushes it after each test.

## CI

`.github/workflows/ci.yaml` runs `uv sync --frozen`, `ruff check`, and `pytest` in `backend/app` against Postgres 14 and Redis 8 service containers. It also builds the Docker image. Keep `uv.lock` in sync, because CI uses `--frozen`.
