"""Compare declarations from the old build with a proposed schema. Never bind a module to the proposal."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import build, core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.fuzz.maps import GEOMETRY, Record
from loxodrome.rules.load import printed

_FITS = "FITS"
_LOOK = "LOOK AT IT"
_EDIT = "BUILD AGAIN CANNOT HELP"
_BLIND = (
    "Cannot see new meanings in unchanged words, external profiles or every computed read. Rebuild and test every rule."
)


def run(old: Path, new: Path, as_json: bool) -> int:
    """Check the old folder's rules, or just the data when given a schema file."""
    before, after = _Schema("OLD", old), _Schema("NEW", new)
    files = build._rules(old, modules=True) if old.is_dir() else []
    reports: dict[str, Record] = {}
    inputs: dict[Path, tuple[str, list[bytes]]] = {}
    with TemporaryDirectory(prefix="lox_change_") as work:
        builds = Builds(Path(work))
        for file in files:
            # A settings file identifies a rule among helpers and unfinished sources.
            if file.suffix != ".wasm" and not file.with_suffix(".toml").is_file():
                continue
            try:
                # Source declarations can print. Keep stdout for the complete report.
                use = _package(file)
                with redirect_stdout(sys.stderr):
                    module = builds.module(file, use=use)
                folder = old if file.suffix == ".wasm" else builds.root / use
                if folder not in inputs:
                    layout = printed("layout", folder / "schema.toml")
                    measures = [p.read_bytes() for p in sorted((folder / "measures").glob("*.wasm"))]
                    inputs[folder] = layout, measures
                layout, measures = inputs[folder]
                section = json.loads(core.expectations(layout, module, measures))
                report = _Rule(before, after, section).check()
            except (SyntaxError, ValueError, subprocess.CalledProcessError, SchemaError) as error:
                raise SchemaError(f"{file}: {error}") from None
            name = report["id"]
            if name in reports:
                raise SchemaError(f"two rules are called {name}")
            reports[name] = report
    if files and not reports:
        raise SchemaError(f"{old / 'rules'} has sources but no matching rule settings (.toml)")
    rules = [reports[key] for key in sorted(reports)]
    data = _data(before, after)
    if as_json:
        print(json.dumps(dict(rules=rules, data=data, limitations=_BLIND), ensure_ascii=False))
    else:
        for rule in rules:
            heading = f"{rule['status']}  {rule['id']}"
            for reason in rule["reasons"]:
                print(f"{heading}  {_text(reason)}")
                heading = " "
        print("Data" if data else "No loader changes.")
        for change in data:
            print("  " + _text(change))
        print(_BLIND)
    return int(any(r["status"] == _EDIT for r in rules) or any(d["action"] in {"give", "refuse"} for d in data))


def _package(file: Path) -> Path:
    """Stage a copy of OLD at the import path the author used, even in a temporary checkout."""
    if file.suffix == ".py":
        for node in ast.parse(file.read_bytes(), filename=str(file)).body:
            if isinstance(node, ast.ImportFrom) and node.module:
                *package, name = node.module.split(".")
                if name == "kinds":
                    return Path(*package)
        return Path(".")
    return Path(file.parent.parent.resolve().name)


def _text(note: Record) -> str:
    return f"{note['schema']}:{note['line']}  {note['reason']}"


class _Schema:
    def __init__(self, side: str, path: Path) -> None:
        source = json.loads(printed("source", path / "schema.toml" if path.is_dir() else path))
        self.side = side
        self.lines: dict[str, int] = source["lines"]
        self.layout: Record = source["layout"]
        self.kinds: dict[str, Record] = {k["name"]: k for k in self.layout["kinds"]}
        self.tables = {name for name, k in self.kinds.items() if k["number"] is not None}
        self.slots: dict[int, Record] = {}
        self.fields: dict[str, dict[str, Record]] = {}
        for name, kind in self.kinds.items():
            fields = self.fields[kind["is"][0]].copy() if kind["is"] else {}
            for p in kind["properties"]:
                fields[p["name"]] = self.slots[p["number"]] = dict(p, owner=name)
            self.fields[name] = fields

    def below(self, kind: str) -> set[str]:
        return {k for k in self.tables if k == kind or kind in self.kinds[k]["is"]}

    def parent(self, kind: str) -> str | None:
        for name, p in self.fields.get(kind, {}).items():
            if p["link"] == "one" and kind in self.below(p["type"]):
                return name
        return None

    def at(self, key: str, part: str, reason: str) -> Record:
        kind, dot, name = key.partition(".")
        if kind in self.kinds:
            key = self.kinds[kind]["class"] + dot + name
        line = self.lines.get(f"{key}.{part}", self.lines.get(key, 1))
        return dict(schema=self.side, line=line, subject=key, attribute=part, reason=reason)


