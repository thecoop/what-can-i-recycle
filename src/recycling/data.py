from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from .model import Material, Questionnaire, Service

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class DataError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


@dataclass
class Data:
    materials: dict[str, Material]
    questionnaire: Questionnaire
    services: dict[str, Service]
    about_md: str
    warnings: list[str] = field(default_factory=list)
    by_gss: dict[str, Service] = field(default_factory=dict)

    def service_for_gss(self, gss: str) -> Service | None:
        return self.by_gss.get(gss)


def _load_yaml(path: Path, errors: list[str]):
    try:
        with path.open(encoding="utf-8") as f:
            return yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as e:
        errors.append(f"{path.name}: cannot read: {e}")
        return None


def _parse(model, raw, where: str, errors: list[str]):
    try:
        return model.model_validate(raw)
    except ValidationError as e:
        for err in e.errors():
            loc = ".".join(str(p) for p in err["loc"])
            errors.append(f"{where}: {loc}: {err['msg']}")
        return None


def load(data_dir: Path = DEFAULT_DATA_DIR, known_adapters: set[str] | None = None) -> Data:
    errors: list[str] = []
    warnings: list[str] = []

    raw_materials = _load_yaml(data_dir / "materials.yaml", errors) or {}
    materials: dict[str, Material] = {}
    for mid, raw in raw_materials.items():
        m = _parse(Material, raw, f"materials.yaml[{mid}]", errors)
        if m:
            materials[mid] = m

    q_raw = _load_yaml(data_dir / "questionnaire.yaml", errors)
    questionnaire = _parse(Questionnaire, q_raw, "questionnaire.yaml", errors) if q_raw else None

    services: dict[str, Service] = {}
    for path in sorted((data_dir / "services").glob("*.yaml")):
        raw = _load_yaml(path, errors)
        if raw is None:
            continue
        s = _parse(Service, raw, f"services/{path.name}", errors)
        if s:
            if s.id != path.stem:
                errors.append(f"services/{path.name}: id {s.id!r} must match file name")
            services[s.id] = s

    about_path = data_dir / "about.md"
    about_md = about_path.read_text(encoding="utf-8") if about_path.exists() else ""

    if questionnaire:
        _check_questionnaire(questionnaire, materials, errors)
    by_gss = _check_services(services, materials, known_adapters, errors, warnings)

    if errors:
        raise DataError(errors)
    assert questionnaire is not None
    return Data(materials, questionnaire, services, about_md, warnings, by_gss)


def _check_questionnaire(q: Questionnaire, materials: dict[str, Material], errors: list[str]) -> None:
    if q.start not in q.nodes:
        errors.append(f"questionnaire: start node {q.start!r} does not exist")
        return

    for nid, node in q.nodes.items():
        for a in node.answers:
            if a.next is not None and a.next not in q.nodes:
                errors.append(f"questionnaire[{nid}]: answer {a.label!r} -> unknown node {a.next!r}")
            if a.result is not None and a.result not in materials:
                errors.append(f"questionnaire[{nid}]: answer {a.label!r} -> unknown material {a.result!r}")

    # Walk from the start node. A node reachable by two different top-level
    # categories is an error, because the category check below would be ambiguous.
    # Cycles are detected with the DFS stack.
    unreachable = set(q.nodes)
    stack: list[str] = []

    def visit(nid: str, category: str | None) -> None:
        if nid in stack:
            errors.append(f"questionnaire: cycle {' -> '.join(stack + [nid])}")
            return
        unreachable.discard(nid)
        stack.append(nid)
        for a in q.nodes[nid].answers:
            cat = a.category or category
            if a.next is not None and a.next in q.nodes:
                visit(a.next, cat)
            elif a.result in materials and cat is not None and materials[a.result].category != cat:
                errors.append(
                    f"questionnaire[{nid}]: material {a.result!r} has category "
                    f"{materials[a.result].category!r} but sits under branch {cat!r}"
                )
        stack.pop()

    visit(q.start, None)
    for nid in sorted(unreachable):
        errors.append(f"questionnaire: node {nid!r} is unreachable")

    start_node = q.nodes[q.start]
    for a in start_node.answers:
        if a.category is None:
            errors.append(f"questionnaire[{q.start}]: top-level answer {a.label!r} needs a category")


def _check_services(
    services: dict[str, Service],
    materials: dict[str, Material],
    known_adapters: set[str] | None,
    errors: list[str],
    warnings: list[str],
) -> dict[str, Service]:
    by_gss: dict[str, Service] = {}
    gss_re = re.compile(r"^[ENSW]\d{8}$")
    for sid, s in services.items():
        for c in s.councils:
            if not gss_re.match(c.gss):
                errors.append(f"services/{sid}: bad GSS code {c.gss!r}")
            if c.gss in by_gss:
                errors.append(f"services/{sid}: GSS {c.gss} already used by {by_gss[c.gss].id}")
            by_gss[c.gss] = s
        if s.lookup and known_adapters is not None and s.lookup.adapter not in known_adapters:
            errors.append(f"services/{sid}: unknown adapter {s.lookup.adapter!r}")
        for c in s.containers:
            if c.stream not in s.streams:
                errors.append(f"services/{sid}: container {c.name!r} uses unknown stream {c.stream!r}")
            _check_ptypes(sid, f"container {c.name!r}", c.property_types, s.property_types, errors)
        if s.lookup:
            for label in s.lookup.rounds:
                for stream in s.lookup.streams_for(label):
                    if stream not in s.streams:
                        errors.append(f"services/{sid}: round {label!r} maps to unknown stream {stream!r}")
        for mid, rule in s.rules.items():
            if mid not in materials:
                errors.append(f"services/{sid}: rule for unknown material {mid!r}")
            if rule.stream is not None and rule.stream not in s.streams:
                errors.append(f"services/{sid}: rule {mid!r} uses unknown stream {rule.stream!r}")
            if rule.property_types is not None:
                _check_ptypes(sid, f"rule {mid!r}", rule.property_types, s.property_types, errors)
        missing = sorted(set(materials) - set(s.rules))
        if missing:
            warnings.append(f"services/{sid}: no rule for {len(missing)} materials: {', '.join(missing)}")
    return by_gss


def _check_ptypes(sid: str, what: str, used: list[str], allowed: list[str], errors: list[str]) -> None:
    for p in used:
        if p != "all" and p not in allowed:
            errors.append(f"services/{sid}: {what} uses unknown property type {p!r}")
