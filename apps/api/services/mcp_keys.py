"""Helpers for individual MCP API keys."""
import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime
from typing import Optional

TOKEN_PREFIX = "adk_"


def generate_api_token() -> str:
    """Generate a new MCP API token."""
    return f"{TOKEN_PREFIX}{secrets.token_urlsafe(32)}"


def hash_api_token(token: str) -> str:
    """Hash a token for storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_display_prefix(token: str) -> str:
    """Show only the beginning of the token in listings."""
    return token[:12]


def key_status(
    revoked_at: Optional[datetime],
    expires_at: Optional[datetime],
    now: Optional[datetime] = None,
) -> str:
    """Return active, expired or revoked."""
    if revoked_at is not None:
        return "revoked"
    now = now or datetime.utcnow()
    if expires_at is not None and expires_at <= now:
        return "expired"
    return "active"


class RateLimiter:
    """Simple in-memory per-key sliding-window rate limiter."""

    def __init__(self, window_seconds: int = 60):
        self.window_seconds = window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str, limit: int, now: Optional[float] = None) -> bool:
        now = time.time() if now is None else now
        hits = self._hits[key]
        cutoff = now - self.window_seconds
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if len(hits) >= max(1, int(limit)):
            return False
        hits.append(now)
        return True

    def reset(self, key: Optional[str] = None) -> None:
        if key is None:
            self._hits.clear()
        else:
            self._hits.pop(key, None)


mcp_rate_limiter = RateLimiter()
