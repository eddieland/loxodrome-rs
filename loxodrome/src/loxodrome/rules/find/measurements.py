"""The Python words available before any rule calls them."""

from __future__ import annotations

import ast
import inspect
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from loxodrome import rules
from loxodrome.rules.expectations import Schema
from loxodrome.rules.find import words
from loxodrome.rules.find.uses import Use
from loxodrome.rules.fuzz.maps import GEOMETRY, Record
from loxodrome.rules.load import printed

# Index the author's question too. Leave rule text and its ranking alone.
_ALIASES = {
    "own_crossings": "crosses itself self intersection self crossing folds back hairpin",
    "crossings": "intersect intersection touch overlap crossing border",
    "distance_to": "how far apart distance clearance separation",
    "length": "how long along",
    "length_before": "along offset chainage",
    "place_along": "offset interpolate",
    "border_distance": "distance edge boundary",
    "border_nearest": "closest edge boundary",
    "near": "closest nearest neighbours neighbors nearby radius",
    "near_if_covered": "neighbours neighbors nearby coverage",
    "nearest": "closest projection",
    "holds": "contains inside containment",
    "square_meters": "area size",
    "nearest_gap": "width wide clearance narrowest pinch gap sides",
    "paired_gap": "width wide clearance gap sides",
    "height_above": "vertical clearance difference elevation",
    "heights": "slope grade gradient steep steepest rise fall elevation",
    "height_at": "elevation interpolate",
    "max_rate": "steepest slope grade gradient",
    "rate_at": "signed slope grade gradient",
    "direction_deg": "bearing heading angle",
    "line_direction_deg": "bearing heading bend tangent change",
    "turn_deg": "bend angle corner direction change",
    "left_of": "side lateral offset",
    "between": "section stretch offsets slice",
}


@dataclass
class Measurement:
    """One Python spelling, with an example from the searched build if known."""

    name: str
    signature: str
    about: str
    unit: str
    kinds: list[str]
    source: str
    rule: str | None = None


# These operations have several Python spellings. Only credit a particular
# one when the source at the compiled call site tells us which it was.
_SHARED = {
    "along_open": "nearest_gap paired_gap heights height_above",
    "along_slice": "Profile.between Profile.first Profile.trim Profile.up_to",
    "along_stat": "Profile.mean Profile.max_rate Profile.share_below Profile.rate_at Profile.length",
    "along_read": "Profile.min Profile.max Profile.at",
    "reading_length": "Reading.value Reading.after",
    "reading_place": "Reading.at Reading.beside",
    "place_on": "Line.start Line.end Point.place",
    "property": "Thing.knows",
    "geometry_vertex": "GeoLine.start GeoLine.end GeoPoint.place",
}


def remember(examples: dict[str, str], file: Path, section: Record, facts: list[Use]) -> None:
    """Credit compiled calls, never a mention in a comment, import or example."""
    rule = section["rule"]["id"]
    shapes = {u.name for u in facts if u.type == "geometry"}
    lines: dict[int, set[str]] = {}
    for site in section["sites"]:
        if site["via"] != "judge":
            continue
        if "measure" in site:
            examples.setdefault("measure:" + site["measure"], rule)
            continue
        op = "property" if "property" in site else site.get("word")
        if not op:
            continue
        # A shared operation proves a method only if the rule can reach
        # just one of its receiver types.
        if op == "vertex_height":
            surveys = shapes & {"line_z", "line_maybe_z"}
            if len(surveys) == 1:
                owner = "Surveyed" if "line_z" in surveys else "MaybeSurveyed"
                examples.setdefault(owner + ".height_um", rule)
        elif op == "position_count":
            line = any(shape.startswith("line") for shape in shapes)
            if line != ("polygon" in shapes):
                examples.setdefault("Line.places" if line else "Area.places", rule)
        else:
            examples.setdefault(op, rule)
        if op in _SHARED and file.suffix == ".py" and Path(site.get("file", "")).name == file.name:
            lines.setdefault(site["line"], set()).update(_SHARED[op].split())
    if not lines:
        return
    for node in ast.walk(ast.parse(file.read_bytes())):
        if isinstance(node, ast.Call):
            call = node.func
        elif isinstance(node, ast.Attribute):
            call = node
        else:
            continue
        for spelling in lines.get(node.lineno, ()):
            if spelling.startswith("Reading.") != isinstance(node, ast.Attribute):
                continue
            name = spelling.rpartition(".")[2]
            if (isinstance(call, ast.Name) and call.id == name) or (
                isinstance(call, ast.Attribute) and call.attr == name
            ):
                examples.setdefault(spelling, rule)


