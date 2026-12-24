from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote, unquote

from flask import Request, Response

from .adapters.base import valid_address_id
from .postcodes import normalise

COOKIE = "wcir_location"
MAX_AGE = 365 * 24 * 3600


@dataclass(frozen=True)
class Location:
    postcode: str
    service: str
    uprn: str | None = None


def read(request: Request, known_services: set[str]) -> Location | None:
    raw = request.cookies.get(COOKIE)
    if not raw:
        return None
    parts = unquote(raw).split("|")
    if len(parts) != 3:
        return None
    postcode, service, uprn = parts
    if normalise(postcode) != postcode or service not in known_services:
        return None
    if uprn and not valid_address_id(uprn):
        return None
    return Location(postcode, service, uprn or None)


def write(response: Response, loc: Location) -> None:
    value = quote(f"{loc.postcode}|{loc.service}|{loc.uprn or ''}", safe="")
    response.set_cookie(
        COOKIE, value, max_age=MAX_AGE, httponly=True, secure=True, samesite="Lax", path="/"
    )


def clear(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")
