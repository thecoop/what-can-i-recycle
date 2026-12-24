from __future__ import annotations

from datetime import date, datetime

import requests
from bs4 import BeautifulSoup

from .. import http
from .base import AdapterError, Address, Collection

BASE = "https://www.cornwall.gov.uk/umbraco/surface"

# Words in the address that add nothing to a dropdown label.
_DROP = {"cornwall"}


class Cornwall:
    """Cornwall's "My Area" endpoints return HTML fragments. The schedule shows only the next
    collection of each service, with no year."""

    def find_addresses(self, postcode: str) -> list[Address]:
        try:
            r = http.request("GET", f"{BASE}/geo/MyAreaAddressList", params={"postcode": postcode})
            r.raise_for_status()
            return parse_addresses(r.text, postcode)
        except requests.RequestException as e:
            raise AdapterError(f"cornwall address search failed: {e}") from e

    def get_collections(self, uprn: str) -> list[Collection]:
        try:
            r = http.request("GET", f"{BASE}/waste/MyCollectionDays", params={"uprn": uprn})
            r.raise_for_status()
            return parse_schedule(r.text)
        except requests.RequestException as e:
            raise AdapterError(f"cornwall schedule failed: {e}") from e


def parse_addresses(html: str, postcode: str) -> list[Address]:
    pc = postcode.replace(" ", "").upper()
    out = []
    for o in BeautifulSoup(html, "html.parser").find_all("option"):
        value = o.get("value", "")
        if not value or value == "UNLISTED":
            continue
        parts = [
            p.strip() for p in o.get_text().splitlines()
            if p.strip() and p.strip().lower() not in _DROP and p.strip().replace(" ", "").upper() != pc
        ]
        out.append(Address(value, ", ".join(parts)))
    return out


def parse_schedule(html: str, today: date | None = None) -> list[Collection]:
    today = today or date.today()
    out = []
    for div in BeautifulSoup(html, "html.parser").select("div.collection.service"):
        spans = [s.get_text(strip=True) for s in div.find_all("span")]
        if len(spans) < 3:
            continue
        try:
            d = datetime.strptime(f"{spans[2]} {today.year}", "%d %b %Y").date()
        except ValueError:
            continue
        # No year is given. A date well in the past means it falls in next year.
        if (today - d).days > 31:
            d = d.replace(year=d.year + 1)
        out.append(Collection(d, spans[0]))
    if not out:
        raise AdapterError("cornwall schedule page had no collections")
    return sorted(out, key=lambda c: (c.date, c.round_label))
