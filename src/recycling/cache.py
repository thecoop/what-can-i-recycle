from __future__ import annotations

import threading
from typing import Any, Callable

from cachetools import TTLCache

DAY = 24 * 3600

postcode_cache: TTLCache = TTLCache(maxsize=20_000, ttl=30 * DAY)
address_cache: TTLCache = TTLCache(maxsize=20_000, ttl=7 * DAY)
collection_cache: TTLCache = TTLCache(maxsize=20_000, ttl=DAY)
failure_cache: TTLCache = TTLCache(maxsize=2_000, ttl=600)

_lock = threading.Lock()


def cached(cache: TTLCache, key: Any, fn: Callable[[], Any], failure_key: Any = None):
    """Return the cached value for key, or call fn once and cache the result.
    If fn raises, the failure is remembered for 10 minutes so a broken council
    endpoint is not retried for every visitor."""
    fk = failure_key if failure_key is not None else key
    with _lock:
        if key in cache:
            return cache[key]
        if fk in failure_cache:
            raise failure_cache[fk]
    try:
        value = fn()
    except Exception as e:
        with _lock:
            failure_cache[fk] = e
        raise
    with _lock:
        cache[key] = value
    return value
