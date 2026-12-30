from __future__ import annotations

import json
import logging
import time
from typing import Any, Optional

from app.core.config import get_settings

logger = logging.getLogger("aiverse.redis")


class CacheClient:
    """Uses Redis when reachable; falls back to a bounded in-memory TTL store."""

    def __init__(self) -> None:
        self._redis = None
        self._memory: dict[str, tuple[float, str]] = {}
        self.backend = "memory"
        self._init_redis()

    def _init_redis(self) -> None:
        settings = get_settings()
        if not settings.REDIS_URL:
            return
        try:
            import redis

            client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=0.5, socket_timeout=0.5)
            client.ping()
            self._redis = client
            self.backend = "redis"
            logger.info("Connected to Redis at %s", settings.REDIS_URL)
        except Exception:
            self._redis = None
            self.backend = "memory"
            logger.debug("Redis unavailable; using in-memory cache fallback.")

    def get(self, key: str) -> Optional[Any]:
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                return json.loads(raw) if raw else None
            except Exception:
                return None
        item = self._memory.get(key)
        if not item:
            return None
        exp, raw = item
        if exp < time.time():
            self._memory.pop(key, None)
            return None
        return json.loads(raw)

    def set(self, key: str, value: Any, ttl_seconds: int = 60) -> None:
        raw = json.dumps(value, default=str)
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl_seconds, raw)
                return
            except Exception:
                pass
        if len(self._memory) > 512:
            now = time.time()
            self._memory = {k: v for k, v in self._memory.items() if v[0] > now}
        self._memory[key] = (time.time() + ttl_seconds, raw)

    def delete_prefix(self, prefix: str) -> None:
        if self._redis is not None:
            try:
                for key in self._redis.scan_iter(match=f"{prefix}*"):
                    self._redis.delete(key)
            except Exception:
                pass
        for k in [k for k in self._memory if k.startswith(prefix)]:
            self._memory.pop(k, None)


cache = CacheClient()
