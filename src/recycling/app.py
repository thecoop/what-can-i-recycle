from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import markdown
import requests
from flask import Flask, abort, redirect, render_template, request, url_for
from markupsafe import Markup

from . import location
from .adapters.base import AdapterError, valid_address_id
from .adapters.registry import ADAPTERS
from .cache import address_cache, cached, collection_cache
from .data import DEFAULT_DATA_DIR, Data, load
from .model import POLYMERS, Material, Rule, Service
from .postcodes import council_for_postcode, normalise

log = logging.getLogger(__name__)

ROUTE_TEXT = {
    "stream": "Collected at home",
    "drop-off": "Take it to a drop-off point",
    "general-waste": "General waste",
    "not-accepted": "Cannot be recycled here",
}
WHERE_TEXT = {
    "supermarket": "a supermarket collection point",
    "hwrc": "your local recycling centre (the tip)",
    "bank": "a recycling bank",
}


WHERE_ICON = {"supermarket": "🛒", "hwrc": "🏭", "bank": "🚮"}


def create_app(data_dir: Path = DEFAULT_DATA_DIR) -> Flask:
    app = Flask(__name__)
    data: Data = load(data_dir, known_adapters=set(ADAPTERS))
    for w in data.warnings:
        log.warning(w)
    known = set(data.services)

    def current_location() -> location.Location | None:
        return location.read(request, known)

    def resolve(service: Service, mid: str, ptype: str | None) -> tuple[Rule | None, bool]:
        """Returns (rule, is_general_guidance). Falls back to the material default."""
        rule = service.rules.get(mid)
        if rule and rule.property_types and ptype and ptype not in rule.property_types:
            rule = None
        return rule, rule is None

    def fetch_collections(svc: Service, uprn: str) -> tuple[list, bool]:
        """Cached council lookup. Returns (collections, failed)."""
        adapter = ADAPTERS.get(svc.lookup.adapter) if svc.lookup else None
        if adapter is None:
            return [], True
        try:
            return cached(collection_cache, (svc.id, uprn), lambda: adapter.get_collections(uprn)), False
        except (NotImplementedError, AdapterError) as e:
            log.warning("schedule failed for %s: %s", svc.id, e)
            return [], True

    def pick_ptype(service: Service) -> str | None:
        pt = request.args.get("pt")
        return pt if pt in service.property_types else None

    @app.template_filter("text_on")
    def text_on(colour: str) -> str:
        """Black or white text, whichever contrasts better with the bin colour."""
        c = colour.lstrip("#")
        r, g, b = (int(c[i : i + 2], 16) / 255 for i in (0, 2, 4))
        lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (r, g, b)]
        lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
        return "#111111" if lum > 0.35 else "#ffffff"

    @app.context_processor
    def inject():
        return {
            "site_name": "What Can I Recycle",
            "loc": current_location(),
            "services": data.services,
            "ROUTE_TEXT": ROUTE_TEXT,
            "WHERE_TEXT": WHERE_TEXT,
            "WHERE_ICON": WHERE_ICON,
            "POLYMERS": POLYMERS,
        }

    @app.get("/")
    def index():
        loc = current_location()
        return render_template("index.html", svc=data.services.get(loc.service) if loc else None)

    @app.get("/councils")
    def councils():
        return render_template("councils.html", ordered=sorted(data.services.values(), key=lambda s: s.name))

    @app.post("/area")
    def area_lookup():
        pc = normalise(request.form.get("postcode", ""))
        if pc is None:
            return render_template("index.html", error="That does not look like a UK postcode."), 400
        try:
            area_found = council_for_postcode(pc)
        except requests.RequestException:
            return render_template("index.html", error="Postcode lookup is unavailable. Try again later."), 503
        if area_found is None:
            return render_template("index.html", error="We could not find that postcode."), 404
        svc = data.service_for_gss(area_found.gss)
        if svc is None:
            return render_template(
                "index.html", error=f"{area_found.name} is not supported yet.", unsupported=True
            ), 404

        adapter = ADAPTERS.get(svc.lookup.adapter) if svc.lookup else None
        if adapter:
            try:
                addresses = cached(
                    address_cache, (svc.id, pc), lambda: adapter.find_addresses(pc), (svc.id, "addr", pc)
                )
            except (NotImplementedError, AdapterError) as e:
                log.warning("address lookup failed for %s: %s", svc.id, e)
            else:
                if addresses:
                    return render_template("addresses.html", svc=svc, postcode=pc, addresses=addresses)
        resp = redirect(url_for("area", service=svc.id))
        location.write(resp, location.Location(pc, svc.id))
        return resp

    @app.post("/area/select")
    def area_select():
        pc = normalise(request.form.get("postcode", ""))
        sid = request.form.get("service", "")
        uprn = request.form.get("uprn", "")
        if pc is None or sid not in data.services or not valid_address_id(uprn):
            abort(400)
        resp = redirect(url_for("area", service=sid))
        location.write(resp, location.Location(pc, sid, uprn))
        return resp

    @app.get("/area/<service>")
    def area(service: str):
        svc = data.services.get(service)
        if svc is None:
            abort(404)
        ptype = pick_ptype(svc)
        containers = [
            c for c in svc.containers if ptype is None or "all" in c.property_types or ptype in c.property_types
        ]
        by_stream = {sid: [c for c in containers if c.stream == sid] for sid in svc.streams}
        rules = {}
        for mid, rule in svc.rules.items():
            if rule.property_types and ptype and ptype not in rule.property_types:
                continue
            rules[mid] = rule
        stream_items = {
            sid: sorted(m for m, r in rules.items() if r.route == "stream" and r.stream == sid)
            for sid in svc.streams
        }
        drop_offs = {
            where: sorted(m for m, r in rules.items() if r.route == "drop-off" and r.where == where)
            for where in WHERE_TEXT
        }
        not_accepted = sorted(m for m, r in rules.items() if r.route == "not-accepted")
        loc = current_location()
        uprn = loc.uprn if loc and loc.service == svc.id else None
        return render_template(
            "area.html", svc=svc, ptype=ptype, by_stream=by_stream, stream_items=stream_items,
            drop_offs=drop_offs, not_accepted=not_accepted, materials=data.materials, uprn=uprn,
        )

    @app.get("/area/<service>/schedule/<uprn>")
    def schedule(service: str, uprn: str):
        svc = data.services.get(service)
        if svc is None or not valid_address_id(uprn):
            abort(404)
        collections, failed = fetch_collections(svc, uprn)
        today = date.today()
        all_upcoming = [c for c in collections if c.date >= today]
        upcoming = all_upcoming[:12]
        def colour_for(label: str) -> str | None:
            streams = svc.lookup.streams_for(label) if svc.lookup else []
            return next((k.colour for st in streams for k in svc.containers if k.stream == st), None)

        rows = [(c, colour_for(c.round_label)) for c in upcoming]
        next_by_bin = {}
        for c in all_upcoming:
            next_by_bin.setdefault(c.round_label, c)
        next_up = [(c, colour_for(c.round_label), (c.date - today).days) for c in next_by_bin.values()]
        return render_template("schedule.html", svc=svc, rows=rows, next_up=next_up, failed=failed)

    @app.get("/area/<service>/next/<uprn>/<stream>")
    def next_collection(service: str, uprn: str, stream: str):
        svc = data.services.get(service)
        if svc is None or not valid_address_id(uprn) or stream not in svc.streams or not svc.lookup:
            abort(404)
        labels = {label for label in svc.lookup.rounds if stream in svc.lookup.streams_for(label)}
        collections, failed = fetch_collections(svc, uprn)
        today = date.today()
        dates = sorted(c.date for c in collections if c.round_label in labels and c.date >= today)
        if not dates:
            return ""
        return render_template("next_collection.html", next_date=dates[0], today=today)

    @app.get("/whatisit")
    @app.get("/whatisit/<node>")
    def whatisit(node: str | None = None):
        q = data.questionnaire
        nid = node or q.start
        n = q.nodes.get(nid)
        if n is None:
            abort(404)
        return render_template(
            "question.html", nid=nid, node=n, is_start=nid == q.start, materials=data.materials
        )

    @app.get("/item/<mid>")
    def item(mid: str):
        mat = data.materials.get(mid)
        if mat is None:
            abort(404)
        loc = current_location()
        svc = data.services.get(loc.service) if loc else None
        ptype = pick_ptype(svc) if svc else None
        rule, general = resolve(svc, mid, ptype) if svc else (None, True)
        bins = []
        if svc:
            route = rule.route if rule else mat.default.route
            stream = rule.stream if rule else None
            if route == "general-waste":
                stream = "general"
            if stream:
                bins = [
                    c for c in svc.containers
                    if c.stream == stream and (ptype is None or "all" in c.property_types or ptype in c.property_types)
                ]
        can_next = bool(
            bins and loc and svc and loc.service == svc.id and loc.uprn and svc.lookup
        )
        return render_template(
            "item.html", mid=mid, mat=mat, svc=svc, rule=rule, general=general, ptype=ptype,
            bins=bins, next_uprn=loc.uprn if can_next else None,
        )

    @app.get("/search")
    def search():
        q = request.args.get("q", "").strip().lower()
        results: list[tuple[str, Material]] = []
        if q.isdigit() and len(q) == 1:
            results = [(mid, m) for mid, m in data.materials.items() if int(q) in m.resin_codes]
        elif len(q) >= 2:
            for mid, m in data.materials.items():
                hay = [m.name.lower(), *(s.lower() for s in m.synonyms), *(p.lower() for p in m.polymer_list)]
                if any(q in h for h in hay):
                    results.append((mid, m))
        return render_template("search.html", q=q, results=results[:30])

    @app.post("/forget")
    def forget():
        resp = redirect(url_for("index"))
        location.clear(resp)
        return resp

    @app.get("/about")
    def about():
        html = Markup(markdown.markdown(data.about_md))
        return render_template("about.html", html=html)

    @app.get("/privacy")
    def privacy():
        return render_template("privacy.html")

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("error.html", message="Page not found."), 404

    return app


def wsgi() -> Flask:
    return create_app()
