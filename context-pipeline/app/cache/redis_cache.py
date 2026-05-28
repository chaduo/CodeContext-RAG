from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from typing import Any, TypeVar

from app.observability.metrics import cache_hit_total, cache_miss_total


try:  # pragma: no cover - depends on optional local dependency
    import redis
except Exception:  # pragma: no cover
    redis = None


T = TypeVar("T")

DEFAULT_REDIS_URL = "redis://127.0.0.1:6379/0"
DEFAULT_TTL_SECONDS = 300
DEFAULT_PREFIX = "context-pipeline"

_client: Any | None = None
_last_error = ""


def cache_get_or_compute(
    namespace: str,
    payload: dict[str, Any],
    compute: Callable[[], T],
    ttl_seconds: int | None = None,
) -> tuple[T, bool]:
    """Return cached JSON-compatible data when Redis is available.

    The cache is deliberately optional. If Redis is not installed, disabled, or
    temporarily unavailable, callers still execute the original code path.
    """

    cached = get_json(namespace, payload)
    if cached is not None:
        return cached, True  # type: ignore[return-value]
    value = compute()
    set_json(namespace, payload, value, ttl_seconds=ttl_seconds)
    return value, False


def get_json(namespace: str, payload: dict[str, Any]) -> Any | None:
    client = get_client()
    if client is None:
        return None
    key = make_cache_key(namespace, payload)
    try:
        text = client.get(key)
    except Exception as error:  # pragma: no cover - runtime Redis failure
        _set_last_error(error)
        return None
    if text is None:
        _inc(cache_miss_total)
        return None
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        _inc(cache_miss_total)
        return None
    _inc(cache_hit_total)
    return value


def set_json(
    namespace: str,
    payload: dict[str, Any],
    value: Any,
    ttl_seconds: int | None = None,
) -> None:
    client = get_client()
    if client is None:
        return
    key = make_cache_key(namespace, payload)
    ttl = ttl_seconds if ttl_seconds is not None else default_ttl_seconds()
    try:
        client.setex(
            key,
            max(int(ttl), 1),
            json.dumps(value, ensure_ascii=False, sort_keys=True, default=str),
        )
    except Exception as error:  # pragma: no cover - runtime Redis failure
        _set_last_error(error)


def make_cache_key(namespace: str, payload: dict[str, Any]) -> str:
    normalized = json.dumps(_normalize(payload), ensure_ascii=False, sort_keys=True, default=str)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:32]
    return f"{cache_prefix()}:{namespace}:{digest}"


def clear_cache(namespace: str | None = None) -> int:
    client = get_client()
    if client is None:
        return 0
    pattern = f"{cache_prefix()}:{namespace or '*'}:*"
    deleted = 0
    try:
        for key in client.scan_iter(pattern):
            deleted += int(client.delete(key))
    except Exception as error:  # pragma: no cover - runtime Redis failure
        _set_last_error(error)
    return deleted


def cache_status() -> dict[str, Any]:
    client = get_client()
    return {
        "enabled": cache_enabled(),
        "available": client is not None,
        "backend": "redis",
        "url": _mask_url(redis_url()),
        "prefix": cache_prefix(),
        "default_ttl_seconds": default_ttl_seconds(),
        "last_error": _last_error,
    }


def get_client() -> Any | None:
    global _client, _last_error
    if not cache_enabled():
        return None
    if _client is not None:
        return _client
    try:
        _client = redis.Redis.from_url(
            redis_url(),
            decode_responses=True,
            socket_connect_timeout=float(os.getenv("REDIS_CONNECT_TIMEOUT", "0.5")),
            socket_timeout=float(os.getenv("REDIS_SOCKET_TIMEOUT", "1.5")),
        )
        _client.ping()
        _last_error = ""
    except Exception as error:  # pragma: no cover - depends on local service
        _client = None
        _set_last_error(error)
    return _client


def cache_enabled() -> bool:
    if str(os.getenv("CONTEXT_CACHE_ENABLED", "1")).lower() in {"0", "false", "no", "off"}:
        return False
    return redis is not None and bool(redis_url())


def redis_url() -> str:
    return os.getenv("REDIS_URL", DEFAULT_REDIS_URL).strip()


def cache_prefix() -> str:
    return os.getenv("CONTEXT_CACHE_PREFIX", DEFAULT_PREFIX).strip() or DEFAULT_PREFIX


def default_ttl_seconds() -> int:
    return int(os.getenv("CONTEXT_CACHE_TTL_SECONDS", str(DEFAULT_TTL_SECONDS)))


def _normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _normalize(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple, set)):
        return [_normalize(item) for item in value]
    return value


def _mask_url(value: str) -> str:
    if "@" not in value:
        return value
    scheme, rest = value.split("://", 1) if "://" in value else ("", value)
    auth, host = rest.rsplit("@", 1)
    if ":" in auth:
        user = auth.split(":", 1)[0]
        auth = f"{user}:***"
    else:
        auth = "***"
    return f"{scheme}://{auth}@{host}" if scheme else f"{auth}@{host}"


def _set_last_error(error: Exception) -> None:
    global _last_error
    _last_error = str(error)


def _inc(metric: Any | None) -> None:
    if metric is not None:
        metric.inc()