def terms(text: str) -> set[str]:
    """Keep the method between and recognise a count in names and descriptions."""
    text = re.sub(r"\bhow[\s_-]+many\b", "count", text, flags=re.I)
    text = re.sub(r"\bdeep\b", "depth", text, flags=re.I)
    return words.tokens(text) | ({"between"} if re.search(r"\bbetween\b", text, re.I) else set())


# Subjects can qualify a question, but cannot establish a match by
# themselves. A pin can be inside an area. It cannot have a width.
_CONTEXT = terms("which two between along")
_SUBJECTS = {
    "holds": "pin place point polygon fence area",
    "distance_to": "pin place point line path polygon area drawing",
    "own_crossings": "path kerb",
    "crossings": "path kerb",
    "max_rate": "surveyed line",
    "rate_at": "surveyed line",
}
_SLOPE = terms("slope grade gradient steepest")


def _score(word: Measurement, text: str, query: set[str], groups: dict[str, set[str]]) -> int:
    if text.casefold() in (word.name, word.signature.partition("(")[0].casefold()):
        return 1000
    aliases = "" if word.source == "measures/" else _ALIASES.get(word.name, "")
    names = terms(word.name)
    meaning = terms(aliases)
    direct = query & (names | meaning)
    about = terms(word.about.partition(". ")[0])
    # A shared object is not enough. The declaration must account for the
    # rest of the question too, including an unfamiliar quantity.
    missing = query - direct - about
    if not direct:
        # Custom declarations have no curated synonyms. Look in their
        # description when it accounts for the entire question.
        return int(word.source == "measures/" and not missing and bool(query - _CONTEXT))
    if missing and word.source != "measures/":
        missing -= terms(_SUBJECTS.get(word.name, ""))
        if word.name == "holds":
            # The pin can come from any other drawing.
            missing -= terms(" ".join(groups["located"]))
        if word.name in {"nearest_gap", "paired_gap"} and direct & {"width", "gap"}:
            # Show both ways to measure a width, with the named one first.
            missing -= terms("paired nearest")
    missing -= _CONTEXT
    if missing and not missing <= terms(" ".join(word.kinds)):
        return 0
    return 10 * len(direct) + 3 * len(query & names) + len(query & about)


def search(schema: Schema, text: str, examples: dict[str, str]) -> list[Measurement]:
    """Rank declarations separately from rule hits, even in an empty folder."""
    groups = _groups(schema)
    query = terms(text)
    hits = []
    for word in (*_generated(schema, groups), *_core(groups, examples)):
        if word.name in {"max_rate", "rate_at"} and query & _SLOPE and word.source == "loxodrome.rules":
            # A rate can also describe a gap, but a slope needs a survey.
            word.kinds = sorted(groups.get("survey", ()))
            if not word.kinds:
                continue
        score = _score(word, text, query, groups) if text else 1
        if score:
            if word.source != "loxodrome.rules":
                word.about = word.about.partition(". ")[0].rstrip(".") + "."
                if word.source == "kinds.py" and word.name == "crossings":
                    word.about += " An overlap includes each drawn position on the shared stretch."
                word.rule = examples.get(("measure:" if word.source == "measures/" else "") + word.name)
            hits.append((score, word))
    return [word for _, word in sorted(hits, key=lambda hit: (-hit[0], hit[1].name))]


