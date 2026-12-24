from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CATEGORIES = ("paper", "plastic", "tin", "glass", "batteries", "food", "garden-waste", "other")
Category = Literal["paper", "plastic", "tin", "glass", "batteries", "food", "garden-waste", "other"]

POLYMERS: dict[str, tuple[int, str]] = {
    "PET": (1, "Polyethylene terephthalate"),
    "HDPE": (2, "High-density polyethylene"),
    "PVC": (3, "Polyvinyl chloride"),
    "LDPE": (4, "Low-density polyethylene"),
    "PP": (5, "Polypropylene"),
    "PS": (6, "Polystyrene"),
    "OTHER": (7, "Other plastics"),
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Default(Strict):
    route: Literal["stream", "drop-off", "general-waste", "not-accepted"]
    where: Literal["supermarket", "hwrc", "bank"] | None = None
    note: str = ""

    @model_validator(mode="after")
    def _where_needed(self) -> Default:
        if self.route == "drop-off" and self.where is None:
            raise ValueError("drop-off route needs 'where'")
        return self


class Material(Strict):
    name: str
    category: Category
    icon: str | None = None
    polymer: str | list[str] | None = None
    synonyms: list[str] = Field(default_factory=list)
    default: Default

    @model_validator(mode="after")
    def _polymer_only_plastic(self) -> Material:
        if self.polymer is not None:
            if self.category != "plastic":
                raise ValueError("polymer is only valid for plastic materials")
            for p in self.polymer_list:
                if p not in POLYMERS:
                    raise ValueError(f"unknown polymer {p!r}; expected one of {list(POLYMERS)}")
        return self

    @property
    def polymer_list(self) -> list[str]:
        if self.polymer is None:
            return []
        return [self.polymer] if isinstance(self.polymer, str) else list(self.polymer)

    @property
    def resin_codes(self) -> list[int]:
        return [POLYMERS[p][0] for p in self.polymer_list]


class Answer(Strict):
    label: str
    icon: str | None = None
    next: str | None = None
    result: str | None = None
    category: Category | None = None

    @model_validator(mode="after")
    def _one_target(self) -> Answer:
        if (self.next is None) == (self.result is None):
            raise ValueError("answer needs exactly one of 'next' or 'result'")
        return self


class Node(Strict):
    question: str
    help: str = ""
    answers: list[Answer] = Field(min_length=1)


class Questionnaire(Strict):
    start: str
    nodes: dict[str, Node]


class CouncilRef(Strict):
    gss: str
    name: str


class Links(Strict):
    bin_day: str
    a_to_z: str | None = None
    hwrc: str | None = None


class Lookup(Strict):
    adapter: str
    # Adapter round label -> stream id, or a list when one round empties several containers.
    rounds: dict[str, str | list[str]] = Field(default_factory=dict)

    def streams_for(self, label: str) -> list[str]:
        v = self.rounds.get(label)
        return [] if v is None else [v] if isinstance(v, str) else list(v)


class Stream(Strict):
    name: str
    description: str = ""


class Container(Strict):
    stream: str
    name: str
    colour: str = "#888888"
    property_types: list[str] = Field(default_factory=lambda: ["all"])
    note: str = ""


class Rule(Strict):
    route: Literal["stream", "drop-off", "general-waste", "not-accepted"]
    stream: str | None = None
    where: Literal["supermarket", "hwrc", "bank"] | None = None
    note: str = ""
    source: str | None = None
    property_types: list[str] | None = None

    @model_validator(mode="after")
    def _fields_match_route(self) -> Rule:
        if self.route == "stream" and self.stream is None:
            raise ValueError("stream route needs 'stream'")
        if self.route == "drop-off" and self.where is None:
            raise ValueError("drop-off route needs 'where'")
        return self


class Service(Strict):
    id: str
    name: str
    last_checked: date
    councils: list[CouncilRef]
    links: Links
    lookup: Lookup | None = None
    property_types: list[str] = Field(default_factory=lambda: ["all"])
    streams: dict[str, Stream]
    containers: list[Container]
    rules: dict[str, Rule]
    notes: list[str] = Field(default_factory=list)
