"""What follows from a schema by itself: a page to read, and TypeScript types for its rows."""

from __future__ import annotations

import json
from typing import Any

from loxodrome.rules.drawing import Geometry
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.quantities import Quantity
from loxodrome.rules.schema import Property, Schema


def markdown(schema: Schema, command: str = "lox describe") -> str:
    """A page for people who use the schema. A refusal names the command."""
    _refuse_flat(schema, command)
    lines = [f"# The schema {schema.name}, version {schema.version}", ""]
    lines += ["Written by `lox describe`. Do not change it here.", ""]
    lines += ['Maps and edits require `"crs":"OGC:CRS84"`. Give longitude then latitude in nanodegrees.', ""]
    lines += [
        "For a window give `covers.shell` in those coordinates. Override individual tables with `covers.kinds`.",
        "",
    ]
    for kind in schema.kinds:
        lines += [f"## `{kind.table}`", "", f"{_line(kind.__doc__ or '')} In the data it is a {kind.shape}.", ""]
        if kind.shape == "none":
            lines[-2] = _line(kind.__doc__ or "") + " It has no place."
        properties = schema.of(kind)
        if properties:
            lines += ["| Property | Type | Unit | If it is empty | Meaning |", "|---|---|---|---|---|"]
            lines += [
                f"| `{one.name}` | {_words(one)} | {one.unit or one.height_unit or ''} | "
                f"{_empty(one)} | {_meaning(one)} |"
                for one in properties
            ]
            lines.append("")
        words = [(name, word) for base in kind.__mro__ if base in schema.all_kinds for name, word in vars(base).items()]
        spoken = [f"- `{name}()`: {_line(word.__doc__)}" for name, word in words if callable(word) and word.__doc__]
        if spoken:
            lines += ["Words for rules:", "", *spoken, ""]
    return "\n".join(lines).rstrip() + "\n"


def _refuse_flat(schema: Schema, command: str) -> None:
    """Both texts say longitude and latitude, and no engine is asked before they are written."""
    if schema.layout:
        refuse_flat(json.loads(schema.layout), command)


def refuse_flat(layout: dict[str, Any], command: str) -> None:
    """For commands that read a layout without the engine, which would refuse it."""
    if layout["crs"] != "OGC:CRS84":
        raise SchemaError(
            f"The schema {layout['name']} uses the flat frame {json.dumps(layout['crs']['flat'])}. {command} "
            'cannot say what its positions mean yet. Use a schema with crs = "OGC:CRS84".'
        )


def _meaning(one: Property) -> str:
    text = _line(one.about)
    if one.reverse_of:
        return text + f" Each source of `{one.reverse_of.column}` once, in ascending map ID byte order."
    if one.links and one.several:
        return text + " Forward links in written order, including repeats."
    return text


def _words(one: Property) -> str:
    if issubclass(one.type, Geometry):
        label = {
            "GeoPoint": "point",
            "GeoPolygon": "polygon",
            "GeoLine": "line",
            "GeoLineZ": "line_z",
            "GeoLineMaybeZ": "line_maybe_z",
        }[one.type.__name__]
        return f"`{label}` above {_line(one.datum)}" if one.datum else f"`{label}`"
    if one.links or one.reverse_of:
        return f"links to `{one.type.table}`" if one.several else f"a link to `{one.type.table}`"  # type: ignore[attr-defined]
    if one.choices:
        return " or ".join(f"`{choice}`" for choice in one.choices)
    return {"str": "text", "int": "whole number", "float": "number", "bool": "yes or no"}.get(
        one.type.__name__, one.type.__name__.lower()
    )


def _empty(one: Property) -> str:
    if one.required:
        return "schema finding"
    if one.reverse_of:
        return "follows from the links; not in the data"
    if one.optional:
        return "it has none"
    if one.links and not one.at_least and one.several:
        return "it has none"
    return "not known, so no verdict"


def typescript(schema: Schema) -> str:
    """TypeScript types for the rows of this schema."""
    _refuse_flat(schema, "lox types")
    lines = [f"// Rows of the schema {schema.name}, version {schema.version}. Written by `lox types`.", ""]
    lines += [
        "/** Longitude and latitude in units of 10⁻⁹ degrees. */",
        "export type Position = [number, number];",
        "",
    ]
    for kind in schema.kinds:
        name = kind.__name__
        lines += [f"/** {_line(kind.__doc__ or '')} */", f"export interface {name} {{", "  id: string;"]
        for one in schema.of(kind):
            if one.reverse_of:
                continue
            unit = f" In {one.unit}." if one.unit else ""
            if one.datum:
                unit += f" Heights in {one.height_unit} above {one.datum}."
            mark = "" if one.required else "?"
            lines += [f"  /** {_meaning(one)}{unit} */", f"  {one.name}{mark}: {_type(one)};"]
        lines += ["}", ""]
    units = {
        kind.table: {one.name: one.unit for one in schema.of(kind) if one.unit}
        for kind in schema.kinds
        if any(one.unit for one in schema.of(kind))
    }
    lines += ["/** Units of the numbers above. A map says them once. */"]
    lines += [f"export const UNITS = {json.dumps(units)} as const;", ""]
    kinds = " | ".join(json.dumps(k.table) for k in schema.kinds) or "never"
    incoming = sorted({p.reverse_of.column for k in schema.kinds for p in schema.of(k) if p.reverse_of})
    links = " | ".join(map(json.dumps, incoming)) or "never"
    lines += [
        "export interface Rows {",
        '  crs: "OGC:CRS84";',
        "  units?: Record<string, Record<string, string>>;",
        "  covers?: {",
        "    shell: Position[];",
        f'    kinds?: Partial<Record<{kinds}, {{ shell: Position[] }} | "world">>;',
        f"    incoming_m?: Partial<Record<{links}, number>>;",
        "  } | null;",
    ]
    lines += ["  /** Only an edit may use null to withdraw a table. */"]
    lines += [f"  {kind.table}?: {kind.__name__}[] | null;" for kind in schema.kinds]
    lines += ["  /** Ids to remove. */", "  removed?: string[];", "}"]
    return "\n".join(lines) + "\n"


def _type(one: Property) -> str:
    if issubclass(one.type, Geometry):
        plain = {
            "GeoPoint": "Position",
            "GeoLine": "Position[]",
            "GeoLineZ": "[number, number, number][]",
            "GeoLineMaybeZ": "[number, number, number | null][]",
            "GeoPolygon": "{ shell: Position[] }",
        }[one.type.__name__]
    elif one.links:
        plain = ("[string, ...string[]]" if one.required else "string[]") if one.several else "string"
    elif one.choices:
        plain = " | ".join(json.dumps(choice) for choice in one.choices)
    elif one.type is str:
        plain = "string"
    elif one.type is bool:
        plain = "boolean"
    else:
        plain = "number"
        assert issubclass(one.type, Quantity) or one.type in (int, float)
    return plain + (" | null" if one.optional else "")


def _line(text: str) -> str:
    return " ".join(text.split("\n\n")[0].split())
