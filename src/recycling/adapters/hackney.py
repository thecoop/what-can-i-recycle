from __future__ import annotations

from datetime import datetime

import requests

from .. import http
from .base import AdapterError, Address, Collection

BASE = "https://waste-api-hackney-live.ieg4.net/f806d91c-e133-43a6-ba9a-c0ae4f4cccf6"


def _get_json(url: str) -> dict:
    r = http.request("GET", url)
    r.raise_for_status()
    return r.json()


class Hackney:
    """Hackney identifies properties by an Alloy system id, not by UPRN."""

    def find_addresses(self, postcode: str) -> list[Address]:
        try:
            r = http.request("POST", f"{BASE}/property/opensearch", json={"Postcode": postcode})
            r.raise_for_status()
            return [
                Address(a["systemId"], " ".join(a["summary"].split())) for a in r.json().get("addressSummaries", [])
            ]
        except (requests.RequestException, ValueError, KeyError) as e:
            raise AdapterError(f"hackney address search failed: {e}") from e

    def get_collections(self, uprn: str) -> list[Collection]:
        try:
            prop = _get_json(f"{BASE}/alloywastepages/getproperty/{uprn}")
            bin_ids = (
                prop.get("wasteContainersAssignableWasteContainers")
                or prop.get("providerSpecificFields", {}).get("attributes_wasteContainersAssignableWasteContainers")
                or ""
            )
            out: list[Collection] = []
            for bin_id in (b.strip() for b in bin_ids.split(",") if b.strip()):
                label = _get_json(f"{BASE}/alloywastepages/getbin/{bin_id}")["subTitle"].strip()
                workflow = _get_json(f"{BASE}/alloywastepages/getcollection/{bin_id}")["scheduleCodeWorkflowIDs"][0]
                dates = _get_json(f"{BASE}/alloywastepages/getworkflow/{workflow}")["trigger"]["dates"]
                for d in dates:
                    out.append(Collection(datetime.strptime(d, "%Y-%m-%dT%H:%M:%SZ").date(), label))
            return sorted(out, key=lambda c: (c.date, c.round_label))
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as e:
            raise AdapterError(f"hackney schedule failed: {e}") from e
