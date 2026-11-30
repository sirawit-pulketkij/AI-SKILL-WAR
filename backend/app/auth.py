"""Request credentials: the admin bearer token and per-household tokens. Never log either."""

import secrets

from fastapi import HTTPException, Request

from .config import Settings


def bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    return value.strip() if scheme.lower() == "bearer" and value.strip() else None


def is_admin(request: Request, settings: Settings) -> bool:
    """An empty ADMIN_TOKEN disables admin access entirely; it never opens it."""
    token = bearer(request)
    return bool(settings.admin_token) and token is not None and secrets.compare_digest(token, settings.admin_token)


def require_admin(request: Request, settings: Settings) -> None:
    if not is_admin(request, settings):
        raise HTTPException(401, "ต้องเข้าสู่ระบบผู้ดูแลก่อน", headers={"WWW-Authenticate": "Bearer"})


def household_token(request: Request) -> str | None:
    return request.headers.get("x-household-token") or None


def owns(token: str | None, expected: str) -> bool:
    return token is not None and secrets.compare_digest(token, expected)


class RateLimiter:
    """Small in-memory sliding window per client address; enough for one demo instance."""

    def __init__(self, limit: int, window_s: float):
        self.limit, self.window_s = limit, window_s
        self._hits: dict[str, list[float]] = {}

    def check(self, request: Request) -> None:
        import time

        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        hits = [t for t in self._hits.get(key, []) if now - t < self.window_s]
        if len(hits) >= self.limit:
            raise HTTPException(429, "ใช้งานถี่เกินไป รอสักครู่แล้วลองใหม่")
        hits.append(now)
        self._hits[key] = hits
