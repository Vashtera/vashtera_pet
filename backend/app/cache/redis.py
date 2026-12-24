"""Redis helpers: viewing history, search history and rate limiting.

Redis is only a convenience layer here, never needed for correctness. If
Redis is down, every method logs a warning and degrades gracefully: the
histories come back empty, nothing is saved, and the rate limit lets the
request through. Search and booking keep working.
"""

import json
import logging
from collections.abc import Sequence
from uuid import UUID

from core.config import settings
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from schemas.premises_scheme import (
    PremiseResponse,
    SetPremiseInCache,
    ShortPremiseResponse,
)

logger = logging.getLogger(__name__)


class RedisCacheBackend:
    def __init__(self, redis_url: str):
        """Create the client. No connection is opened until the first command.

        Short timeouts and no retries: when Redis is down, a request should
        lose its history within about a second instead of hanging.
        """
        self.redis = Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=1,
            retry=Retry(NoBackoff(), retries=0),
        )

    async def close(self) -> None:
        """Close the connection pool (called on application shutdown)."""
        await self.redis.aclose()

    async def ping(self) -> bool:
        """Return True if Redis answers, False otherwise (used by /health)."""
        try:
            return bool(await self.redis.ping())
        except RedisError:
            return False

    async def _get_json_list(self, key: str) -> list[dict]:
        """Read a Redis list of JSON strings; an empty list if Redis is down."""
        try:
            raw_data = await self.redis.lrange(key, 0, -1)
        except RedisError:
            logger.warning("Redis unavailable, returning empty list: key=%s", key)
            return []
        return [json.loads(item) for item in raw_data]

    async def _push_unique(
        self, key: str, item: str, outdated: Sequence[str] = ()
    ) -> None:
        """Move ``item`` to the top of the list, keeping only the last 5 entries.

        All three commands run in one MULTI/EXEC transaction, so no other
        client can see the list in between.
        """
        try:
            async with (
                self.redis.pipeline(transaction=True) as pipe
            ):  # sending multiple Redis commands in one round-trip instead of a separate request for each.
                pipe.lrem(key, 0, item)  # remove all duplicates, if they exist
                for old_item in (
                    outdated
                ):  # leftover duplicates of modified spaces that exist in the history
                    pipe.lrem(key, 0, old_item)
                pipe.lpush(
                    key, item
                )  # insert all the specified values at the head of the list stored at key
                pipe.ltrim(
                    key, 0, 4
                )  # will modify the list stored at 'key' so that only the first five elements of the list will remain.
                await pipe.execute()
        except RedisError:
            logger.warning("Redis unavailable, history not saved: key=%s", key)

    async def set_a_view_to_premise(self, premise_id: UUID) -> None:
        """It simply registers a view, incrementing the view counter for the space."""
        key = f"views:counter:{premise_id}"
        try:
            await self.redis.incr(key)
        except RedisError:
            logger.warning("Redis unavailable, view didn't set: key=%s", key)

    async def get_a_views_of_premise(self, premise_id: UUID) -> int:
        """Get the number of views of an ad by ID"""
        key = f"views:counter:{premise_id}"
        try:
            value = await self.redis.get(key)
        except RedisError:
            logger.warning("Redis unavailable, key is empty: key=%s", key)
            return 0
        return int(value) if value is not None else 0

    async def fill_views(
        self, premises: Sequence[PremiseResponse | ShortPremiseResponse]
    ) -> None:
        """Set ``views`` of every premise with one MGET (0 if Redis is down)."""
        if not premises:
            return
        keys = [f"views:counter:{premise.id}" for premise in premises]
        try:
            # One request for all keys; values keep the order of keys,
            # a missing key gives None.
            values = await self.redis.mget(keys)
        except RedisError:
            logger.warning("Redis unavailable, views are shown as 0")
            # Same length as premises, so the loop below works as usual.
            values = [None] * len(keys)
        # strict=True raises ValueError if the lengths ever differ.
        for premise, value in zip(premises, values, strict=True):
            premise.views = int(value or 0)  # None -> 0

    async def set_for_viewing_history(
        self, user_id: UUID, value: SetPremiseInCache
    ) -> None:
        """Save a viewed premise at the top of the user's viewing history."""
        key = f"viewing:history:{user_id}"
        # Older copies of the same premise may be stored as a different text
        # (for example after a schema change), so they are found by id.
        try:
            stored = await self.redis.lrange(key, 0, -1)
        except RedisError:
            logger.warning("Redis unavailable, history not saved: key=%s", key)
            return
        outdated = [i for i in stored if json.loads(i).get("id") == str(value.id)]
        await self._push_unique(key, value.model_dump_json(), outdated)

    async def get_viewing_history(self, user_id: UUID) -> list[dict]:
        """Return the user's last viewed premises, newest first."""
        key = f"viewing:history:{user_id}"
        return await self._get_json_list(key)

    async def set_for_searching_history(self, user_id: UUID, filters: dict) -> None:
        """Save a search (its filters) at the top of the user's search history."""
        key = f"search:history:{user_id}"
        item = json.dumps(filters, sort_keys=True)
        await self._push_unique(key, item)

    async def get_searching_history(self, user_id: UUID) -> list[dict]:
        """Return the user's last searches (filter dicts), newest first."""
        key = f"search:history:{user_id}"
        return await self._get_json_list(key)

    async def allow_request(self, key: str, limit: int, window_seconds: int) -> bool:
        """Fixed-window rate limit: at most ``limit`` calls per window.

        INCR counts the call; EXPIRE ... NX starts the window on the first
        call only. Both run in one transaction, so the counter can never be
        left without an expiry (which would block the user forever).

        Returns:
            True if the call is allowed. Also True when Redis is down: the
            rate limit is an extra layer, not the real protection.
        """
        try:
            async with self.redis.pipeline(transaction=True) as pipe:
                # incr — COUNTS: increments the counter by 1, returns its new value
                pipe.incr(key)

                # expire — SETS THE WINDOW: sets TTL=window_seconds, but only if the key
                # doesn't already have a TTL (nx=True). It doesn't count requests and
                # doesn't decide allow/deny — it just tells Redis "delete this key after
                # window_seconds seconds".
                pipe.expire(key, window_seconds, nx=True)

                # execute — returns both commands' results in order:
                # count = incr's result (we need this), _ = expire's result (ignored)
                count, _ = await pipe.execute()
        except RedisError:
            logger.warning("Redis unavailable, rate limit skipped: key=%s", key)
            # Redis is down → fail-open: the rate limit is an extra layer, not the
            # real protection, so on failure it's better to allow the request than
            # to block everyone
            return True

        # THE ONLY place where allow/deny is actually decided.
        # Compares count (how many times this key was hit in the current window) to limit.
        # expire plays no role here — it only controls when count resets to zero on its own.
        return count <= limit


# One shared client for the whole application (it holds a connection pool).
# It is closed in the FastAPI lifespan.
cache_backend = RedisCacheBackend(settings.redis_url)


def get_cache() -> RedisCacheBackend:
    """FastAPI dependency returning the shared Redis backend."""
    return cache_backend
