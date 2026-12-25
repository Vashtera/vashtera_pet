import hashlib
import logging
from typing import Annotated

from auth import CurrentUser
from cache.redis import RedisCacheBackend, get_cache
from core.config import settings
from fastapi import Depends, HTTPException, Request, status
from schemas.users_scheme import ForgotPasswordRequest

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


async def limit_forgot_password(
    # Same parameter name as in the endpoint, so both read one request body.
    request_data: ForgotPasswordRequest,
    request: Request,
    cache: Annotated[RedisCacheBackend, Depends(get_cache)],
) -> None:
    """Allow a few password reset requests per client host and email address in each window.

    Every address and host's is counted, registered or not, so a 429 does not reveal
    whether an account exists. The key holds a hash, because Redis keys are
    written to the log when Redis is down. In that case the request is allowed.

    Raises:
        HTTPException: 404 if client not found
        HTTPException: 429 if there were too many requests for this address.
    """
    email_hash = hashlib.sha256(request_data.email.lower().encode()).hexdigest()
    allowed = await cache.allow_request(
        f"rate:forgot-password:{email_hash}",
        limit=settings.forgot_password_rate_limit,
        window_seconds=settings.forgot_password_rate_window_seconds,
    )
    client = request.client
    if client is None:
        logger.warning("Client not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        )
    allowed_ip = await cache.allow_request(
        f"rate:forgot-password-ip:{client.host}",
        limit=settings.forgot_password_rate_limit,
        window_seconds=settings.forgot_password_rate_window_seconds,
    )
    if not allowed or not allowed_ip:
        logger.warning("Password reset rate limit exceeded from ip: %s", client.host)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many reset requests for this email. Please try again later.",
        )
