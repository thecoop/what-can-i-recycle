from __future__ import annotations

import threading
import time
from urllib.parse import urlparse

import requests

USER_AGENT = "WhatCanIRecycle/0.1 (+https://whatcanirecycle.example)"
TIMEOUT = 5.0
MIN_INTERVAL = 1.0

_locks: dict[str, threading.Lock] = {}
_last: dict[str, float] = {}
_guard = threading.Lock()


def _host_lock(host: str) -> threading.Lock:
    with _guard:
        return _locks.setdefault(host, threading.Lock())


def request(method: str, url: str, **kwargs) -> requests.Response:
    """All outbound council calls go through here: one request per second per host."""
    host = urlparse(url).netloc
    with _host_lock(host):
        wait = _last.get(host, 0.0) + MIN_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            headers = {"User-Agent": USER_AGENT, **kwargs.pop("headers", {})}
            return requests.request(method, url, timeout=TIMEOUT, headers=headers, **kwargs)
        finally:
            _last[host] = time.monotonic()
