"""Simple in-memory sliding-window rate limiter for FastAPI/Starlette.

Good for a single process. With several workers/instances each one keeps its
own counters, so use Redis (or slowapi + Redis) if you scale out.
"""
import os
import threading
import time
from collections import deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        max_requests: int | None = None,
        window_seconds: int | None = None,
        paths: tuple[str, ...] = ("/search",),
        trust_proxy: bool = False,
    ):
        super().__init__(app)
        self.max_requests = max_requests or int(os.getenv("RATE_LIMIT_MAX", "60"))
        self.window = window_seconds or int(os.getenv("RATE_LIMIT_WINDOW", "60"))
        self.paths = paths
        # Only trust X-Forwarded-For if you really sit behind a proxy you control.
        self.trust_proxy = trust_proxy
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_cleanup = time.monotonic()

    def _client_key(self, request) -> str:
        if self.trust_proxy:
            fwd = request.headers.get("x-forwarded-for")
            if fwd:
                return fwd.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def _cleanup(self, now: float) -> None:
        """Drop idle clients so memory stays bounded."""
        if now - self._last_cleanup < self.window:
            return
        self._last_cleanup = now
        cutoff = now - self.window
        for key in [k for k, q in self._hits.items() if not q or q[-1] < cutoff]:
            del self._hits[key]

    async def dispatch(self, request, call_next):
        # Let CORS preflight and unrelated routes through.
        if request.method == "OPTIONS" or not request.url.path.startswith(self.paths):
            return await call_next(request)

        key = self._client_key(request)
        now = time.monotonic()

        with self._lock:
            self._cleanup(now)
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= now - self.window:
                q.popleft()

            if len(q) >= self.max_requests:
                retry_after = max(1, int(self.window - (now - q[0])) + 1)
                return JSONResponse(
                    {"detail": "Too many requests. Please slow down."},
                    status_code=429,
                    headers={
                        "Retry-After": str(retry_after),
                        "X-RateLimit-Limit": str(self.max_requests),
                        "X-RateLimit-Remaining": "0",
                    },
                )
            q.append(now)
            remaining = self.max_requests - len(q)

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(self.max_requests)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response