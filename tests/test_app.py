from datetime import date, timedelta

import responses

from recycling import location
from recycling.adapters.base import Address, AdapterError, Collection
from recycling.adapters.registry import ADAPTERS

PC_URL = "https://api.postcodes.io/postcodes/CB13EF"


def postcode_ok(gss="E07000008", name="Cambridge"):
    responses.get(PC_URL, json={"result": {"admin_district": name, "codes": {"admin_district": gss}}})


class FakeAdapter:
    def __init__(self, addresses=None, collections=None, error=None):
        self.addresses, self.collections, self.error = addresses or [], collections or [], error
        self.calls = {"addr": 0, "cols": 0}

    def find_addresses(self, postcode):
        self.calls["addr"] += 1
        if self.error:
            raise self.error
        return self.addresses

    def get_collections(self, uprn):
        self.calls["cols"] += 1
        if self.error:
            raise self.error
        return self.collections


def test_home_and_static_pages(client):
    for url in ["/", "/whatisit", "/whatisit/plastic-code", "/about", "/privacy", "/area/bexley", "/item/pet-bottle"]:
        assert client.get(url).status_code == 200, url
    assert client.get("/nope").status_code == 404


def test_about_renders_markdown_file(client):
    assert "About What Can I Recycle" in client.get("/about").text


def test_questionnaire_start_has_all_top_level_types(client):
    html = client.get("/whatisit").text
    for label in ["Paper or card", "Plastic", "Tin or metal", "Glass", "Batteries", "Food", "Garden waste", "Something else"]:
        assert label in html


def test_plastic_path_reaches_pet_item_with_polymer_name(client):
    assert "PET" in client.get("/whatisit/plastic-code").text
    html = client.get("/item/pet-bottle").text
    assert "Polyethylene terephthalate" in html


def test_search_matches_synonym_and_polymer(client):
    assert "Plastic film and carrier bags" in client.get("/search?q=carrier").text
    assert "Drinks bottle (PET)" in client.get("/search?q=pet").text
    assert "Tub, pot" in client.get("/search?q=5").text


def test_item_uses_council_rule_when_location_set(client):
    client.set_cookie(location.COOKIE, "CB1%203EF%7Cgreater-cambridge%7C", domain="localhost")
    html = client.get("/item/crisp-packet").text
    assert "Co-op" in html


def test_item_without_rule_shows_general_guidance(client):
    client.set_cookie(location.COOKIE, "CB1%203EF%7Cgreater-cambridge%7C", domain="localhost")
    assert "General UK guidance" in client.get("/item/vape").text


def test_bad_cookie_is_ignored(client):
    client.set_cookie(location.COOKIE, "garbage", domain="localhost")
    assert "Location saved" not in client.get("/").text


@responses.activate
def test_postcode_flow_lists_addresses_then_sets_cookie(client):
    postcode_ok()
    fake = FakeAdapter(addresses=[Address("123", "1 Test Road")])
    ADAPTERS["greater-cambridge"], orig = fake, ADAPTERS["greater-cambridge"]
    try:
        r = client.post("/area", data={"postcode": "cb1 3ef"})
        assert r.status_code == 200 and "1 Test Road" in r.text
        r = client.post("/area/select", data={"postcode": "CB1 3EF", "service": "greater-cambridge", "uprn": "123"})
        assert r.status_code == 302 and r.headers["Location"].endswith("/area/greater-cambridge")
        cookie = r.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=Lax" in cookie
    finally:
        ADAPTERS["greater-cambridge"] = orig


@responses.activate
def test_unsupported_council_message(client):
    postcode_ok("E06000001", "Hartlepool")
    r = client.post("/area", data={"postcode": "CB1 3EF"})
    assert r.status_code == 404 and "Hartlepool is not supported yet." in r.text


@responses.activate
def test_postcode_without_local_authority_is_reported_as_unsupported(client):
    responses.get(PC_URL, json={"result": {"admin_district": None, "codes": {"admin_district": None}}})
    r = client.post("/area", data={"postcode": "CB1 3EF"})
    assert r.status_code == 404 and "That area is not supported yet." in r.text


def test_error_responses_are_swapped_into_the_page_by_htmx(client):
    assert '"code":"[45]..","swap":true' in client.get("/").text