def _column(p: Record) -> str:
    return f"{p['owner']}.{p['name']}"


def _type(p: Record) -> str:
    if p["link"]:
        if p["reverse_of"]:
            return f"reverse of {p['type']}.{p['reverse_of']}"
        return ("one link to " if p["link"] == "one" else "several links to ") + str(p["type"])
    if p["choices"]:
        return "choice"
    return {"int": "whole number", "float": "number", "bool": "yes or no", "str": "text"}.get(p["type"], str(p["type"]))


def _part(p: Record) -> str:
    return {"one": "link", "several": "links"}.get(p["link"], "choice" if p["choices"] else "holds")


class _Rule:
    def __init__(self, old: _Schema, new: _Schema, section: Record) -> None:
        self.old, self.new, self.section = old, new, section
        self.rule = section["rule"]
        self.notes: list[Record] = []
        self.status = _FITS
        self.scope: set[str] = set()
        self.columns: set[str] = set()
        self.units: set[tuple[str, str]] = set()

    def note(self, place: Record, *, edit: bool = False) -> None:
        if place not in self.notes:
            self.notes.append(place)
        if edit or self.status == _FITS:
            self.status = _EDIT if edit else _LOOK

    def check(self) -> Record:
        self.units.update((q, u) for q, u in self.section.get("units", []))
        rule, section = self.rule, self.section
        subject = rule["kind"]
        ends = [subject]
        if link := rule.get("link"):
            self.read(subject, link)
            ends.append(self.old.fields[subject][link]["type"])
        self.scope.update(ends)
        self.scope.update(section.get("kinds", []))
        if search := section.get("search"):
            tables = {k for k in self.old.tables if self.old.kinds[k]["number"] in search}
            covered = {k for k in self.old.kinds if self.old.below(k) <= tables}
            self.scope.update(k for k in covered if not covered.intersection(self.old.kinds[k]["is"]))
        self.limits(ends)
        for owner, name in section.get("properties", []):
            self.read(owner, name)
        for name in section.get("measures", {}):
            self.measure(name)
        for slot in section["slots"]:
            if slot not in self.old.slots:
                raise SchemaError(f"unknown property number {slot} in {rule['id']}")
            p = self.old.slots[slot]
            if "nearest_unlinked" in section.get("reads", []) and p["link"] == "several":
                self.scope.add(p["owner"])
            self.read(p["owner"], p["name"])
        for kind in sorted(self.scope):
            self.cover(kind)
        self.examples()
        for quantity, unit in sorted(self.units):
            self.conversion(quantity, unit)
        self.uncertain()
        if not self.notes:
            self.notes.append(self.new.at(subject, "", "Nothing it reads changed."))
        return dict(id=rule["id"], status=self.status, reasons=self.notes)

    def uncertain(self) -> None:
        # An embedded number computed at run time identifies no single column.
        # Only report changed candidates, and never claim a definite read.
        words = set(self.section["uncertain"])
        if not words:
            return
        old, new = self.old, self.new
        if "near" in words or "nearest_unlinked" in words:
            for kind in sorted(old.kinds.keys() - self.scope):
                if not any(p["type"] in GEOMETRY and not p["link"] for p in old.fields[kind].values()):
                    continue
                for table in sorted(new.below(kind) - old.below(kind)):
                    self.note(new.at(table, "is", f"A search may cover {kind}, which now includes {table}."))
                if old.below(kind) - new.below(kind):
                    self.note(old.at(kind, "", f"A search may cover {kind}. Check its changed population."))
        for p in old.slots.values():
            key = _column(p)
            if key in self.columns:
                continue
            if p["link"]:
                possible = bool(words & {"link_at", "link_count", "written", "links_to", "nearest_unlinked"})
            elif p["type"] in GEOMETRY:
                possible = bool(words & {"geometry_of", "near", p["type"]})
            else:
                possible = ("text_of" if p["type"] == "str" else "number_of") in words
            b = new.fields.get(p["owner"], {}).get(p["name"])
            if possible and not b:
                self.note(old.at(key, "", f"A compiled read may use {key}, which is gone. {self.replacement(p)}"))
            elif possible and b and dict(p, number=b["number"]) != b:
                self.note(new.at(key, "", f"A compiled read may use {key}. Check the change."))

    def replacement(self, prop: Record) -> str:
        kind = prop["owner"]
        added = sorted(self.new.fields.get(kind, {}).keys() - self.old.fields[kind].keys())
        if len(added) == 1:
            return f"Check whether to write {kind}.{added[0]} instead."
        return "Use a current property or restore it."

    def cover(self, kind: str) -> None:
        old, new = self.old, self.new
        if kind not in new.kinds:
            self.note(old.at(kind, "", f"{kind} is gone. Name a current kind or restore {kind}."), edit=True)
            return
        before, after = old.below(kind), new.below(kind)
        for table in sorted(after - before):
            self.note(new.at(table, "is", f"{kind} now includes {table}. Check whether the rule applies."))
        for table in sorted(before - after - {kind}):
            self.note(old.at(table, "", f"{kind} no longer includes {table}. Check the rule's scope."))
        for name in sorted({kind} | (before & after)):
            a, b = old.kinds[name], new.kinds[name]
            self.about(name, a, b)
            for parent in a["is"]:
                if parent in b["is"]:
                    self.about(parent, old.kinds[parent], new.kinds[parent])
            if a["is"] != b["is"]:
                self.note(
                    new.at(name, "is", f"{name} changed parents from {a['is']} to {b['is']}. Check inherited reads.")
                )
            # Owner methods and the default pin need no property import.
            for prop, p in old.fields[name].items():
                if not p["link"] and p["type"] in GEOMETRY:
                    self.read(name, prop)
            for prop, p in new.fields[name].items():
                if not p["link"] and p["type"] in GEOMETRY and prop not in old.fields[name]:
                    self.note(new.at(_column(p), "", f"{name} now has a drawing {prop}. Check the pin."))

    def about(self, key: str, a: Record, b: Record) -> None:
        if a["about"] != b["about"]:
            self.note(self.new.at(key, "about", f"{key} about changed from {a['about']!r} to {b['about']!r}"))

    def read(self, kind: str, name: str) -> None:
        old, new = self.old, self.new
        a = old.fields[kind][name]
        key = _column(a)
        if key in self.columns:
            return
        self.columns.add(key)
        if a["link"]:
            self.scope.add(a["type"])
            if reverse := a["reverse_of"]:
                self.read(a["type"], reverse)
        if a["unit"] and not a.get("datum"):
            self.units.add((a["type"], a["unit"]))
        b = new.fields.get(a["owner"], {}).get(name)
        if not b:
            self.note(old.at(key, "", f"{key} is gone. {self.replacement(a)}"), edit=True)
            return
        if b["owner"] != a["owner"]:
            self.note(new.at(_column(b), "", f"{key} is now declared by {b['owner']}. Check inherited reads."))
        if _type(a) != _type(b):
            if a["link"] == "one" and b["link"] == "several":
                text = f"{key} now takes several ids. Loop over {key} and handle an empty list."
            else:
                hint = f"Read {_type(b)} instead."
                if b["type"] == "line_maybe_z":
                    hint = "Handle an unmeasured height at each vertex."
                text = f"{key} changed from {_type(a)} to {_type(b)}. {hint}"
            self.note(new.at(_column(b), _part(b), text), edit=True)
            return
        self.about(key, a, b)
        for choice in sorted(set(b["choices"] or []) - set(a["choices"] or [])):
            self.note(new.at(key, "choice", f"{key} now allows {choice!r}. Check the default case and limits."))
        for choice in sorted(set(a["choices"] or []) - set(b["choices"] or [])):
            used = choice in self.section.get("texts", []) or any(
                e["where"].get(name) == choice for e in self.rule.get("exceptions", [])
            )
            text = f"{key} lost {choice!r}. Update cases, exceptions and examples that name it."
            self.note(new.at(key, "choice", text), edit=used)
        for attr in ("optional", "required", "unit", "datum", "severity", "height_severity", "at_least"):
            default = "error" if attr == "severity" else False
            left, right = a.get(attr, default), b.get(attr, default)
            if left != right:
                part = "may_be_none" if attr == "optional" else attr
                text = f"{key} {part} changed from {left} to {right}."
                edit = False
                if attr == "required":
                    text = f"{key} is now {'required' if right else 'optional'}."
                    edit = a["type"] in GEOMETRY or self.section["files"][0].endswith(".rs")
                    if edit:
                        text += " Read it directly." if right else " Handle a missing value."
                if attr == "optional":
                    edit = True
                    text = (
                        f"{key} now allows none. Handle null."
                        if right
                        else f"{key} no longer allows none. Remove the null case."
                    )
                self.note(new.at(key, part, text), edit=edit)

    def limits(self, ends: list[str]) -> None:
        old, new, rule = self.old, self.new, self.rule
        by = {name for e in rule.get("exceptions", []) for name in e["where"]}
        before, after = (s.layout["limits_by"] for s in (old, new))
        for name in sorted(by.difference(after)):
            self.note(old.at("limits_by", "", f"Restore {name} in limits_by or rewrite the exception."), edit=True)
        if by.issubset(after) and [n for n in before if n in by] != [n for n in after if n in by]:
            self.note(new.at("limits_by", "", "The order in limits_by changed. Check which exception wins."))
        for kind in sorted(set().union(*(old.below(end) for end in ends))):
            fields = new.fields.get(kind, {})
            for name in sorted(by):
                p = old.fields[kind].get(name)
                if p:
                    self.read(kind, name)
                    if p["link"]:
                        self.enclosing(p["type"])
                elif name in fields:
                    text = f"The exception now tests {kind}.{name} too. Check the limit on this end."
                    self.note(new.at(_column(fields[name]), "", text))
            for name in sorted(set(after) - set(before)):
                if name in fields:
                    self.note(new.at("limits_by", "", f"limits_by now allows {kind}.{name}. Check local limits."))
        for limit in [rule["limit"], *rule["numbers"], *rule.get("ends", [])]:
            value = limit["value"]
            if isinstance(value, dict):
                self.units.add((value["of"], value["unit"]))
            elif of := limit.get("of"):
                for unit in old.layout["quantities"][of]:
                    if limit["name"].endswith("_" + unit.replace("/", "_per_").lower()):
                        self.units.add((of, unit))
            if shared := limit.get("shared"):
                a = old.layout["shared"][shared]
                b = new.layout["shared"].get(shared)
                if a != b:
                    key = f"shared.{shared}"
                    if not b or a["of"] != b["of"]:
                        self.note(old.at(key, "", f"Restore {key} or name a shared value in {a['of']}."), edit=True)
                    else:
                        self.note(new.at(key, "", f"{key} changed. Check the limit and its range."))

    def enclosing(self, target: str) -> None:
        for table in sorted(self.old.below(target)):
            before, after = self.old.parent(table), self.new.parent(table)
            if before:
                self.read(table, before)
            if after and before != after:
                key = _column(self.new.fields[table][after])
                self.note(self.new.at(key, "", f"Limits now follow {key}. Check the enclosing place."))

    def conversion(self, quantity: str, unit: str) -> None:
        a = self.old.layout["quantities"].get(quantity, {}).get(unit)
        if a is None:
            raise SchemaError(f"unknown unit {quantity}.{unit} in the old build")
        b = self.new.layout["quantities"].get(quantity, {}).get(unit)
        if b is None:
            self.note(
                self.old.at(quantity, "units", f"Restore {quantity}.{unit} or convert the value and rename the unit."),
                edit=True,
            )
        elif a != b:
            text = f"{quantity}.{unit} counts {b:g} instead of {a:g} base units. Check conversions."
            self.note(self.new.at(quantity, "units", text))

    def measure(self, name: str) -> None:
        key = f"measure {name}"
        a = self.old.layout["measures"][name]
        b = self.new.layout["measures"].get(name)
        if not b:
            self.note(self.old.at(key, "", f"Restore {name} or replace the call to it."), edit=True)
            return
        self.about(key, a, b)
        for part in ("takes", "gives", "may_be_none", "names"):
            if a[part] != b[part]:
                if part == "may_be_none":
                    result = "can now return None" if b[part] else "must now return a value"
                    text = f"{name} {result}. Update the measurement implementation and its callers."
                    self.note(self.new.at(key, part if b[part] else "gives", text), edit=True)
                else:
                    text = f"{name} changed {part} from {a[part]} to {b[part]}. Update the call."
                    self.note(self.new.at(key, part, text), edit=True)
        classes = {k["class"]: table for table, k in self.old.kinds.items()}
        for held in [*a["takes"], a["gives"]]:
            what = held["list"] if isinstance(held, dict) else held
            if what in classes:
                self.scope.add(classes[what])
        # A result can be any thing of the declared shape. The shared
        # compiler imports the matching kind masks, but Rust has no imports.
        result = a["gives"]
        shape = result["list"] if isinstance(result, dict) else result
        if shape == "Thing":
            self.scope.update(self.old.kinds)
        elif shapes := {"Line": {"line", "line_z", "line_maybe_z"}, "Point": {"point"}, "Area": {"polygon"}}.get(shape):
            for kind, fields in self.old.fields.items():
                if any(p.get("required") and p["type"] in shapes for p in fields.values()):
                    self.scope.add(kind)

    def examples(self) -> None:
        # Examples can supply a property that no path through judge reads.
        for example in self.section.get("examples", []):
            for row in example["things"]:
                kind = row["kind"]
                if kind not in self.new.kinds:
                    if kind not in self.scope:
                        self.note(
                            self.old.at(kind, "", f"{kind} is gone. Draw a current kind in the examples."), edit=True
                        )
                    continue
                for name, value in row.get("values", {}).items():
                    a = self.old.fields[kind].get(name)
                    b = self.new.fields[kind].get(name)
                    if not a:
                        continue
                    if (
                        not b
                        or _type(a) != _type(b)
                        or (value is not None and b["choices"] and value not in b["choices"])
                    ):
                        if _column(a) not in self.columns:
                            text = (
                                f"Update {kind}.{name} in the examples to match {_type(b)}."
                                if b
                                else f"Remove or rename {kind}.{name} in the examples."
                            )
                            where = self.new.at(_column(b), _part(b), text) if b else self.old.at(_column(a), "", text)
                            self.note(where, edit=True)
                        elif b and b["choices"] and value is not None and value not in b["choices"]:
                            self.status = _EDIT


