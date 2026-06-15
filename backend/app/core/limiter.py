"""Shared rate limiter instance with JWT-aware key function."""
from fastapi import Request
from slowapi import Limiter


def _rate_limit_key(request: Request) -> str:
    """Extract rate-limit key from JWT Authorization header (user-based),
    falling back to client IP for unauthenticated requests."""
    from app.core.security import decode_access_token
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:]
        payload = decode_access_token(token)
        if payload and "sub" in payload:
            return f"user:{payload['sub']}"
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return f"ip:{forwarded.split(',')[0].strip()}"
    client = request.client
    return f"ip:{client.host}" if client else "ip:unknown"


limiter = Limiter(key_func=_rate_limit_key, default_limits=[])