# A field with a method's name keeps the named drawing but hides the
# owner-level shortcuts, as in Kind::spatial_base.
_PLAN_METHODS = {"place", "length", "start", "end", "places", "nearest", "distance_to", "holds", "square_meters"}


def _groups(schema: Schema) -> dict[str, set[str]]:
    """Resolve parameter types, including inherited and named drawings."""
    groups: dict[str, set[str]] = {}
    shapes = {"point": "Point", "polygon": "Area"}
    for key, kind in schema.kinds.items():
        name = kind["class"]
        fields = schema.fields[key]
        for group in ("Thing", name, *(schema.kinds[parent]["class"] for parent in kind["is"])):
            groups.setdefault(group, set()).add(name)
        if fields:
            groups.setdefault("properties", set()).add(name)
        for field in fields.values():
            if field["link"]:
                groups.setdefault("links", set()).add(name)
                if field["link"] == "several" and not field["reverse_of"]:
                    groups.setdefault("forward lists", set()).add(name)
            shape = field["type"]
            if shape not in GEOMETRY:
                continue
            groups.setdefault(shape, set()).add(name)
            groups.setdefault("located", set()).add(name)
            # Python subclasses inherit the spatial base of their root.
            root = kind["is"][-1] if kind["is"] else key
            if field["required"] and field["owner"] == root and not schema.fields[root].keys() & _PLAN_METHODS:
                groups.setdefault(shapes.get(shape, "Line"), set()).add(name)
                groups.setdefault("Place", set()).add(name)
                if field.get("datum"):
                    groups.setdefault("survey", set()).add(name)
    return groups


def _kinds(groups: dict[str, set[str]], types: Iterable[str]) -> list[str]:
    return sorted({kind for key in types for kind in groups.get(key, ())})


def _scalar(held: str | Record) -> str:
    return held if isinstance(held, str) else str(held["list"])


def _annotation(held: str | Record, collection: str) -> str:
    name = _scalar(held)
    value = {"number": "float", "whole number": "int", "yes or no": "bool"}.get(name, name)
    return value if isinstance(held, str) else f"{collection}[{value}]"


def _generated(schema: Schema, groups: dict[str, set[str]]) -> Iterator[Measurement]:
    # The compiled layout carries custom declarations. Engine words are
    # embedded in the wheel, outside the layout and its digest.
    engine = json.loads(printed("engine", schema.file))["measures"]
    custom = schema.layout["measures"]
    overrides = {name.title().replace("_", "") for name in custom}
    scalars = {"number", "whole number", "yes or no", *schema.layout["quantities"]}
    for name, declaration in (engine | custom).items():
        own = name in custom
        if not own and name.title().replace("_", "") in overrides:
            continue
        takes = declaration["takes"]
        arguments = ", ".join(
            f"{arg}: {_annotation(held, 'Iterable')}" for arg, held in zip(declaration["names"], takes, strict=True)
        )
        gives = declaration["gives"]
        result = _annotation(gives, "list") + (" | None" if declaration["may_be_none"] else "")
        types = {_scalar(t) for t in takes} - scalars
        if not own and name in ("crossings", "own_crossings"):
            # These take Thing, including a named line or polygon without
            # owner-level shortcuts. A point alone cannot cross anything.
            kinds = _kinds(groups, ["line", "line_z", "line_maybe_z", "polygon"])
        else:
            if not types <= groups.keys():
                continue
            # Report the main arguments, not every source of an auxiliary pin.
            kinds = _kinds(groups, types - {"Place"} or types or {"Thing"})
        if not kinds:
            continue
        units = schema.layout["quantities"].get(_scalar(gives), {})
        unit = "deg" if not own and name.endswith("_deg") else ", ".join(units) or "none"
        yield Measurement(
            name,
            f"{name}({arguments}) -> {result}",
            declaration["about"],
            unit,
            kinds,
            "measures/" if own else "kinds.py",
        )


