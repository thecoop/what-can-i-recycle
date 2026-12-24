from __future__ import annotations

from datetime import date, datetime, timedelta

import requests
from bs4 import BeautifulSoup
from icalendar import Calendar

from .. import http
from .base import AdapterError, Address, Collection

# SocietyWorks sites answer 503 to browser user agents, so we send our own.
HORIZON = timedelta(days=90)


class SocietyWorks:
    """Councils on the SocietyWorks WasteWorks platform (Bexley, Bromley, Sutton, Kingston...).
    Address search is a postcode form; the schedule is an iCal feed per property."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/") + "/"

    def find_addresses(self, postcode: str) -> list[Address]:
        try:
            r = http.request("POST", f"{self.base_url}waste", data={"postcode": postcode})
            r.raise_for_status()
            select = BeautifulSoup(r.content, "html.parser").find("select", {"id": "address"})
            if select is None:
                return []
            return [
                Address(o["value"], o.get_text(strip=True))
                for o in select.find_all("option")
                if o.get("value") and o["value"] != "missing"
            ]
        except requests.RequestException as e:
            raise AdapterError(f"{self.base_url} address search failed: {e}") from e

    def get_collections(self, uprn: str) -> list[Collection]:
        try:
            r = http.request("GET", f"{self.base_url}waste/{uprn}/calendar.ics")
            r.raise_for_status()
            if "VCALENDAR" not in r.text:
                raise AdapterError(f"{self.base_url} returned no calendar for {uprn}")
            return parse_ical(r.text)
        except requests.RequestException as e:
            raise AdapterError(f"{self.base_url} schedule failed: {e}") from e


def parse_ical(text: str, today: date | None = None) -> list[Collection]:
    today = today or date.today()
    end = today + HORIZON
    out: set[Collection] = set()
    for ev in Calendar.from_ical(text).walk("VEVENT"):
        summary = str(ev.get("SUMMARY", "")).strip()
        start = ev.decoded("DTSTART")
        start = start.date() if isinstance(start, datetime) else start
        if not summary:
            continue
        rrule = ev.get("RRULE")
        if rrule is None:
            if start >= today:
                out.add(Collection(start, summary))
            continue
        from dateutil.rrule import rrulestr

        rule = rrulestr(rrule.to_ical().decode(), dtstart=datetime.combine(start, datetime.min.time()))
        for d in rule.between(
            datetime.combine(today, datetime.min.time()), datetime.combine(end, datetime.min.time()), inc=True
        ):
            out.add(Collection(d.date(), summary))
    return sorted(out, key=lambda c: (c.date, c.round_label))
