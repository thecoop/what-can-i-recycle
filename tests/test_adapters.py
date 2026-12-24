from datetime import date

import responses

from recycling.adapters import greater_cambridge as gc
from recycling.adapters.societyworks import SocietyWorks, parse_ical
from recycling import http


def setup_function():
    http.MIN_INTERVAL = 0


@responses.activate
def test_cambridge_addresses_and_collections():
    responses.get(
        f"{gc.BASE}/address/search/",
        json=[{"id": "200004177660", "houseNumber": "36", "street": "CROMWELL ROAD"}],
    )
    responses.get(
        f"{gc.BASE}/collection/search/200004177660/",
        json={"collections": [
            {"date": "2026-12-29T00:00:00Z", "roundTypes": ["RECYCLE", "FOOD"], "slippedCollection": False},
            {"date": "2027-01-05T00:00:00Z", "roundTypes": ["DOMESTIC"], "slippedCollection": False},
        ]},
    )
    a = gc.GreaterCambridge()
    assert a.find_addresses("CB1 3EF")[0].label == "36, CROMWELL ROAD"
    cols = a.get_collections("200004177660")
    assert [(c.date, c.round_label) for c in cols] == [
        (date(2026, 12, 29), "Blue bin"),
        (date(2026, 12, 29), "Food waste"),
        (date(2027, 1, 5), "Black bin"),
    ]


@responses.activate
def test_societyworks_address_list_skips_missing_option():
    responses.post(
        "https://example.test/waste",
        body='<select id="address"><option value="1">1 Road</option><option value="missing">I can’t find my address</option></select>',
    )
    assert [a.uprn for a in SocietyWorks("https://example.test").find_addresses("AB1 2CD")] == ["1"]


def test_parse_ical_expands_recurrence():
    ics = (
        "BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nUID:1\nDTSTART;VALUE=DATE:20261230\n"
        "RRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=3\nSUMMARY:Blue bin\nEND:VEVENT\n"
        "BEGIN:VEVENT\nUID:2\nDTSTART;VALUE=DATE:20261201\nSUMMARY:Past one-off\nEND:VEVENT\nEND:VCALENDAR\n"
    )
    cols = parse_ical(ics, today=date(2026, 12, 23))
    assert [c.date for c in cols] == [date(2026, 12, 30), date(2027, 1, 13), date(2027, 1, 27)]


FIXTURES = __import__("pathlib").Path(__file__).parent / "fixtures"


def test_cornwall_parse_addresses_drops_blank_unlisted_cornwall_and_postcode():
    from recycling.adapters.cornwall import parse_addresses

    addrs = parse_addresses((FIXTURES / "cornwall_addresses.html").read_text(), "EX23 8LG")
    assert [(a.uprn, a.label) for a in addrs] == [
        ("010003308409", "Public Conveniences, The Wharf, Bude"),
        ("100040128734", "1 Example Road, Bude"),
    ]


def test_cornwall_parse_schedule_infers_year_across_new_year():
    from recycling.adapters.cornwall import parse_schedule

    cols = parse_schedule((FIXTURES / "cornwall_schedule.html").read_text(), today=date(2026, 12, 23))
    assert [(c.date, c.round_label) for c in cols] == [
        (date(2026, 12, 28), "Garden"),
        (date(2026, 12, 29), "Food"),
        (date(2026, 12, 29), "Recycling"),
        (date(2027, 1, 4), "Rubbish"),
    ]


def test_cornwall_empty_schedule_is_an_error():
    import pytest
    from recycling.adapters.base import AdapterError
    from recycling.adapters.cornwall import parse_schedule

    with pytest.raises(AdapterError):
        parse_schedule("<div>nothing</div>")
