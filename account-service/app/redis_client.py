import redis

from .config import settings

_redis_client: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.Redis(
            host=settings.spring_data_redis_host,
            port=settings.spring_data_redis_port,
            decode_responses=True,
        )
    return _redis_client
