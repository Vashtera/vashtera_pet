import json

from redis.asyncio import Redis
from schemas.premises_scheme import SetPremiseInCache


class RedisCacheBackend:
    def __init__(self, redis_url: str, cache_ttl_seconds: int | None = None):
        self.redis = Redis.from_url(redis_url, decode_responses=True)
        self.cache_ttl_seconds = cache_ttl_seconds

    async def _get_json_list(self, key: str) -> list[dict]:
        raw_data = await self.redis.lrange(key, 0, -1)
        return [json.loads(item) for item in raw_data]

    async def set_for_viewing_history(
        self, user_id: int, value: SetPremiseInCache
    ) -> None:
        key = f"viewing:history:{user_id}"

        await self.redis.lrem(
            key, 0, value.model_dump_json()
        )  # remove all duplicates, if they exist
        await self.redis.lpush(key, value.model_dump_json())
        await self.redis.ltrim(key, 0, 4)

    async def get_viewing_history(self, user_id: int) -> list[dict]:
        key = f"viewing:history:{user_id}"
        return await self._get_json_list(key)

    async def set_for_searching_history(self, user_id: int, filters: dict) -> None:
        key = f"search:history:{user_id}"
        item = json.dumps(filters, sort_keys=True)

        await self.redis.lrem(key, 0, item)  # remove all duplicates, if they exist
        await self.redis.lpush(key, item)
        await self.redis.ltrim(key, 0, 4)

    async def get_searching_history(self, user_id: int) -> list[dict]:
        key = f"search:history:{user_id}"
        return await self._get_json_list(key)