def test_bad_postcode_rejected(client):
    assert client.post("/area", data={"postcode": "hello"}).status_code == 400


@responses.activate
def test_address_failure_falls_back_to_rules_page(client):
    postcode_ok()
    ADAPTERS["greater-cambridge"], orig = FakeAdapter(error=AdapterError("down")), ADAPTERS["greater-cambridge"]
    try:
        r = client.post("/area", data={"postcode": "CB1 3EF"})
        assert r.status_code == 302 and r.headers["Location"].endswith("/area/greater-cambridge")
    finally:
        ADAPTERS["greater-cambridge"] = orig


def test_schedule_is_cached_and_failure_shows_council_link(client):
    fake = FakeAdapter(collections=[Collection(date.today() + timedelta(days=2), "Blue bin")])
    ADAPTERS["greater-cambridge"], orig = fake, ADAPTERS["greater-cambridge"]
    try:
        for _ in range(3):
            assert "Blue bin" in client.get("/area/greater-cambridge/schedule/42").text
        assert fake.calls["cols"] == 1
        bad = FakeAdapter(error=AdapterError("down"))
        ADAPTERS["greater-cambridge"] = bad
        for _ in range(3):
            assert "council website" in client.get("/area/greater-cambridge/schedule/99").text
        assert bad.calls["cols"] == 1
    finally:
        ADAPTERS["greater-cambridge"] = orig


def test_forget_clears_cookie(client):
    r = client.post("/forget")
    assert r.status_code == 302 and location.COOKIE in r.headers["Set-Cookie"]
    assert "Max-Age=0" in r.headers["Set-Cookie"] or "expires" in r.headers["Set-Cookie"].lower()


def test_property_type_filters_containers(client):
    html = client.get("/area/bexley?pt=communal").text
    assert "Blue communal bin" in html and "White-lid wheelie bin" not in html


def test_all_questionnaire_answers_use_the_same_tile_style(client):
    html = client.get("/whatisit/plastic-code").text
    assert html.count('class="tile"') == 8
    assert "role=\"button\"" not in html.split("<main")[1]


def test_every_answer_has_an_icon(client):
    for nid in ["start", "plastic-code", "plastic-shape", "pet-shape", "paper", "tin"]:
        html = client.get("/whatisit" if nid == "start" else f"/whatisit/{nid}").text
        assert html.count('class="tile-icon">•<') == 0, nid


def test_item_shows_bin_coloured_with_container_colour(client):
    client.set_cookie(location.COOKIE, "CB1%203EF%7Cgreater-cambridge%7C", domain="localhost")
    html = client.get("/item/glass-jar").text
    assert 'class="bin-big" style="--bin: #2b5fd9; color: #ffffff"' in html


def test_light_bin_colour_gets_dark_text(client):
    client.set_cookie(location.COOKIE, "DA6%208HH%7Cbexley%7C", domain="localhost")
    html = client.get("/item/glass-jar?pt=house").text
    assert 'style="--bin: #cfcfcf; color: #111111"' in html


def test_general_waste_item_shows_general_waste_bin(client):
    client.set_cookie(location.COOKIE, "CB1%203EF%7Cgreater-cambridge%7C", domain="localhost")
    assert 'style="--bin: #2b2b2b; color: #ffffff"' in client.get("/item/tissues-kitchen-roll").text


def test_schedule_lists_next_collection_per_bin_before_full_list(client):
    today = date.today()
    fake = FakeAdapter(collections=[
        Collection(today + timedelta(days=1), "Blue bin"),
        Collection(today + timedelta(days=3), "Black bin"),
        Collection(today + timedelta(days=8), "Blue bin"),
        Collection(today + timedelta(days=40), "Green bin"),
    ])
    ADAPTERS["greater-cambridge"], orig = fake, ADAPTERS["greater-cambridge"]
    try:
        html = client.get("/area/greater-cambridge/schedule/7").text
    finally:
        ADAPTERS["greater-cambridge"] = orig
    summary, full = html.split("Full schedule")
    assert summary.count('class="next-card"') == 3
    assert "Tomorrow" in summary and "In 3 days" in summary and "In 40 days" in summary
    assert full.count("<tr>") == 5


