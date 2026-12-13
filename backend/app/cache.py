import json
from typing import Any

from .config import get_settings

try:
    import redis
except ImportError:  # pragma: no cover - dependency is installed in supported environments
    redis = None

_client = None

def _get_client():
    global _client
    settings = get_settings()
    if _client is None and redis is not None and settings.redis_url:
        try:
            _client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=0.15)
            _client.ping()
        except Exception:
            _client = None
    return _client

def cache_get_json(key: str) -> Any | None:
    client = _get_client()
    if client is None:
        return None
    try:
        value = client.get(key)
        return json.loads(value) if value else None
    except Exception:
        return None

def cache_set_json(key: str, value: Any, ttl_seconds: int = 60) -> None:
    client = _get_client()
    if client is None:
        return
    try:
        client.set(key, json.dumps(value, default=str), ex=ttl_seconds)
    except Exception:
        return

def allow_request(key: str, limit: int, window_seconds: int = 60) -> bool:
    client = _get_client()
    if client is None:
        return True
    try:
        count = client.incr(key)
        if count == 1:
            client.expire(key, window_seconds)
        return count <= limit
    except Exception:
        return True
