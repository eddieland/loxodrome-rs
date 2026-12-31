"""Print a small drawing in the rule's own example syntax."""

from __future__ import annotations

import ast
import json
import re
from typing import Any
from urllib.parse import unquote

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.maps import GEOMETRY, Layout, Record


class UnplacedFinding(SchemaError):
    """A finding is valid for comparison but has no representable example pin."""


def _camel(name: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in re.split("[^a-zA-Z0-9]+", name))


def _quote(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


class Drawing:
    """A map projected back onto the engine's example plane."""

    def __init__(self, layout: Layout, language: str, data: Record) -> None:
        self.layout = layout
        self.language = language
        self.data = data
        self.origin = 179_999_999_999 if any(abs(p[0]) > 90_000_000_000 for p in layout.vertices(data)) else 0

    def example(self, name: str, expected: Record) -> str:
        """Prefer reference expectations. A trap has no known answer."""
        rows = [self._row(table, row) for table, _, row in self.layout.rows(self.data)]
        expect = []
        for found in expected.get("findings", []):
            expect.append(self._finding(found))
        for gap in expected.get("gaps", []):
            args = f"({_quote(_on(gap))}, {_quote(gap['reason'])})"
            expect.append(("noVerdict" if self.language == ".ts" else "no_verdict") + args)
        body = "[\n" + "".join(f"    {row},\n" for row in rows) + "]"
        title = _quote(name)
        if self.language == ".rs":
            return f"example({title}, {body})" + "".join(f"\n    .{part}" for part in expect) + ".north_up(),"
        tail = "".join(f",\n    {part}" for part in expect)
        if self.language == ".ts":
            return f"{{ ...example({title}, {body}{tail}), north_up: true }},"
        return f"Example({title}, {body}{tail}, north_up=True),"

    def imports(self, source: str, example: str) -> list[str]:
        """List any new kinds and helpers to paste among the existing imports."""
        if self.language == ".py":
            tree = ast.parse(source)
            modules = [n for n in tree.body if isinstance(n, ast.ImportFrom)]
            kinds = next(
                ("." * n.level + n.module for n in modules if n.module and n.module.endswith("kinds")), "kinds"
            )
            present = {alias.asname or alias.name for n in modules for alias in n.names}
            used = {node.id for node in ast.walk(ast.parse(example)) if isinstance(node, ast.Name)}
            library = "loxodrome.rules"
        else:
            kinds = "../kinds.ts"
            present = {
                word for clause in re.findall(r"import\s*\{([^}]+)\}", source) for word in re.findall(r"\w+", clause)
            }
            used = set(re.findall(r"\w+(?=\()|(?<=draw\()\w+", example))
            library = "loxodrome/rules"
        generated = set(self.layout.classes.values()) | (set(self.layout.units) - {"Length"})
        missing = used - present
        lines = []
        for package, symbols in ((library, missing - generated), (kinds, missing & generated)):
            if symbols:
                names = ", ".join(sorted(symbols))
                if self.language == ".py":
                    lines.append(f"from {package} import {names}")
                else:
                    lines.append(f'import {{ {names} }} from "{package}";')
        return lines

    def _geometry(self, shape: str, value: Any) -> Any:
        def point(v: list[Any]) -> list[Any]:
            return [*core.fuzz_xy(v[0], v[1], self.origin, True), *v[2:]]

        if shape == "polygon":
            return {"shell": [point(p) for p in value.get("shell", [])]}
        if isinstance(value, dict):
            return value
        return point(value) if shape == "point" else [point(p) for p in value]

    def _quantity(self, number: float, unit: str, of: str) -> str:
        if self.language == ".rs":
            qualified = "loxodrome_rules" if of == "Length" else "crate::kinds"
            return f"{qualified}::{of}::new({float(number)}, {_quote(unit)})"
        return ("new " if self.language == ".ts" else "") + f"{of}({number}, {_quote(unit)})"

    def _value(self, p: Record, value: Any) -> str:
        if value is None:
            return "null" if self.language == ".ts" else "None"
        kind = p["type"]
        if not p["link"] and kind in GEOMETRY:
            points = self._geometry(kind, value)
            if self.language == ".rs":
                return f'r#"{_quote(points)}"#.parse::<loxodrome_rules::Json>().unwrap()'
            return repr(points) if self.language == ".py" else _quote(points)
        if not p["link"] and kind in self.layout.units:
            text = self._quantity(value, p["unit"], kind)
        elif self.language == ".py":
            text = repr(value)
        elif self.language == ".rs" and p["choices"]:
            variant = _camel(value)
            if variant == "Self" or variant[0].isdigit():
                variant = "Is" + variant
            text = f"crate::kinds::{p['owner']}{_camel(p['name'])}::{variant}"
        elif self.language == ".rs" and p["link"]:
            text = _quote(value) + (".into()" if p["optional"] else "")
        elif self.language == ".rs" and kind == "str":
            text = _quote(value) + ".to_owned()"
        elif self.language == ".rs" and kind == "int":
            text = f"{value}_i64"
        else:
            text = _quote(value)
        return f"Some({text})" if p["optional"] and self.language == ".rs" else text

    def _row(self, table: str, row: Record) -> str:
        kind = self.layout.classes[table]
        name = _quote(row["id"])
        values = []
        xy = []
        for key in sorted(row.keys() - {"id"}):
            p = self.layout.fields[table].get(key)
            value = row[key]
            if (
                p
                and not p["link"]
                and p["type"] in {"point", "line", "polygon"}
                and value is not None
                and not (isinstance(value, dict) and "invalid" in value)
            ):
                # All three libraries take the ordinary plan as the third
                # argument. Reserve named geometry for surveyed heights.
                plan = self._geometry(p["type"], value)
                if p["type"] == "point":
                    xy = [plan]
                elif p["type"] == "polygon":
                    xy = plan["shell"]
                else:
                    xy = plan
                continue
            if not p or isinstance(value, dict) and "invalid" in value:
                text = repr(value) if self.language == ".py" else _quote(value)
                if self.language == ".rs":
                    field = f"loxodrome_rules::printed::Property::<loxodrome_rules::Json>::new({_quote(key)}, 0)"
                    values.append(f'.with({field}, r#"{text}"#.parse::<loxodrome_rules::Json>().unwrap())')
                    continue
                if self.language == ".ts":
                    text += " as never"
            else:
                text = self._value(p, value)
            if self.language == ".rs":
                values.append(f".with(crate::kinds::{kind}::{key.upper()}, {text})")
            elif self.language == ".ts":
                camel = _camel(key)
                values.append(f"{camel[:1].lower() + camel[1:]}: {text}")
            else:
                values.append(f"{key}={text}")
        plan_text = str([tuple(pair) for pair in xy])
        if self.language == ".rs":
            return f"crate::kinds::{kind}::draw({name}, &{plan_text})" + "".join(values)
        if self.language == ".ts":
            return f"draw({kind}, {name}, {_quote(xy)}, {{" + ", ".join(values) + "})"
        if xy:
            values.insert(0, plan_text)
        return f"draw({kind}, {name}" + "".join(f", {v}" for v in values) + ")"

    def _point(self, value: Record) -> str:
        pair = core.fuzz_xy(value["lon_ndeg"], value["lat_ndeg"], self.origin, True)
        return _quote(pair) if self.language == ".ts" else str(pair)

    def _without_geometry(self, finding: Record) -> bool:
        # Extra names in subjects do not own the finding. A station needs a drawing.
        on = _on(finding)
        if "#" in on:
            return False
        owners = {unquote(part) for part in re.split(r"[/@]", on)}
        for table, _, row in self.layout.rows(self.data):
            if row["id"] in owners:
                if any(not p["link"] and p["type"] in GEOMETRY for p in self.layout.fields[table].values()):
                    return False
                owners.remove(row["id"])
        return not owners

    def _finding(self, finding: Record) -> str:
        unit, number = finding.get("unit"), finding.get("measured")
        value = _quote(finding["reason"]) if "reason" in finding else str(number)
        if unit and number is not None:
            quantity = next((q for q, units in self.layout.units.items() if unit in units), "")
            if quantity:
                value = self._quantity(number, unit, quantity)
        spot = finding.get("at")
        if finding.get("no_place"):
            if not self._without_geometry(finding):
                raise UnplacedFinding(f"{finding['key']}: cannot confirm a null pin from the kinds in this key")
        elif spot is None:
            if "at" in finding:
                raise UnplacedFinding(f"{finding['key']}: a finding with a null pin cannot be written as an example")
            # Split off partners, targets and stations before decoding the subject id.
            subject = unquote(re.split(r"[/@#]", _on(finding), maxsplit=1)[0])
            row = next((r for _, _, r in self.layout.rows(self.data) if r["id"] == subject), {})
            points = self.layout.vertices({t: [row] if row in self.data[t] else [] for t in self.layout.fields})
            point = next(points, None)
            if point is None:
                raise UnplacedFinding(f"{finding['key']}: no pin or subject vertex for the example")
            x, y, *_ = point
            spot = {"lon_ndeg": x, "lat_ndeg": y}
        at = self._point(spot) if spot is not None else "None"
        shown = {key: self._point(p) for key, p in finding.get("shown", {}).items()}
        limit = finding.get("limit", {}).get("name")
        start = f"fails({_quote(_on(finding))}, {value}"
        if self.language == ".ts":
            places = "{" + ", ".join(f"{_quote(k)}: {v}" for k, v in shown.items()) + "}"
            if spot is None:
                at = "null"
            return start + f", {at}, {places}" + (f", {_quote(limit)}" if limit else "") + ")"
        if self.language == ".rs":
            text = start + f", {at})" + "".join(f".showing({_quote(k)}, {v})" for k, v in shown.items())
        else:
            args = [f"at={at}"] if spot is not None else []
            args.extend(f"{k}={v}" for k, v in shown.items())
            text = start + "".join(f", {arg}" for arg in args) + ")"
        return text + (f".breaking({_quote(limit)})" if limit else "")


def _on(item: Record) -> str:
    return str(item["key"]).split("/", 1)[-1]
