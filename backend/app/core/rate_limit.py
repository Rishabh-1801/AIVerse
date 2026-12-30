from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings
from app.core.redis_client import cache

_lock = threading.Lock()
_buckets: dict[str, deque[float]] = defaultdict(deque)


def _client_key(request: Request, scope: str) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    return f"rl:{scope}:{ip}"


def check_rate_limit(request: Request, scope: str, limit_per_min: int) -> None:
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED or limit_per_min <= 0:
        return

    key = _client_key(request, scope)
    now = time.time()
    window = 60.0

    # Use Redis atomic counter when available
    if cache._redis is not None:
        try:
            rkey = f"{key}:{int(now // window)}"
            count = cache._redis.incr(rkey)
            if count == 1:
                cache._redis.expire(rkey, int(window) + 5)
            if count > limit_per_min:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for {scope}. Max {limit_per_min} requests/min.",
                )
            return
        except HTTPException:
            raise
        except Exception:
            pass

    # Thread-safe in-memory sliding window fallback
    with _lock:
        q = _buckets[key]
        cutoff = now - window
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit_per_min:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for {scope}. Max {limit_per_min} requests/min.",
            )
        q.append(now)


def rate_limit_auth(request: Request) -> None:
    check_rate_limit(request, "auth", get_settings().RATE_LIMIT_AUTH_PER_MIN)


def rate_limit_llm(request: Request) -> None:
    check_rate_limit(request, "llm", get_settings().RATE_LIMIT_LLM_PER_MIN)


def rate_limit_api(request: Request) -> None:
    check_rate_limit(request, "api", get_settings().RATE_LIMIT_API_PER_MIN)


def reset_rate_limits() -> None:
    """Test helper to clear in-memory buckets."""
    with _lock:
        _buckets.clear()
