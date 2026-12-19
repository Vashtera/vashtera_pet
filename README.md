# Vashtera

A booking platform for renting premises: landlords list places, renters hold dates, pay from a virtual balance, and the money stays in escrow until the stay.

[![CI](https://github.com/Vashtera/vashtera_pet/actions/workflows/ci.yaml/badge.svg)](https://github.com/Vashtera/vashtera_pet/actions/workflows/ci.yaml)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![TypeScript](https://img.shields.io/badge/TypeScript-strict-blue)
![License](https://img.shields.io/badge/license-TBD-lightgrey)

> **Demo / pet project.** Vashtera is built for learning. The premises are not real and **all money, payments, balances and commissions are fictional**. The web app shows this notice before anything else. Please do not enter real personal or payment data.

## Features

- **Rent flow:** list a premise, search it, hold dates, pay, cancel.
- **Hold, then pay.** Pressing "Book" creates a `pending` booking that blocks the dates for 15 minutes (configurable). No money moves until you pay. The booking page shows a countdown driven by the server's `seconds_left`.
- **Search** by city, district, type, price range, rooms, area and availability for a date range, with sorting and pagination.
- **Histories (Redis):** previous searches and recently viewed premises for signed-in users.
- **Landlord area:** create premises, see your premises and the bookings made on them.
- **Virtual balance:** top up fake money, pay, get refunds.
- **Background jobs:** expire stale holds and complete finished bookings (APScheduler).

## Screenshots

_Placeholders: screenshots will be added later._

| Home | Premise | Booking (timer) |
| --- | --- | --- |
| `docs/home.png` | `docs/premise.png` | `docs/booking.png` |

## Architecture

```mermaid
flowchart LR
    Browser -->|"/ (static files)"| Nginx
    Browser -->|"/api, cookie auth"| Nginx
    Nginx -->|proxy /api, /health| API[FastAPI]
    API --> PG[(PostgreSQL)]
    API -.optional.-> Redis[(Redis)]
    Sched[APScheduler jobs<br/>inside the API process] --> PG
    API --- Sched
```

The browser only talks to nginx. Nginx serves the React build and forwards `/api` to FastAPI, so the API is same-origin and the httpOnly auth cookie works without CORS. Code in the backend is layered: `routers` → `services` → `repositories` → `models`; Pydantic schemas live in `schemas/`.

## Tech stack

| Piece | Purpose |
| --- | --- |
| FastAPI, Pydantic | HTTP API, validation, OpenAPI schema |
| SQLAlchemy 2.0 (async) + psycopg | Database access |
| PostgreSQL 14 | Data, `btree_gist` exclusion constraint against double booking |
| Alembic | Schema migrations |
| Redis | Search/view history, rate limit (never required for correctness) |
| APScheduler | In-process jobs: expire holds, complete bookings |
| JWT (httpOnly cookie) | Authentication |
| React 19, Vite, TypeScript (strict) | Frontend |
| TanStack Query, openapi-fetch | Data fetching, API client typed from the OpenAPI schema |
| nginx (unprivileged) | Static files and `/api` reverse proxy |
| uv, Docker Compose | Dependencies, running the whole stack |
| pytest (anyio), Vitest, Ruff, ESLint | Tests and linting |

## How double booking is prevented

Several layers, from strongest to weakest:

1. **PostgreSQL exclusion constraint.** `bookings_premise_id_during_excl` is `EXCLUDE USING gist (premise_id WITH =, during WITH &&)` over a `DATERANGE`, with `WHERE status NOT IN ('completed','cancelled','expired')`. Two active bookings of one premise cannot overlap, even under concurrent requests. Both `pending` holds and `confirmed` bookings block dates. The range is half-open, so a check-out day may equal the next check-in.
2. **Error mapping.** A violation (SQLSTATE `23P01`) or a deadlock (`40P01`) is returned as HTTP **409**.
3. **Hold with `expires_at`.** `POST /api/bookings` inserts a `pending` row with `expires_at = now() + hold time` (database clock). Before inserting it marks stale holds of that premise as `expired`, so nobody waits for the job. The renter row is locked (`FOR UPDATE`) to enforce the per-user cap on active holds.
4. **Expiry is checked inside pay.** `POST /api/bookings/{id}/pay` runs a conditional `UPDATE ... WHERE renter_id = me AND status = 'pending' AND expires_at > now()`. It never depends on the background job.
5. **Scheduler.** A job marks pending bookings past `expires_at` as `expired` (idempotent conditional update).

## Money model (simulated)

- Balances and amounts are `Decimal` / `Numeric`, never floats. The frontend only displays strings sent by the server.
- Paying deducts the renter's balance and creates a `frozen` payment in **one transaction**. If any step fails, everything rolls back.
- State changes use conditional updates (for example, only while the payment is still `frozen`), so repeating a request, such as a second cancel, cannot refund twice.
- **Cancel policy:** cancelling a hold just frees the dates. Cancelling a paid booking before the check-in date refunds the renter in full. On or after the check-in date the landlord receives the total minus the platform commission (5%, `COMMISSION_RATE`).
- When a stay is finished, the job completes the booking and releases the payment to the landlord minus the commission.

## Role of Redis

Redis stores the last 5 searches and the viewed-premises history per signed-in user, and a fixed-window rate limit on `POST /api/bookings`. **It is never needed for correctness.** If Redis is down, errors are logged and the features degrade (empty histories, rate limit skipped). The real protection against hold spam is the cap on active holds in PostgreSQL.

## Quick start with Docker

Prerequisites: Docker with Compose.

1. Create your own env file at `backend/app/.env`. It is git-ignored and you manage it yourself. Variable names:
   - Required by the API: `DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`.
   - Used by `compose.yaml` and the Postgres image: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`. Compose builds the container's `DATABASE_URL` from them and overrides `REDIS_URL`.
   - Optional (defaults in `core/config.py`): see the table below.
2. Start everything:

   ```bash
   docker compose --env-file backend/app/.env up --build
   ```

3. Apply migrations (first run, or after schema changes):

   ```bash
   docker compose --env-file backend/app/.env run --rm backend alembic upgrade head
   ```

4. Open the app at <http://localhost:8080> and the API docs at <http://localhost:8000/docs>.

### Environment variables

| Name | Meaning | Default |
| --- | --- | --- |
| `DATABASE_URL` | PostgreSQL URL (`postgresql+psycopg://...`) | required |
| `REDIS_URL` | Redis URL | required |
| `SECRET_KEY` | JWT signing key | required |
| `ALGORITHM` | JWT algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime | `30` |
| `BOOKING_HOLD_MINUTES` | How long a pending hold blocks dates | `15` |
| `MAX_ACTIVE_HOLDS` | Unexpired holds one renter may have | `2` |
| `BOOKING_RATE_LIMIT_PER_MINUTE` | Booking requests per user per minute (Redis) | `10` |
| `SCHEDULER_ENABLED` | Run the background jobs | `true` |
| `COOKIE_SECURE` | Send the auth cookie only over HTTPS (set `true` in production) | `false` |
| `LOG_TO_FILE` | Log to a file (compose sets `false`) | `true` |

Tests also need `TEST_DATABASE_URL` (a real PostgreSQL URL) and optionally `TEST_REDIS_URL`.

## Local development without Docker

You need PostgreSQL 14+ and Redis running, and a `backend/app/.env` as above. _The backend steps below were not run outside Docker, so they are unverified._

```bash
uv sync                                             # install dependencies
uv run alembic upgrade head                         # migrations (from the repo root)
cd backend/app && uv run uvicorn main:app --reload  # API on :8000
```

Frontend (verified against a running backend on port 8000):

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173, Vite proxies /api to http://localhost:8000
```

To point the proxy elsewhere set `VITE_DEV_PROXY_TARGET`. After backend API changes, regenerate the typed client with `npm run gen:api` (the backend must be running).

## Testing and quality

```bash
uv run ruff check                       # backend lint (repo root)
cd backend/app && uv run pytest -v      # backend tests (needs PostgreSQL and Redis)

cd frontend
npm run lint && npm run typecheck && npm test && npm run build
```

Backend tests build the schema from the models; `tests/test_schema.py` guards against drift from the Alembic migrations. Race-condition tests use a separate session per request.

CI (`.github/workflows/ci.yaml`) runs: backend lint and tests against PostgreSQL and Redis service containers, the frontend lint, typecheck, tests and build, and Docker builds of both images.

## API overview

Interactive docs: `/docs` (Swagger UI) and `/openapi.json`.

| Area | Endpoint | Description |
| --- | --- | --- |
| Auth | `POST /api/users/auth/sign-up` | Register (phone number is up to 12 characters) |
| | `POST /api/users/auth/sign-in` | OAuth2 password form (`username` is the email); sets the cookie |
| | `POST /api/users/auth/sign-out` | Delete the cookie |
| Me | `GET /api/users/me` | Profile and balance |
| | `POST /api/users/me/top-up` | Add virtual money |
| | `GET /api/users/me/bookings` | My bookings as renter |
| | `GET /api/users/me/premises` | My premises |
| | `GET /api/users/me/premises/bookings` | Bookings of my premises |
| | `GET /api/users/me/search-history` | Last searches (Redis) |
| | `GET /api/users/me/viewed` | Recently viewed premises (Redis) |
| Premises | `GET /api/premises` | Search, filters, sorting, pagination |
| | `GET /api/premises/{id}` | Details (records a view for signed-in users) |
| | `POST /api/premises/new` | Create a premise |
| | `PATCH` / `DELETE /api/premises/{id}` | Update / delete (landlord only; no UI) |
| Bookings | `POST /api/bookings` | Create a hold (no money moves) |
| | `GET /api/bookings/{id}` | Read my booking (page reload, countdown) |
| | `POST /api/bookings/{id}/pay` | Pay a hold |
| | `POST /api/bookings/{id}/cancel` | Cancel (refund rules above) |
| Health | `GET /health` | Database and Redis status |

## Project structure

```text
.
├── backend/
│   ├── Dockerfile
│   └── app/
│       ├── main.py            # app, lifespan (scheduler, cleanup), /health
│       ├── auth.py            # JWT, cookie, CurrentUser dependencies
│       ├── routers/           # HTTP layer
│       ├── services/          # business logic, transactions, scheduler jobs
│       ├── repositories/      # database queries
│       ├── models/            # SQLAlchemy models
│       ├── schemas/           # Pydantic schemas
│       ├── cache/             # Redis client
│       ├── dependencies/      # rate limit
│       └── tests/
├── alembic/                   # migrations
├── frontend/
│   ├── Dockerfile, nginx.conf
│   └── src/                   # api/ (typed client), pages/, components/, lib/, i18n/
├── compose.yaml
└── pyproject.toml, uv.lock
```

Backend modules import each other as top-level packages (`from database import ...`), so the working directory or `PYTHONPATH` must be `backend/app`.

## Design decisions and limitations

- **Holds live only in PostgreSQL**, not Redis: one source of truth, protected by the constraint.
- **Cookie auth with a same-origin proxy** instead of a token in `localStorage`: JavaScript cannot read the token, so an XSS bug cannot steal it. JWTs cannot be revoked; sign-out only deletes the cookie.
- **In-process scheduler.** Simple, but with several API replicas every replica would run the jobs (the conditional updates keep it safe, not efficient). The finished-bookings job currently runs every minute; a daily 15:00 cron is planned.
- The `disputes` and `payments` routers exist in the code but are **not mounted**.
- Searching by `date_from` / `date_to` filters on availability; a single premise page has no availability calendar, so taken dates are reported when you press Book (409).
- Known issue: registering with a phone number that already exists currently returns 500 instead of a clear error.

## Roadmap (not implemented)

- Real payment provider and idempotency keys for payments.
- Proper timezone handling (cancel policy compares dates in the server's local time).
- Daily cron for finishing bookings; moving jobs out of the API process.
- Premise editing UI, photos upload, reviews.

## License

TBD (placeholder).

## About the author

Built by [vashtera](https://github.com/Vashtera) as a learning project.
