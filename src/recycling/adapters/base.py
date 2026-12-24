from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import re
from typing import Protocol

ADDRESS_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def valid_address_id(value: str) -> bool:
    return bool(ADDRESS_ID_RE.match(value))


@dataclass(frozen=True)
class Address:
    """uprn is the council's own property identifier. Not every council uses the UPRN."""

    uprn: str
    label: str


@dataclass(frozen=True)
class Collection:
    date: date
    round_label: str


class AdapterError(Exception):
    """Raised when a council endpoint fails or returns data we cannot parse."""


class Adapter(Protocol):
    """Council lookup. Either method may raise NotImplementedError when the
    council offers no usable endpoint; the app then falls back to rules plus a
    link to the council's own bin-day page."""

    def find_addresses(self, postcode: str) -> list[Address]: ...

    def get_collections(self, uprn: str) -> list[Collection]: ...
