import json
import logging
import os

from functools import lru_cache

import redis
from redis.exceptions import RedisError


logger = logging.getLogger(__name__)


class RedisCache:

    def __init__(
        self,
        redis_url=None,
        default_ttl=300,
        namespace="documind:v1",
        client=None,
    ):
        if default_ttl <= 0:
            raise ValueError("TTL must be positive")

        self.default_ttl = default_ttl
        self.namespace = namespace

        self.client = client if client is not None else redis.Redis.from_url(
            redis_url or os.getenv(
                "REDIS_URL",
                "redis://127.0.0.1:6381/0",
            ),
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=1,
        )

    def make_key(self, key):
        return f"{self.namespace}:{key}"

    def ping(self):
        try:
            return bool(self.client.ping())
        except RedisError:
            logger.warning("Redis connectivity unavailable")
            return False

    def get(self, key):
        try:
            value = self.client.get(
                self.make_key(key)
            )

            if value is None:
                return None

            return json.loads(value)

        except (RedisError, ValueError, TypeError):
            logger.warning("Redis cache read failed")
            return None

    def set(self, key, value, ttl=None):
        expiry = self.default_ttl if ttl is None else ttl

        if expiry <= 0:
            raise ValueError("TTL must be positive")

        try:
            payload = json.dumps(
                value,
                ensure_ascii=False,
            )

            return bool(
                self.client.set(
                    self.make_key(key),
                    payload,
                    ex=expiry,
                )
            )

        except (RedisError, ValueError, TypeError):
            logger.warning("Redis cache write failed")
            return False

    def delete(self, key):
        try:
            return bool(
                self.client.delete(
                    self.make_key(key)
                )
            )

        except RedisError:
            logger.warning("Redis cache deletion failed")
            return False

    def close(self):
        self.client.close()


@lru_cache(maxsize=1)
def get_cache():
    return RedisCache()
