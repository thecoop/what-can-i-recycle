from __future__ import annotations

import re
from typing import NamedTuple

from . import http
from .cache import cached, postcode_cache

_PC_RE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}$")


def normalise(postcode: str) -> str | None:
    pc = re.sub(r"\s+", "", postcode.upper())
    if not _PC_RE.match(pc):
        return None
    return f"{pc[:-3]} {pc[-3:]}"


class Area(NamedTuple):
    gss: str
    name: str


def council_for_postcode(postcode: str) -> Area | None:
    """postcodes.io lookup. Returns None if the postcode is unknown. gss is empty when the
    postcode has no local authority. Raises requests.RequestException on network failure."""

    def fetch() -> Area | None:
        r = http.request("GET", f"https://api.postcodes.io/postcodes/{postcode.replace(' ', '')}")
        if r.status_code == 404:
            return None
        r.raise_for_status()
        result = r.json()["result"]
        return Area(result["codes"].get("admin_district") or "", result.get("admin_district") or "That area")

    return cached(postcode_cache, postcode, fetch)
