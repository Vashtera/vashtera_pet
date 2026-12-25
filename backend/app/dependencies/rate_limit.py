import hashlib
import hmac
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


def hash_ip(ip: str) -> str:
    """Return a keyed hash of an IP address, safe for Redis keys and logs.

    A plain hash is not enough: there are only about 4 billion IPv4 addresses,
    so anyone could hash them all and compare. ``SECRET_KEY`` prevents that.
    """
    key = settings.secret_key.get_secret_value().encode()
    return hmac.new(key, ip.encode(), hashlib.sha256).hexdigest()


async def limit_forgot_password(
    # Same parameter name as in the endpoint, so both read one request body.
    request_data: ForgotPasswordRequest,
    request: Request,
    cache: Annotated[RedisCacheBackend, Depends(get_cache)],
) -> None:
    """Allow a few password reset requests per IP address and per email address.

    The IP is checked first. A blocked IP stops here, so it cannot use up the
    limit of somebody else's email.

    Every address is counted, registered or not, so a 429 does not reveal
    whether an account exists. The keys hold hashes, because Redis keys are
    written to the log when Redis is down. In that case the request is allowed.

    ``request.client`` is the real client only if uvicorn trusts the proxy in
    front of it, see docs/rate_limiting.md.

    Raises:
        HTTPException: 404 if the client address is unknown.
        HTTPException: 429 if there were too many requests from this IP address
            or for this email address.
    """
    client = request.client
    if client is None:
        logger.warning("Client not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        )
    ip_hash = hash_ip(client.host)
    if not await cache.allow_request(
        f"rate:forgot-password-ip:{ip_hash}",
        limit=settings.forgot_password_rate_limit,
        window_seconds=settings.forgot_password_rate_window_seconds,
    ):
        logger.warning("Password reset limit exceeded: ip_hash=%s", ip_hash)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many reset requests from your network. Please try again later.",
        )

    email_hash = hashlib.sha256(request_data.email.lower().encode()).hexdigest()
    if not await cache.allow_request(
        f"rate:forgot-password:{email_hash}",
        limit=settings.forgot_password_rate_limit,
        window_seconds=settings.forgot_password_rate_window_seconds,
    ):
        logger.warning("Password reset limit exceeded: email_hash=%s", email_hash)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many reset requests for this email. Please try again later.",
        )
