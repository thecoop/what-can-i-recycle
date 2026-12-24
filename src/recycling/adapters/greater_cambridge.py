from __future__ import annotations

from datetime import datetime

import requests

from .. import http
from .base import Address, AdapterError, Collection

BASE = "https://servicelayer3c.azure-api.net/wastecalendar"

ROUND_LABELS = {
    "DOMESTIC": "Black bin",
    "RECYCLE": "Blue bin",
    "ORGANIC": "Green bin",
    "FOOD": "Food waste",
}


class GreaterCambridge:
    def find_addresses(self, postcode: str) -> list[Address]:
        try:
            r = http.request("GET", f"{BASE}/address/search/", params={"postCode": postcode})
            r.raise_for_status()
            rows = r.json()
            return [
                Address(
                    uprn=str(row["id"]),
                    label=", ".join(p for p in (row.get("houseNumber"), row.get("street")) if p),
                )
                for row in rows
            ]
        except (requests.RequestException, ValueError, KeyError, TypeError) as e:
            raise AdapterError(f"greater-cambridge address search failed: {e}") from e

    def get_collections(self, uprn: str) -> list[Collection]:
        try:
            r = http.request(
                "GET", f"{BASE}/collection/search/{uprn}/", params={"numberOfCollections": 12}
            )
            r.raise_for_status()
            out: list[Collection] = []
            for c in r.json()["collections"]:
                d = datetime.fromisoformat(c["date"].replace("Z", "+00:00")).date()
                for rt in c["roundTypes"]:
                    out.append(Collection(d, ROUND_LABELS.get(rt, rt.title())))
            return sorted(out, key=lambda c: (c.date, c.round_label))
        except (requests.RequestException, ValueError, KeyError, TypeError) as e:
            raise AdapterError(f"greater-cambridge schedule failed: {e}") from e
