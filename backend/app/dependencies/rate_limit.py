import logging
from typing import Annotated

from auth import CurrentUser
from cache.redis import RedisCacheBackend, get_cache
from core.config import settings
from fastapi import Depends, HTTPException, status

logger = logging.getLogger(__name__)


async def limit_booking_creation(
    user: CurrentUser,
    cache: Annotated[RedisCacheBackend, Depends(get_cache)],
) -> None:
    """Allow at most ``booking_rate_limit_per_minute`` booking requests per user.

    This is only an extra layer against request floods (for example a script
    that loops "book -> cancel"). The real protection is in PostgreSQL: the
    cap on active holds and the exclusion constraint. If Redis is down the
    request is allowed.

    Raises:
        HTTPException: 429 if the user made too many booking requests in the
            current minute.
    """
    allowed = await cache.allow_request(
        f"rate:bookings:{user.id}",
        limit=settings.booking_rate_limit_per_minute,
        window_seconds=60,
    )
    if not allowed:
        logger.warning("Booking rate limit exceeded: user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many booking requests. Please wait a minute and try again.",
        )
