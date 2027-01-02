"""The Python words available before any rule calls them."""

from __future__ import annotations

import inspect
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from loxodrome import rules
from loxodrome.rules import core
from loxodrome.rules.expectations import Schema
from loxodrome.rules.find import words
from loxodrome.rules.fuzz.maps import GEOMETRY, Record
from loxodrome.rules.load import printed

# Index the author's question too. Leave rule text and its ranking alone.
_ALIASES = {
    "text_contains": "substring includes anywhere string phrase",
    "text_starts_with": "prefix startswith begins beginning string",
    "text_ends_with": "suffix endswith ending string",
    "incoming": "reverse links row order repeats",
    "in_order": "first by id stable sort",
    "reachable": "connected downstream breadth first",
    "own_crossings": "crosses itself self intersection self crossing folds back hairpin",
    "crossings": "intersect intersection touch overlap crossing border",
    "distance_to": "how far apart distance clearance separation",
    "places": "vertices positions",
    "length": "how long along",
    "min": "minimum",
    "max": "maximum",
    "mean": "average",
    "length_before": "along offset chainage",
    "place_along": "offset interpolate",
    "border_distance": "distance edge boundary",
    "border_nearest": "closest edge boundary",
    "near": "closest nearest neighbours neighbors nearby radius",
    "near_if_covered": "neighbours neighbors nearby coverage",
    "near_drawn": "neighbours neighbors nearby surveyed only radius",
    "is_drawn": "drawing geometry plan surveyed has missing optional",
    "nearest": "closest projection",
    "nearest_pin": "display show stable closest equal equally near tie first drawn edge",
    "holds": "contains inside containment",
    "square_meters": "area size",
    "nearest_gap": "width wide clearance narrowest pinch gap sides",
    "paired_gap": "width wide clearance gap sides",
    "height_above": "vertical clearance difference elevation",
    "heights": "slope grade gradient steep steepest rise fall elevation",
    "height_at": "elevation interpolate",
    "change_over": "window windows grade slope rise fall spike bump hollow outlier wrong",
    "swings": "wiggly wiggles pulse pulses rises falls narrowing reversals",
    "max_rate": "steepest slope grade gradient taper",
    "rate_at": "signed slope grade gradient taper",
    "direction_deg": "bearing heading angle",
    "line_direction_deg": "bearing heading bend tangent change",
    "turn_deg": "bend angle corner direction change",
    "vertex_turn_deg": "bend corner angle signed",
    "turns": "bend corner angle signed right left heading change swing sharp sharply sharpest",
    "angle_between": "bearing direction heading opening unsigned smaller meet",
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


def _property_words(field: Record) -> list[str]:
    # For the presence of a plan recommend is_drawn. A known null has no plan.
    if not field["link"] and field["type"] in GEOMETRY:
        return []
    return core.property_words(field["link"], field["reverse_of"] is not None)


def _knows_example(schema: Schema, section: Record) -> bool:
    """Every property tested must qualify. Ordinary reads prove nothing here."""
    tested = section.get("known_properties", ())
    properties = section["properties"]
    for slot in tested:
        if slot >= len(properties):
            return False
        owner, name = properties[slot]
        if "knows" not in _property_words(schema.fields[owner][name]):
            return False
    return bool(tested)


def remember(examples: dict[str, str], schema: Schema, section: Record) -> None:
    """Keep resolved library calls and direct imports of generated measurements."""
    rule = section["rule"]["id"]
    for spelling in words.calls(section):
        if spelling == "Thing.knows" and not _knows_example(schema, section):
            continue
        examples.setdefault(spelling, rule)
    # Generated functions have their own imports, even in older modules.
    # An engine operation can never stand in for a Python library method.
    for site in section["sites"]:
        if site["via"] != "judge":
            continue
        for namespace in ("measure", "word"):
            if namespace in site:
                examples.setdefault(namespace + ":" + site[namespace], rule)


def terms(text: str) -> set[str]:
    """Keep the method between and recognise a count in names and descriptions."""
    text = re.sub(r"\bhow[\s_-]+many\b", "count", text, flags=re.I)
    text = re.sub(r"\bdeep\b", "depth", text, flags=re.I)
    return words.tokens(text) | ({"between"} if re.search(r"\bbetween\b", text, re.I) else set())


# Subjects can qualify a question, but cannot establish a match by
# themselves. A pin can be inside an area. It cannot have a width.
_CONTEXT = terms("which two between along")
_SUBJECTS = {
    "square_meters": "polygon",
    "Line.places": "line",
    "Area.places": "polygon",
    "nearest": "point",
    "nearest_pin": "place line border area drawing kerb distance finding",
    "border_nearest": "point",
    "height_at": "point",
    "holds": "pin place point polygon fence area",
    "distance_to": "pin place point line path polygon area drawing",
    "own_crossings": "path kerb",
    "crossings": "path kerb",
    "turns": "each vertex vertices line path kerb",
    "vertex_turn_deg": "one line path kerb",
    "angle_between": "line kerb",
    "change_over": "height profile surveyed line average fixed",
    "swings": "width height profile line",
    "max_rate": "surveyed line width",
    "rate_at": "surveyed line width",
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
    if query and query == about:
        return 500
    # A shared object is not enough. The declaration must account for the
    # rest of the question too, including an unfamiliar quantity.
    missing = query - direct - about
    if not direct:
        # Custom declarations have no curated synonyms. Look in their
        # description when it accounts for the entire question.
        return int(word.source == "measures/" and not missing and bool(query - _CONTEXT))
    if missing and word.source != "measures/":
        spelling = word.signature.partition("(")[0]
        missing -= terms(_SUBJECTS.get(spelling, _SUBJECTS.get(word.name, "")))
        if word.name == "holds":
            # The pin can come from any other drawing.
            missing -= terms(" ".join(groups["located"]))
        if word.name in {"nearest_gap", "paired_gap"} and direct & {"width", "gap"}:
            # Show both ways to measure a width, with the named one first.
            missing -= terms("paired nearest")
    # "How far along" asks for a length along the line. A straight
    # distance to it cannot answer that question.
    if "far" in query and "along" in missing:
        return 0
    missing -= _CONTEXT
    if missing and not missing <= terms(" ".join(word.kinds)):
        return 0
    return 10 * len(direct) + 3 * len(query & names) + len(query & about)


def search(schema: Schema, text: str, examples: dict[str, str]) -> list[Measurement]:
    """Rank declarations separately from rule hits, even in an empty folder."""
    groups = _groups(schema)
    query = terms(text)
    hits = []
    for word in (*_generated(schema, groups), *_core(groups, examples), *_text(groups)):
        if word.name in {"max_rate", "rate_at"} and query & _SLOPE and word.source == "loxodrome.rules":
            # A rate can also describe a gap, but a slope needs a survey.
            word.kinds = sorted(groups.get("survey", ()))
            if not word.kinds:
                continue
        score = _score(word, text, query, groups) if text else 1
        if score:
            if word.source != "loxodrome.rules":
                if word.source == "kinds.py" and word.name == "nearest_pin":
                    # Keep the warning and the size of the tie on the same line.
                    word.about = " ".join(word.about.split())
                else:
                    word.about = word.about.partition(". ")[0].rstrip(".") + "."
                if word.source == "kinds.py" and word.name == "crossings":
                    word.about += " An overlap includes each drawn position on the shared stretch."
                if word.source == "measures/":
                    word.rule = examples.get("measure:" + word.name)
                else:
                    word.rule = examples.get("kinds." + word.name) or examples.get("word:" + word.name)
            hits.append((score, word))
    # A custom description alone is a fallback. For "every drawn position"
    # prefer places() to a measurement of the drop between positions.
    direct = [hit for hit in hits if hit[0] > 1]
    return [word for _, word in sorted(direct or hits, key=lambda hit: (-hit[0], hit[1].name))]


def _groups(schema: Schema) -> dict[str, set[str]]:
    """Resolve parameter types, including inherited and named drawings."""
    groups: dict[str, set[str]] = {}
    shapes = {"point": "Point", "polygon": "Area"}
    for key, kind in schema.kinds.items():
        name = kind["class"]
        fields = schema.fields[key]
        for group in ("Thing", name, *(schema.kinds[parent]["class"] for parent in kind["is"])):
            groups.setdefault(group, set()).add(name)
        for field in fields.values():
            shape = field["type"]
            if not field["link"] and shape == "str":
                groups.setdefault("str", set()).add(name)
            if field["reverse_of"] is not None:
                groups.setdefault("reverse", set()).add(name)
            for method in _property_words(field):
                groups.setdefault("Thing." + method, set()).add(name)
            if field["link"] or shape not in GEOMETRY:
                continue
            groups.setdefault(shape, set()).add(name)
            groups.setdefault("located", set()).add(name)
            if not field["required"]:
                groups.setdefault("optional_drawing", set()).add(name)
            # Python subclasses inherit the spatial base of their root.
            root = kind["is"][-1] if kind["is"] else key
            if field["owner"] == root and schema.fields[root].keys().isdisjoint(core.PLAN_METHODS):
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
    # Match Layout::angles even in a flat build with no kinds.py or schema.toml.
    units = schema.layout["quantities"].get("Angle", {})
    if (
        units.get("deg") == 1000
        and units.get("mdeg") == 1
        and overrides.isdisjoint({"Turns", "AngleBetween", "VertexTurnDeg", "TurnDeg"})
    ):
        if lines := _kinds(groups, ["Line"]):
            yield Measurement(
                "turns",
                "turns(line: Line) -> list[tuple[Place, Angle]]",
                "Signed turn at each corner of a line, positive to the right.",
                ", ".join(units),
                lines,
                "kinds.py",
            )
        yield Measurement(
            "angle_between",
            "angle_between(before: float, after: float) -> Angle",
            "Smaller unsigned angle between two directions given as bearings in degrees.",
            ", ".join(units),
            _kinds(groups, ["Thing"]),
            "kinds.py",
        )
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
            if not own and name == "nearest_pin":
                # A point gives itself. A thing without geometry has no pin.
                kinds = _kinds(groups, ["located"])
            else:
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


def _text(groups: dict[str, set[str]]) -> Iterator[Measurement]:
    """Show Python syntax for text fields and choices, including inherited ones."""
    kinds = sorted(groups.get("str", ()))
    if not kinds:
        return
    for name, expression, meaning in (
        ("text_contains", "part in text", "Look for an exact substring anywhere in the text."),
        ("text_starts_with", "text.startswith(part)", "Test for an exact prefix at the start of the text."),
        ("text_ends_with", "text.endswith(part)", "Test for an exact suffix at the end of the text."),
    ):
        yield Measurement(name, f"{expression} -> bool", meaning, "none", kinds, "Python")


# Public spellings in the Python rule library.
_METHODS = {
    "Thing": ("written", "links_to", "precedes", "knows"),
    "Point": ("place",),
    "Line": ("start", "end", "places", "length", "nearest"),
    "Area": ("places", "holds", "square_meters"),
    "Ground": ("distance_to",),
    "GeoPoint": ("place",),
    "GeoLine": ("start", "end", "length"),
    "GeoLineZ": ("height_at", "knows_height"),
    "GeoPolygon": ("holds", "square_meters"),
    "Surveyed": ("height_um",),
    "MaybeSurveyed": ("height_um",),
    "Profile": tuple(name for name in vars(rules.Profile) if not name.startswith("_")),
    "ProfileSwing": ("change", "length", "start", "end"),
    "Reading": tuple(name for name in vars(rules.Reading) if not name.startswith("_")),
}
_FUNCTIONS = {
    "incoming": "reverse",
    "in_order": "Thing",
    "reachable": "Thing",
    "line_through": "Place",
    "near": "located",
    "near_drawn": "optional_drawing",
    "is_drawn": "optional_drawing",
    "near_if_covered": "located",
    "nearest_gap": "Line",
    "paired_gap": "Line",
    "height_above": "survey",
    "heights": "survey",
    "logarithm": "Thing",
    "square_root": "Thing",
}
_RECEIVERS = {
    "Ground": ["located"],
    "GeoPoint": ["point"],
    "GeoLine": ["line", "line_z", "line_maybe_z"],
    "GeoLineZ": ["line_z", "line_maybe_z"],
    "GeoPolygon": ["polygon"],
    "Surveyed": ["line_z"],
    "MaybeSurveyed": ["line_maybe_z"],
    "Profile": ["Line"],
    "ProfileSwing": ["Line"],
    "Reading": ["Line"],
}


def _core(groups: dict[str, set[str]], examples: dict[str, str]) -> Iterator[Measurement]:
    for owner, names in {"": tuple(_FUNCTIONS), **_METHODS}.items():
        for name in names:
            spelling = f"{owner}.{name}" if owner else name
            types = _RECEIVERS.get(owner, [owner]) if owner else [_FUNCTIONS[name]]
            if spelling == "Profile.change_over":
                types = ["survey"]
            if owner == "Thing" and name != "precedes":
                types = [spelling]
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
                signature = spelling + str(sig).replace("'", "").replace("collections.abc.", "")
                signature = re.sub(r"loxodrome\.rules\.\w+\.", "", signature)
                signature = (
                    signature.replace("_Side", "Line | Sequence[Line]").replace("_Near", "T").replace("~_T", "T")
                )
            about = (inspect.getdoc(obj) or "").splitlines()[0]
            if owner == "GeoLineZ":
                signature = signature.replace("GeoLineZ.", "survey.")
                surveys = {"line_z": "GeoLineZ", "line_maybe_z": "GeoLineMaybeZ"}
                about += " Use a " + " or ".join(label for shape, label in surveys.items() if shape in groups) + "."
            if name == "incoming":
                about += " Give a reverse list. Sources follow table and row order."
            if name == "knows":
                about += " Skip reverse links."
                if "optional_drawing" in groups:
                    about += " Use is_drawn to check for a plan."
            if name == "heights":
                about += " Use .max_rate() for the steepest absolute slope."
            if spelling == "Profile.change_over":
                about += " For a survey spike use .change_over(a).change_over(a) and pin .beside."
            unit = "none"
            if signature.endswith(("Length", "Profile", "Reading", "list[Reading]", "list[ProfileSwing]")):
                unit = "Length (mm, m)"
            if name in ("max_rate", "rate_at", "share_below"):
                unit = "ratio"
            if name == "height_um":
                unit = "um"
            if name == "square_meters":
                unit = "m²"
            yield Measurement(name, signature, about, unit, kinds, "loxodrome.rules", examples.get(spelling))
