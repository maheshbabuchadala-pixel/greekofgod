"""Small in-process sliding-window rate limiter.

Good for a single API process. With several instances, move this to Redis (blueprint: Redis later phase).
"""
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.core.config import settings


class RateLimiter:
    def __init__(self, name: str, limit: int, window_seconds: int):
        self.name, self.limit, self.window = name, limit, window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> None:
        if not settings.rate_limit_enabled:
            return
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            retry = max(1, int(self.window - (now - q[0])))
            raise HTTPException(429, "Too many requests. Please try again later.", headers={"Retry-After": str(retry)})
        q.append(now)
        if not q:  # defensive: never keep empty entries
            self._hits.pop(key, None)

    def __call__(self, request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        self.check(ip)