# Public Python spellings and the operations that prove a call in a module.
# Several methods share an operation. Never claim one from the opcode alone.
_METHODS = {
    "Thing": {"written": "written", "links_to": "links_to", "precedes": "precedes", "knows": ""},
    "Point": {"place": ""},
    "Line": {"start": "", "end": "", "places": "", "length": "line_length", "nearest": "line_nearest"},
    "Area": {"places": "", "holds": "area_holds", "square_meters": "area_size"},
    "Ground": {"distance_to": "place_distance distance_to_thing thing_distance"},
    "GeoPoint": {"place": ""},
    "GeoLine": {"start": "", "end": "", "length": "geometry_length"},
    "GeoLineZ": {"height_at": "geometry_height", "knows_height": "knows_height"},
    "GeoPolygon": {"holds": "geometry_holds", "square_meters": "geometry_size"},
    "Surveyed": {"height_um": ""},
    "MaybeSurveyed": {"height_um": ""},
    "Profile": {
        name: "along_walk" if name == "readings" else "" for name in vars(rules.Profile) if not name.startswith("_")
    },
    "Reading": {name: "" for name in vars(rules.Reading) if not name.startswith("_")},
}
_FUNCTIONS = {
    "near": "located",
    "near_if_covered": "located",
    "nearest_gap": "Line",
    "paired_gap": "Line",
    "height_above": "survey",
    "heights": "survey",
    "logarithm": "Thing",
    "square_root": "Thing",
}
_RECEIVERS = {
    "Thing.knows": ["properties"],
    "Thing.written": ["forward lists"],
    "Thing.links_to": ["links"],
    "Ground": ["located"],
    "GeoPoint": ["point"],
    "GeoLine": ["line", "line_z", "line_maybe_z"],
    "GeoLineZ": ["line_z", "line_maybe_z"],
    "GeoPolygon": ["polygon"],
    "Surveyed": ["line_z"],
    "MaybeSurveyed": ["line_maybe_z"],
    "Profile": ["Line"],
    "Reading": ["Line"],
}


def _core(groups: dict[str, set[str]], examples: dict[str, str]) -> Iterator[Measurement]:
    for owner, operations in {"": dict.fromkeys(_FUNCTIONS, ""), **_METHODS}.items():
        for name, ops in operations.items():
            if name == "near":
                ops = "near_place near_thing"
            elif name == "near_if_covered":
                ops = "near_place_if_covered near_thing_if_covered"
            spelling = f"{owner}.{name}" if owner else name
            types = _RECEIVERS.get(spelling, _RECEIVERS.get(owner, [owner])) if owner else [_FUNCTIONS[name]]
            kinds = _kinds(groups, types)
            if not kinds:
                continue
            obj = getattr(getattr(rules, owner) if owner else rules, name)
            if isinstance(obj, property):
                assert obj.fget is not None
                signature = f"{spelling}: {inspect.signature(obj.fget).return_annotation}"
            else:
                sig = inspect.signature(obj)
                if owner:
                    sig = sig.replace(parameters=list(sig.parameters.values())[1:])
                signature = spelling + str(sig).replace("'", "")
                signature = re.sub(r"loxodrome\.rules\.\w+\.", "", signature)
                signature = signature.replace("_Side", "Line | Sequence[Line]").replace("_Near", "T")
            about = (inspect.getdoc(obj) or "").splitlines()[0]
            if owner == "GeoLineZ":
                signature = signature.replace("GeoLineZ.", "survey.")
                surveys = {"line_z": "GeoLineZ", "line_maybe_z": "GeoLineMaybeZ"}
                about += " Use a " + " or ".join(label for shape, label in surveys.items() if shape in groups) + "."
            if name == "heights":
                about += " Use .max_rate() for the steepest absolute slope."
            unit = "none"
            if signature.endswith(("Length", "Profile", "Reading", "list[Reading]")):
                unit = "Length (mm, m)"
            if name in ("max_rate", "rate_at", "share_below"):
                unit = "ratio"
            if name == "height_um":
                unit = "um"
            if name == "square_meters":
                unit = "m²"
            rule = next((examples[op] for op in ops.split() if op in examples), examples.get(spelling))
            yield Measurement(name, signature, about, unit, kinds, "loxodrome.rules", rule)
