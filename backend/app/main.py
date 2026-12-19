import logging

logging.basicConfig(level=logging.INFO)
from contextlib import asynccontextmanager
from typing import Annotated

from cache.redis import RedisCacheBackend, cache_backend, get_cache
from core.config import settings
from core.logging import setup_logging
from database import engine, get_db
from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from routers.bookings import router as bookings_router
from routers.premises import router as premise_router
from routers.users import router as users_router
from services.scheduler_service import scheduler
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Start the scheduler on startup; on shutdown stop it and close Redis and the DB pool."""
    setup_logging()
    if settings.scheduler_enabled:
        scheduler.start()  # starting the task scheduler
    try:
        yield
    finally:
        if settings.scheduler_enabled:
            # stop the scheduler first, so no job runs while closing the pool
            scheduler.shutdown()
        await cache_backend.close()  # close the shared Redis connection pool
        await engine.dispose()  # then drain the connection pool


app = FastAPI(lifespan=lifespan)

app.include_router(premise_router, prefix="/api/premises", tags=["premises"])
app.include_router(users_router, prefix="/api/users", tags=["users"])
app.include_router(bookings_router, prefix="/api/bookings", tags=["bookings"])


@app.get("/health", tags=["health"])
async def health(
    db: Annotated[AsyncSession, Depends(get_db)],
    cache: Annotated[RedisCacheBackend, Depends(get_cache)],
):
    """Report whether the API can reach its database and Redis.

    Returns 200 when PostgreSQL answers, 503 when it does not. Redis is only
    reported: the API works without it (histories and rate limits degrade).
    """
    try:
        await db.execute(text("SELECT 1"))
        database = "ok"
    except SQLAlchemyError:
        logger.warning("Health check: database unavailable")
        database = "unavailable"
    redis = "ok" if await cache.ping() else "unavailable"
    body = {
        "status": "ok" if database == "ok" else "error",
        "database": database,
        "redis": redis,
    }
    return JSONResponse(status_code=200 if database == "ok" else 503, content=body)