def _data(old: _Schema, new: _Schema) -> list[Record]:
    """Compare the columns a loader writes, including inherited fields but excluding reverse links."""
    notes: list[Record] = []

    def add(action: str, where: Record) -> None:
        notes.append(dict(action=action, **where))

    for table in sorted(old.tables - new.tables):
        choices = ", ".join(sorted(new.below(table)))
        hint = f" Move rows to {choices}." if choices else " Move or remove that table."
        add("refuse", old.at(table, "", f"Maps with the {table} table are refused.{hint}"))
    for table in sorted(new.tables):
        previous = table
        if table not in old.tables:
            previous = next((parent for parent in new.kinds[table]["is"] if parent in old.tables), table)
            add("table", new.at(table, "", f"Supply {table} as [] if known empty."))
        before, after = (
            {name: p for name, p in fields.items() if not p["reverse_of"]}
            for fields in (old.fields.get(previous, {}), new.fields[table])
        )
        for name in sorted(before.keys() | after.keys()):
            a, b = before.get(name), after.get(name)
            column = f"{table}.{name}"
            if not b:
                assert a
                units = f" Remove units.{column} too." if a["unit"] and not a.get("datum") else ""
                add("refuse", old.at(_column(a), "", f"Stop giving {column}. Rows with it are refused.{units}"))
                continue
            key = _column(b)
            if b.get("required") and not (a and a.get("required")):
                count = b["type"] == "int"
                reason = "Missing counts give schema.required." if count else "Rows without it are refused."
                add(
                    "give" if table in old.tables else "table",
                    new.at(key, "required", f"Give {column} ({_type(b)}). {reason}"),
                )
            elif not a and (table in old.tables or b["owner"] == table):
                add("may_omit", new.at(key, "", f"May omit {column} ({_type(b)})."))
            elif a and a.get("required") and not b.get("required"):
                add("may_omit", new.at(key, "required", f"May stop giving {column}."))
            if not a:
                continue
            for value in sorted(set(a["choices"] or []) - set(b["choices"] or [])):
                if b["choices"]:
                    add("refuse", new.at(key, "choice", f"Rows with {column} = {value!r} are refused."))
            if a["link"] and b["link"]:
                lost = (old.below(a["type"]) - new.below(b["type"])) & new.tables
                if lost:
                    text = f"Rows linking {column} to {', '.join(sorted(lost))} are refused. Link to {b['type']}."
                    add("refuse", new.at(key, _part(b), text))
            if _type(a) != _type(b) and not (a["link"] and a["link"] == b["link"]):
                action, text = _representation(column, a, b)
                add(action, new.at(key, _part(b), text))
            if a["unit"] and b["unit"] and a["unit"] != b["unit"]:
                if a.get("datum") and b.get("datum"):
                    factor = (
                        old.layout["quantities"]["Length"][a["unit"]] / new.layout["quantities"]["Length"][b["unit"]]
                    )
                    text = f"Multiply {column} heights by {factor:g} ({a['unit']} to {b['unit']})."
                    add("convert", new.at(key, "unit", text))
                elif a["type"] == b["type"]:
                    text = f"{column} now uses {b['unit']}. Keep the actual unit in units.{column}."
                    add("convert", new.at(key, "unit", text))
            if a["type"] == b["type"] and a["unit"] and not a.get("datum"):
                quantity = a["type"]
                for unit, factor in old.layout["quantities"][quantity].items():
                    now = new.layout["quantities"][quantity].get(unit)
                    if now is None:
                        text = f"Convert {column} from {unit}. That unit now gives schema.invalid_unit."
                        add("convert", old.at(quantity, "units", text))
                    elif factor != now:
                        text = f"Check {column} in {unit}. Each {unit} now counts {now:g} instead of {factor:g}."
                        add("convert", new.at(quantity, "units", text))
            if a.get("datum") and b.get("datum") and a["datum"] != b["datum"]:
                add("convert", new.at(key, "datum", f"Refer {column} heights to {b['datum']} instead of {a['datum']}."))
            if a["optional"] != b["optional"] and a["link"] == b["link"]:
                meaning = "none" if b["optional"] else "unknown"
                add("check", new.at(key, "may_be_none", f"A null {column} now means {meaning}."))
            if b["at_least"] > a["at_least"]:
                add("check", new.at(key, "at_least", f"Fewer than {b['at_least']} links in {column} can give a gap."))
    return notes


def _representation(column: str, a: Record, b: Record) -> tuple[str, str]:
    if a["link"] and b["link"]:
        if a["link"] == "one" and b["link"] == "several":
            return "check", f"Give a list for {column}. A single id still works."
        return "refuse", f"Rows with several ids in {column} are refused. Give one."
    if b["type"] in {"line_maybe_z", "line_z"} and a["type"].startswith("line"):
        height = "a height or null" if b["type"] == "line_maybe_z" else "a height"
        return "check", f"Give {height} in {b['unit']} at each {column} vertex. Pairs give a height finding."
    if a["choices"] and b["type"] == "str":
        return "check", f"{column} now accepts free text."
    if a["type"] == "int" and b["type"] == "float":
        return "check", f"{column} now accepts fractions."
    return "refuse", f"Give {column} as {_type(b)}. Rows with incompatible {_type(a)} values are refused."
