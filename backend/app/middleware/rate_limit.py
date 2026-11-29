from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from typing import Dict, Optional, Union, Any
import time
import redis
import logging

from ..config import live_setting
from ..core.client_identity import request_identity

logger = logging.getLogger(__name__)

# Type alias for Redis client
RedisClient = Optional[redis.Redis]


class RateLimiter:
    """Per-user rate limiter using Redis as the backend store."""
    
    def __init__(self):
        redis_url = str(live_setting("REDIS_URL"))
        self._is_testing = bool(live_setting("TESTING"))
        self.redis_client: RedisClient = None
        try:
            client: Any = redis.from_url(
                redis_url, decode_responses=True,
                socket_connect_timeout=0.3, socket_timeout=0.3,
            )
            if client:
                client.ping()  # type: ignore[attr-defined]
                self.redis_client = client
                self.use_redis = True
                self._memory_store = {}
                self.limits = self._build_limits()
                self.window_size = 3600  # 1 hour in seconds
                return
        except Exception as e:
            logger.warning(f"Redis unavailable, using in-memory fallback: {e}")
        
        self.use_redis = False
        self._memory_store: Dict[str, tuple[int, float]] = {}  # key -> (count, reset_time)

        self.limits = self._build_limits()
        self.window_size = 3600  # 1 hour in seconds

    def _build_limits(self) -> Dict[str, int]:
        """
        Build endpoint limits.

        In tests, keep API limit lower so integration tests can hit 429
        deterministically within a short request burst.
        """
        return {
            "chat": int(live_setting("RATE_LIMIT_CHAT_PER_HOUR")),
            "ai": int(live_setting("RATE_LIMIT_AI_PER_HOUR")),
            # login / register / inbound mail / anonymous feedback (keyed by IP)
            "auth": int(live_setting("RATE_LIMIT_AUTH_PER_HOUR")),
            "email": 20,       # outbound mails per user per hour
            "api": 49 if self._is_testing else int(live_setting("RATE_LIMIT_API_PER_HOUR")),
        }
    
    def _get_memory_count(self, key: str) -> int:
        """Get current count from memory store, resetting if window expired."""
        if key not in self._memory_store:
            return 0
        count, reset_time = self._memory_store[key]
        if time.time() > reset_time:
            # Window expired, reset
            self._memory_store[key] = (0, time.time() + self.window_size)
            return 0
        return count
    
    def _increment_memory(self, key: str) -> int:
        """Increment count in memory store."""
        if key not in self._memory_store:
            self._memory_store[key] = (1, time.time() + self.window_size)
            return 1
        count, reset_time = self._memory_store[key]
        if time.time() > reset_time:
            # Window expired, reset
            self._memory_store[key] = (1, time.time() + self.window_size)
            return 1
        self._memory_store[key] = (count + 1, reset_time)
        return count + 1
    
    async def check_rate_limit(self, user_id: str, endpoint_type: str) -> tuple[bool, Optional[int]]:
        """
        Check if user has exceeded rate limit for given endpoint type.
        
        Returns:
            tuple: (is_allowed, current_count)
        """
        key = f"rate_limit:{user_id}:{endpoint_type}"
        limit = self.limits.get(endpoint_type, 100)
        
        if self.use_redis and self.redis_client:
            try:
                # Atomic: INCR first, set the window on the first hit. A
                # get-then-incr let concurrent requests all slip under the limit.
                new_count = int(self.redis_client.incr(key))  # type: ignore[arg-type]
                if new_count == 1:
                    self.redis_client.expire(key, self.window_size)
                if new_count > limit:
                    return False, limit
                return True, new_count
            except Exception as e:
                logger.error(f"Redis error in rate limit check: {e}")
        
        # Memory fallback
        current_count = self._get_memory_count(key)
        if current_count >= limit:
            return False, current_count
        
        new_count = self._increment_memory(key)
        return True, new_count
    
    # ---- generic windowed counters (used by login throttling) -------------
    def incr_window(self, key: str, window_seconds: int) -> int:
        key = f"rate_limit:{key}"
        if self.use_redis and self.redis_client:
            try:
                n = int(self.redis_client.incr(key))  # type: ignore[arg-type]
                if n == 1:
                    self.redis_client.expire(key, window_seconds)
                return n
            except Exception as e:
                logger.error(f"Redis error in incr_window: {e}")
        now = time.time()
        count, reset_time = self._memory_store.get(key, (0, now + window_seconds))
        if now > reset_time:
            count, reset_time = 0, now + window_seconds
        self._memory_store[key] = (count + 1, reset_time)
        return count + 1

    def get_window_count(self, key: str) -> int:
        key = f"rate_limit:{key}"
        if self.use_redis and self.redis_client:
            try:
                v = self.redis_client.get(key)
                return int(v) if v is not None else 0  # type: ignore[arg-type]
            except Exception:
                pass
        return self._get_memory_count(key)

    def clear_key(self, key: str) -> None:
        key = f"rate_limit:{key}"
        self._memory_store.pop(key, None)
        if self.use_redis and self.redis_client:
            try:
                self.redis_client.delete(key)
            except Exception:
                pass

    def get_remaining(self, user_id: str, endpoint_type: str) -> int:
        """Get remaining requests for user and endpoint."""
        limit = self.limits.get(endpoint_type, 100)
        
        if self.use_redis and self.redis_client:
            try:
                key = f"rate_limit:{user_id}:{endpoint_type}"
                current: Any = self.redis_client.get(key)
                if current is None:
                    return limit
                return max(0, limit - int(current))  # type: ignore[arg-type]
            except Exception:
                pass
        
        # Memory fallback
        key = f"rate_limit:{user_id}:{endpoint_type}"
        current_count = self._get_memory_count(key)
        return max(0, limit - current_count)

    def reset(self) -> None:
        """Reset all tracked rate-limit counters (used by tests)."""
        self._memory_store.clear()

        if self.use_redis and self.redis_client:
            try:
                keys = list(self.redis_client.scan_iter("rate_limit:*"))
                if keys:
                    self.redis_client.delete(*keys)
            except Exception as e:
                logger.warning(f"Failed to reset Redis rate limits: {e}")