def test_branding_assets(client):
    html = client.get("/").text
    assert 'rel="icon"' in html and "logo.svg" in html and "hero.svg" in html
    for f in ["favicon.svg", "logo.svg", "hero.svg", "site.js"]:
        assert client.get(f"/static/{f}").status_code == 200


def test_item_bin_card_lazy_loads_next_collection_when_address_known(client):
    client.set_cookie(location.COOKIE, "CB1%203EF%7Cgreater-cambridge%7C200004177660", domain="localhost")
    html = client.get("/item/glass-jar").text
    assert 'hx-get="/area/greater-cambridge/next/200004177660/recycling"' in html


def test_item_without_address_has_no_next_collection(client):
    client.set_cookie(location.COOKIE, "CB1%203EF%7Cgreater-cambridge%7C", domain="localhost")
    assert "bin-next" not in client.get("/item/glass-jar").text


def test_item_for_council_without_lookup_has_no_next_collection(client):
    client.set_cookie(location.COOKIE, "E8%203PJ%7Chackney%7C5f898d4790478c0067f917b5", domain="localhost")
    assert "bin-next" not in client.get("/item/food-waste").text


def test_next_collection_fragment_uses_earliest_date_for_the_bin(client):
    today = date.today()
    fake = FakeAdapter(collections=[
        Collection(today + timedelta(days=9), "Blue bin"),
        Collection(today + timedelta(days=2), "Blue bin"),
        Collection(today + timedelta(days=1), "Black bin"),
        Collection(today - timedelta(days=1), "Blue bin"),
    ])
    ADAPTERS["greater-cambridge"], orig = fake, ADAPTERS["greater-cambridge"]
    try:
        html = client.get("/area/greater-cambridge/next/42/recycling").text
        assert "in 2 days" in html and (today + timedelta(days=2)).strftime("%a") in html
        assert fake.calls["cols"] == 1
        assert "tomorrow" in client.get("/area/greater-cambridge/next/42/general").text
        assert fake.calls["cols"] == 1
    finally:
        ADAPTERS["greater-cambridge"] = orig


def test_next_collection_fragment_failure_and_bad_input(client):
    ADAPTERS["greater-cambridge"], orig = FakeAdapter(error=AdapterError("down")), ADAPTERS["greater-cambridge"]
    try:
        r = client.get("/area/greater-cambridge/next/42/recycling")
        assert r.status_code == 200 and r.text == ""
    finally:
        ADAPTERS["greater-cambridge"] = orig
    assert client.get("/area/greater-cambridge/next/42/nope").status_code == 404
    assert client.get("/area/hackney/next/42/recycling").status_code == 404


def test_round_can_cover_several_streams(client):
    today = date.today()
    fake = FakeAdapter(collections=[Collection(today + timedelta(days=2), "Recycling")])
    ADAPTERS["cornwall"], orig = fake, ADAPTERS["cornwall"]
    try:
        for stream in ["plastics-metal", "cardboard", "paper", "glass-textiles"]:
            assert "in 2 days" in client.get(f"/area/cornwall/next/42/{stream}").text, stream
        assert client.get("/area/cornwall/next/42/food").text == ""
    finally:
        ADAPTERS["cornwall"] = orig


@responses.activate
def test_bude_postcode_resolves_to_cornwall(client):
    responses.get("https://api.postcodes.io/postcodes/EX238LG", json={"result": {"codes": {"admin_district": "E06000052"}}})
    ADAPTERS["cornwall"], orig = FakeAdapter(addresses=[Address("1", "1 Example Road, Bude")]), ADAPTERS["cornwall"]
    try:
        assert "1 Example Road, Bude" in client.post("/area", data={"postcode": "ex23 8lg"}).text
    finally:
        ADAPTERS["cornwall"] = orig


def test_cornwall_name_has_no_town_suffix(client):
    assert "Cornwall Council" in client.get("/area/cornwall").text
    assert "Bude" not in client.get("/area/cornwall").text.split("<h1>")[1].split("</h1>")[0]


def test_front_page_links_to_council_list_and_each_council(client):
    assert 'href="/councils"' in client.get("/").text
    html = client.get("/councils").text
    for sid in ["bexley", "cardiff", "cornwall", "glasgow", "greater-cambridge", "hackney"]:
        assert f'href="/area/{sid}"' in html
    assert client.get("/area/cardiff").status_code == 200
