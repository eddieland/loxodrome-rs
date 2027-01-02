"""Resolve compiled operands against the original layout, without opening a map."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

from loxodrome.rules.errors import SchemaError
from loxodrome.rules.expectations import Schema, possible, selectors
from loxodrome.rules.fuzz.maps import GEOMETRY, Record
from loxodrome.rules.settings import read

_HEIGHT = {"geometry_height", "knows_height", "vertex_height"}
_SEARCH = {
    "near_place",
    "near_thing",
    "near_pair",
    "near_place_drawn",
    "near_place_if_covered",
    "near_thing_drawn",
    "near_thing_if_covered",
}
# Internal bookkeeping, as distinct from operations a rule author can ask for.
_INTERNAL = {
    "why",
    "unknown",
    "name",
    "kind",
    "rule_input",
    "along_budget",
    "along_steps",
    "rule_also",
    "rule_bound",
    "search_bound",
    "number_of",
    "text_of",
    "link_at",
    "link_count",
    "links_to",
    "written",
    "geometry_of",
    "drawing_state",
    "emit",
    "emit_begin",
    "emit_gap",
    "emit_show",
    "precedes",
    "list_at",
    "list_count",
    "list_new",
    "list_add",
}
_WHEN = {"always": 0, "branch": 1, "possible": 2}


@dataclass(frozen=True)
class Use:
    """One reason a rule can match. Property names include the declaring kind."""

    type: str
    name: str
    when: str
    path: tuple[str, ...]
    via: str
    file: str
    line: int | None
    direction: str = ""
    target: str = ""
    on: str = ""
    datum: str = ""


def inventory(schema: Schema) -> list[Use]:
    """The declarations against which to check coverage."""
    result = []
    for kind in schema.kinds.values():
        name = kind["class"]
        for prop in [None, *kind["properties"]]:
            key = name if not prop else name + "." + prop["name"]
            what = "kind" if not prop else "link" if prop["link"] else "field"
            direction = _direction(prop) if prop else ""
            result.append(Use(what, key, "unused", (), "", str(schema.file), schema.lines.get(key), direction))
    return result


def dependencies(schema: Schema, file: Path, section: Record) -> list[Use]:
    """All candidates, including reads the engine performs outside judge."""
    return _Rule(schema, file, section).collect()


def _direction(p: Record) -> str:
    return ("reverse" if p["reverse_of"] else "forward") if p["link"] else ""


def _best(sites: list[Record]) -> Record:
    return min(sites, key=lambda s: _WHEN[s["when"]], default={"when": "possible"})


class _Rule:
    def __init__(self, schema: Schema, file: Path, section: Record) -> None:
        self.schema, self.file, self.section = schema, file, section
        self.rule = section["rule"]
        self.ends = schema.ends(self.rule)
        self.classes = {k: v["class"] for k, v in schema.kinds.items()}
        self.fields: dict[int, list[Record]] = defaultdict(list)
        self.words: dict[str, list[Record]] = defaultdict(list)
        self.measures: dict[str, list[Record]] = defaultdict(list)
        self.roots: list[tuple[str, tuple[str, ...], Record]] = []
        self.found: list[Use] = []

    def add(
        self,
        what: str,
        name: str,
        site: Record,
        path: tuple[str, ...] = (),
        direction: str = "",
        target: str = "",
        on: str = "",
        datum: str = "",
    ) -> None:
        file, line = self.file, site.get("line")
        if site.get("file") and self.file.suffix != ".wasm":
            # DWARF names refer to the private staging tree. Keep the caller's path.
            source = Path(site["file"])
            if source.suffix == ".toml":
                file = source
            elif source.name != file.name:
                file = file.parent.parent / ("rules" if source.parent.name == "rules" else "") / source.name
        if self.file.suffix == ".wasm":
            line = None
        self.found.append(
            Use(what, name, site["when"], path, site.get("via", "judge"), str(file), line, direction, target, on, datum)
        )

    def collect(self) -> list[Use]:
        root = self.ends[0]
        start = (self.classes[root],)
        judged = dict(when="always", via="judgement")
        self.roots.append((root, start, judged))
        self.add("judge", self.classes[root], judged, start)
        self.add("report", self.classes[root], judged, start)
        if link := self.rule.get("link"):
            p = self.schema.fields[root][link]
            self.fields[p["number"]].append(judged)
            self.add("judge", self.classes[p["owner"]] + "." + link, judged, (*start, link))
            self.add("report", self.classes[self.ends[1]], judged, (*start, link))
        self.settings()
        self.operands()
        self.searches()
        self.routes()
        return list(dict.fromkeys(self.found))

    def settings(self) -> None:
        rule = self.rule
        # Resolve locations only. Compiled declarations decide which keys
        # and selectors matter, even when no TOML survives.
        author = read(self.file)
        settings = author.path
        locations = author.locations.copy()
        if self.file.suffix != ".wasm" and settings.is_file():
            for line, raw in enumerate(author.text.splitlines(), 1):
                for key in re.findall(r"(?:^|[,{])\s*(\w+)\s*=", raw.partition("#")[0]):
                    locations.setdefault(key, line)

        def at(key: str, *, shared: bool = False) -> Record:
            file = self.schema.file if shared else settings
            line = self.schema.lines.get("shared." + key) if shared else locations.get(key)
            site = dict(when="possible", via="settings")
            return dict(site, file=str(file), line=line) if line else site

        for limit in [*([rule["limit"]] if "limit" in rule else []), *rule["numbers"], *rule.get("ends", [])]:
            self.add("setting", limit["name"], at(limit["name"]))
            value = limit.get("value")
            if limit.get("of") == "Angle" or (isinstance(value, dict) and value.get("of") == "Angle"):
                self.add("angle", limit["name"], at(limit["name"]))
            if limit["stricter"]:
                self.add("limit", limit["name"], at(limit["name"]))
            if shared := limit.get("shared"):
                self.add("setting", shared, at(shared, shared=True))
        for name in ("severity", "trial", "when", "range", "reach", "horizon"):
            if name in rule:
                self.add("setting", name, at(name))
        for key in sorted(selectors(rule)):
            setting = at(key)
            self.add("setting", key, setting)
            for end in self.ends:
                for kind in sorted(self.schema.below(end)):
                    if p := self.schema.fields[kind].get(key):
                        self.fields[p["number"]].append(setting)
                        if p["link"]:
                            for table in sorted(self.schema.below(p["type"])):
                                if parent := self.schema.parent(table):
                                    self.fields[self.schema.fields[table][parent]["number"]].append(setting)

    def operands(self) -> None:
        section = self.section
        for site in section["sites"]:
            if "measure" in site:
                self.measures[site["measure"]].append(site)
        for name in section.get("measures", {}):
            self.add("measure", name, _best(self.measures[name]))
        for site in section["sites"]:
            if (via := site["via"]) != "judge":
                call = _best(self.measures[via])
                when = max(site["when"], call["when"], key=_WHEN.__getitem__)
                site = call | site | {"when": when}
            if "property" in site:
                owner, name = section["properties"][site["property"]]
                self.fields[self.schema.fields[owner][name]["number"]].append(site)
            if "slot" in site:
                self.fields[site["slot"]].append(site)
            if "word" in site:
                self.words[site["word"]].append(site)

        # Never depend on the availability of a site or a line to include a field.
        for owner, name in section.get("properties", []):
            self.fields.setdefault(self.schema.fields[owner][name]["number"], [])
        for number in section["slots"]:
            if number not in self.schema.slots:
                raise SchemaError(f"{self.file}: unknown property number {number}")
            self.fields.setdefault(number, [])
        unknown = set(section["uncertain"])
        for number, p in self.schema.slots.items():
            if possible(p, unknown):
                self.fields[number].append(dict(when="possible", via="computed operand"))
        for word, sites in self.words.items():
            if word in {"text_contains", "text_starts_with", "text_ends_with"}:
                self.add("text", word.removeprefix("text_"), _best(sites))
            elif word not in _INTERNAL | _SEARCH:
                self.add("measure", word, _best(sites))
            if word == "along_change":
                self.add("measure", "change_over", _best(sites) | {"via": word})
            if word in {"direction_deg", "line_direction_deg", "turn_deg", "vertex_turn_deg"}:
                self.add("angle", word, _best(sites))

        if vertices := self.words.get("vertex_turn_deg"):
            self.add("measure", "turns", _best(vertices) | {"when": "possible", "via": "vertex_turn_deg"})

        # Like profiles, generated helpers share core calls with hand-written rules.
        if turns := self.words.get("turn_deg"):
            use = _best(turns) | {"when": "possible", "via": "turn_deg"}
            self.add("measure", "angle_between", use)
            if {"direction_deg", "position_count", "place_on"} <= self.words.keys():
                self.add("measure", "turns", use)

    def searches(self) -> None:
        kinds = self.section.get("kinds", [])
        tables = self.schema.searched(self.section["search"])
        for word in sorted(self.words.keys() & _SEARCH):
            for site in self.words[word]:
                name = word.replace("_thing", "").replace("_place", "")
                if site.get("target") is not None:
                    targets = [kinds[site["target"]]]
                elif tables and "near" not in self.section["uncertain"]:
                    targets = sorted(tables)
                    site = site | {"when": "possible"}
                else:
                    targets = sorted(
                        k
                        for k in self.schema.tables
                        if any(p["type"] in GEOMETRY for p in self.schema.fields[k].values())
                    )
                    site = site | {"via": "computed target", "when": "possible"}
                for kind in targets:
                    path = (self.classes[self.ends[0]], f"{name}({self.classes[kind]})")
                    self.add("search", name, site, path, target=self.classes[kind])
                    self.roots.append((kind, path, site))

    def routes(self) -> None:
        # Breadth first, so that cycles have a finite explanation. Keep separate
        # routes to a field when the owner can also be the judged thing.
        schema = self.schema
        paths: dict[str, list[tuple[str, ...]]] = defaultdict(list)
        todo = deque(self.roots)
        seen: set[tuple[str, str]] = set()
        while todo:
            kind, path, site = todo.popleft()
            if (kind, path[-1]) in seen:
                continue
            seen.add((kind, path[-1]))
            paths[kind].append(path)
            self.add("kind", self.classes[kind], site, path)
            for num, sites in self.fields.items():
                p = schema.slots[num]
                if p["link"] and schema.below(kind) & schema.below(p["owner"]):
                    todo.append((p["type"], (*path, p["name"]), _best(sites)))

        scope = set(self.section.get("kinds", []))
        for measure in self.measures:
            scope.update(schema.measured(measure))
        scope.update(schema.slots[n]["owner"] for n in self.fields)
        for kind in sorted(scope):
            if not any(schema.below(k) & schema.below(kind) for k in paths):
                paths[kind].append((self.classes[kind],))
                self.add("kind", self.classes[kind], dict(when="possible", via="compiled kind"))

        for kind in paths:
            # An inherited judgement can use a drawing introduced on a
            # concrete table. Neither the default pin nor owner methods
            # necessarily import a property global.
            for table in sorted(schema.below(kind)):
                for p in schema.fields[table].values():
                    if p["type"] in GEOMETRY and p["number"] not in self.fields:
                        self.fields[p["number"]].append(dict(when="possible", via="drawing or pin"))
        self.reports(paths)
        self.profiles()

        for number, sites in self.fields.items():
            prop = schema.slots[number]
            owner = prop["owner"]
            name = self.classes[owner] + "." + prop["name"]
            receivers = [
                (k, path) for k, ways in paths.items() if schema.below(k) & schema.below(owner) for path in ways
            ]
            for k, path in receivers:
                on = self.classes[k]
                site = _best(sites)
                if len(receivers) > 1:
                    site = site | {"when": "possible"}
                full = (*path, prop["name"])
                if prop["link"]:
                    target = self.classes[prop["type"]]
                    self.add("link", name, site, full, _direction(prop), target, on)
                    if reverse := prop["reverse_of"]:
                        self.add("link", target + "." + reverse, site, full, "reverse", self.classes[owner])
                else:
                    self.add("field", name, site, full, on=on)
                    if prop["type"] in GEOMETRY:
                        self.add("geometry", prop["type"], site, full)
                        if prop.get("datum"):
                            for word in sorted(self.words.keys() & _HEIGHT):
                                height = _best(self.words[word])
                                if len(receivers) > 1:
                                    height = height | {"when": "possible"}
                                self.add("height", name, height, full, on=on, datum=prop["datum"])

    def profiles(self) -> None:
        # All four operations compile to the same call. The selector may
        # be computed, so keep the possible names and require a survey for Z.
        if not (sites := self.words.get("along_open")):
            return
        site = _best(sites) | {"when": "possible", "via": "along_open"}
        for name in ("nearest_gap", "paired_gap"):
            self.add("measure", name, site)
        if any(self.schema.slots[n].get("datum") for n in self.fields):
            for name in ("heights", "height_above"):
                self.add("measure", name, site)
            self.words["geometry_height"].append(site)

    def reports(self, paths: dict[str, list[tuple[str, ...]]]) -> None:
        for word in ("emit", "name"):
            calls = self.words.get(word) or (self.words.get("emit_begin") if word == "emit" else None)
            if not calls:
                continue
            targets = {k for op, k in self.section.get("reports", []) if op == word}
            site = _best(calls) | {"via": word}
            if not targets or not targets <= self.classes.keys():
                # Native modules and older builds only have the operation.
                targets = set(paths)
                site["when"] = "possible"
            for target in sorted(targets):
                if target in self.ends:
                    continue
                routes = [
                    path
                    for kind, ways in paths.items()
                    if self.schema.below(kind) & self.schema.below(target)
                    for path in ways
                ]
                self.add("report", self.classes[target], site, routes[0] if routes else (self.classes[target],))
