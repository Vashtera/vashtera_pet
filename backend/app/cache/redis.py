from redis.asyncio import Redis


class RedisCacheBackend:
    def init(self, redis_url: str, cache_ttl_seconds: int | None = None):
        self.redis = Redis.from_url(redis_url, decode_responses=True)
        self.cache_ttl_seconds = cache_ttl_seconds

    async def set_for_viewing_history(self, key: str, value: dict) -> None:
        await self.redis.lpush(key, value)
        await self.redis.ltrim(key, 0, 4)

    async def get_viewing_history(self, key: str) -> list[dict]:
        history = await self.redis.lrange(key, 0, -1)
        if history is not None:
            return history
