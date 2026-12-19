# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Vashtera is a FastAPI backend for renting premises: users list premises, other users book them for a date range, and money moves between user balances through an escrow-like payment record. It is async throughout: SQLAlchemy 2.0 async with psycopg, PostgreSQL, Redis, and APScheduler. `frontend/` and `src/vashtera/` are empty placeholders. All real code is in `backend/app/`.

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
- Auth issues JWTs from `POST /api/users/auth/sign-in`, an OAuth2 password form where `username` is the email. Use `auth.py` for auth; `core/security.py` holds a second, older `oauth2_scheme`.

**Booking/payment lifecycle (the core domain logic):**
- Booking status: `pending` → `confirmed` → `completed`, or `cancelled` / `expired`. Payment status: `frozen` → `released` (paid to the landlord, minus `COMMISSION_RATE`) or `refunded`.
- Creating a booking deducts the renter's balance, creates a `frozen` payment and a booking with `expires_at = now + booking_hold_minutes`, then confirms the booking, all in one transaction.
- Double booking is prevented twice. The service checks for overlaps first. The database also has a PostgreSQL `ExcludeConstraint` on `(premise_id =, during &&)` over a `DATERANGE`, which ignores completed, cancelled and expired bookings. A race that gets past the service check surfaces as `IntegrityError` with sqlstate `23P01` and becomes a 409. Schema changes to `bookings` must keep this constraint, and the `btree_gist` extension, in place.
- Cancelling before the arrival date refunds the renter. Cancelling on or after it pays the landlord minus commission. State transitions use conditional updates (for example, only when the payment is still `frozen`) so they are idempotent; tests check that a second cancel does not refund twice.
- `services/scheduler_service.py` runs an in-process `AsyncIOScheduler` (timezone `Asia/Aqtobe`), started and stopped in `main.py`'s lifespan. Its jobs complete finished bookings and expire stale pending ones. Each booking is handled in its own session, so one failure does not roll back the others. The jobs currently run every minute; a TODO says to change this to a daily 15:00 cron.

**Redis** (`cache/redis.py`) stores only per-user premise viewing history and search history, as lists capped at 5 entries. `PremiseService` uses it.

**Money** uses `Decimal` and Numeric columns. Many migrations exist only to fix decimal types, so never use floats for money.

## Tests

- `tests/conftest.py` sets `DATABASE_URL` and `SECRET_KEY` before it imports `main`. It builds the schema with `Base.metadata.create_all`, not Alembic, and truncates every table after each test.
- Async tests use `@pytest.mark.anyio`.
- The `client` fixture shares a single `db_session` with the test. `concurrent_client` gives each request its own session, for race-condition tests such as concurrent double booking.
- `tests/helpers.py` has the sign-up, sign-in and auth-header helpers.

## CI

`.github/workflows/ci.yaml` runs `uv sync --frozen`, `ruff check`, and `pytest` in `backend/app` against Postgres 14 and Redis 8 service containers. It also builds the Docker image. Keep `uv.lock` in sync, because CI uses `--frozen`.