# Global rate limiter instance
rate_limiter = RateLimiter()


_AUTH_PATH_SUFFIXES = (
    "/auth/login",
    "/auth/register",
    "/auth/change-password",
    "/email/inbound",
    "/feedback/anonymous",
    "/demo/login",
)


def _is_auth_path(path: str) -> bool:
    return any(path.endswith(sfx) for sfx in _AUTH_PATH_SUFFIXES)


async def rate_limit_middleware(request: Request, call_next):
    """
    Middleware to enforce rate limiting on API endpoints.
    
    Returns 429 if rate limit is exceeded.
    """
    path = request.url.path
    # Probes, root and docs never count (a flooded bucket must not fail health checks).
    if path in ("/health", "/healthz", "/readyz", "/") or path.startswith("/docs") or path.startswith("/openapi"):
        return await call_next(request)

    # Skip OPTIONS preflight requests (CORS) — don't count against limit
    if request.method == "OPTIONS":
        return await call_next(request)

    user_id = request_identity(request)

    # Segment-based classification (substring matching misfiled e.g. "/aibo").
    segments = [seg for seg in path.split("/") if seg]
    endpoint_type = "api"
    if _is_auth_path(path):
        endpoint_type = "auth"
    elif "chat" in segments:
        endpoint_type = "chat"
    elif "ai" in segments:
        endpoint_type = "ai"

    # Check rate limit
    is_allowed, current_count = await rate_limiter.check_rate_limit(user_id, endpoint_type)
    
    if not is_allowed:
        limit = rate_limiter.limits.get(endpoint_type, 100)
        logger.warning(f"Rate limit exceeded for user {user_id} on {endpoint_type}")
        return JSONResponse(
            status_code=429,
            content={
                "detail": "Rate limit exceeded. Please try again later.",
                "retry_after": 3600,
                "limit": limit,
                "current_usage": current_count
            },
            headers={
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": "3600"
            }
        )
    
    # Add rate limit headers to response
    response = await call_next(request)
    remaining = rate_limiter.get_remaining(user_id, endpoint_type)
    limit = rate_limiter.limits.get(endpoint_type, 100)
    
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    
    return response


def get_rate_limiter() -> RateLimiter:
    """Get the global rate limiter instance."""
    return rate_limiter
