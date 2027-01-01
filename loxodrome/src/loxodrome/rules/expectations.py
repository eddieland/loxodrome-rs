"""Build and inspect the original modules for schema-change and find."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import core, settings
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.files import Files
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.fuzz.maps import GEOMETRY, Record
from loxodrome.rules.load import printed


def rules(table: Files) -> list[Path]:
    """Prefer a supplied module, and distinguish sources from helpers by their settings.

    Nobody can tell a helper from a rule in a file that cannot be read.
    """
    if dead := table.unread():
        raise SchemaError(dead)
    files = table.rules(".wasm", ".py", ".rs", ".ts", empty=True)
    found = [f for f in files if f.suffix == ".wasm" or settings.read(f).path.is_file()]
    if files and not found:
        raise SchemaError(f"{table.folder} has sources but no matching rule settings in @rule or .toml")
    return found


def sections(
    schema: Schema,
    files: list[Path],
    *,
    inspect: Callable[[str, bytes, list[bytes]], str] = core.expectations,
    extra_measures: list[bytes] | None = None,
) -> Iterator[tuple[Path, Record]]:
    """Stage sources once. Only compiled modules supply the dependencies."""
    inputs: dict[Path, tuple[str, list[bytes]]] = {}
    names: dict[str, Path] = {}
    with TemporaryDirectory(prefix="lox_rules_") as work:
        builds = Builds(Path(work))
        for file in files:
            try:
                use = _package(file)
                source = file
                if file.suffix == ".py" and file.parent.resolve() == schema.folder.resolve():
                    # A draft beside the schema need not join the rule set.
                    # Move only the private copies into their usual place.
                    builds.stage(use, schema.folder)
                    staged = builds.root / use
                    source = staged / "rules" / file.name
                    source.parent.mkdir(exist_ok=True)
                    for suffix in (".py", ".toml"):
                        draft = (staged / file.name).with_suffix(suffix)
                        if draft.exists():
                            draft.replace(source.with_suffix(suffix))
                # Source declarations can print. Keep stdout for the complete report.
                with redirect_stdout(sys.stderr):
                    module = builds.module(source, use=use)
                folder = schema.folder if file.suffix == ".wasm" else builds.root / use
                if folder not in inputs:
                    layout = (
                        json.dumps(schema.layout, sort_keys=True)
                        if folder == schema.folder and schema.file.suffix == ".json"
                        else printed("layout", folder / "schema.toml")
                    )
                    measures = [p.read_bytes() for p in sorted((folder / "measures").glob("*.wasm"))]
                    if folder == schema.folder and extra_measures:
                        measures.extend(extra_measures)
                    inputs[folder] = layout, measures
                layout, measures = inputs[folder]
                read = inspect if file.suffix == ".wasm" else core.expectations
                section = json.loads(read(layout, module, measures))
                if section["schema"] != schema.layout["digest"]:
                    raise SchemaError("this rule belongs to another schema")
            except (SyntaxError, ValueError, subprocess.CalledProcessError, SchemaError) as error:
                raise SchemaError(f"{file}: {error}") from None
            name = section["rule"]["id"]
            if name in names:
                raise SchemaError(f"two rules are called {name}: {names[name]}, {file}")
            names[name] = file
            yield file, section


class Schema:
    """The original layout, with inherited properties indexed by table and by slot."""

    def __init__(self, side: str, path: Path, *, compiled: bool = False) -> None:
        self.folder = path
        self.file = path / "schema.toml" if path.is_dir() else path
        if compiled:
            self.file = path / "schema.json"
            source = {"layout": json.loads(self.file.read_text(encoding="utf-8")), "lines": {}}
        else:
            source = json.loads(printed("source", self.file))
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
        """Concrete tables included in a kind."""
        return {k for k in self.tables if k == kind or kind in self.kinds[k]["is"]}

    def parent(self, kind: str) -> str | None:
        """The enclosing place a setting can follow."""
        for name, p in self.fields.get(kind, {}).items():
            if p["link"] == "one" and kind in self.below(p["type"]):
                return name
        return None

    def ends(self, rule: Record) -> list[str]:
        """Judged thing and, for each link, the other end."""
        subject = rule["kind"]
        return [subject, self.fields[subject][link]["type"]] if (link := rule.get("link")) else [subject]

    def searched(self, numbers: list[int]) -> set[str]:
        """The most general kinds covered by a set of concrete search targets."""
        tables = {k for k in self.tables if self.kinds[k]["number"] in numbers}
        covered = {k for k in self.kinds if self.below(k) <= tables}
        return {k for k in covered if not covered.intersection(self.kinds[k]["is"])}

    def measured(self, name: str) -> Iterator[str]:
        """Kinds a measurement accepts or can give back."""
        a = self.layout["measures"][name]
        classes = {k["class"]: table for table, k in self.kinds.items()}
        for held in [*a["takes"], a["gives"]]:
            what = held["list"] if isinstance(held, dict) else held
            if what in classes:
                yield classes[what]
        # A result can be any thing of the declared shape. The shared
        # compiler imports the matching kind masks, but Rust has no imports.
        result = a["gives"]
        shape = result["list"] if isinstance(result, dict) else result
        if shape == "Thing":
            yield from self.kinds
        elif shapes := {"Line": {"line", "line_z", "line_maybe_z"}, "Point": {"point"}, "Area": {"polygon"}}.get(shape):
            for kind, fields in self.fields.items():
                if any(p["type"] in shapes for p in fields.values()):
                    yield kind


def selectors(rule: Record) -> set[str]:
    """Properties on either end that can change a limit."""
    return {name for e in rule.get("exceptions", []) for name in e["where"]}


def possible(p: Record, words: set[str]) -> bool:
    """Could a computed operand of one of these operations refer to this field?"""
    if p["link"]:
        return bool(words & {"incoming", "link_at", "link_count", "written", "links_to"})
    if p["type"] in GEOMETRY:
        return bool(words & {"geometry_of", "drawing_state", "near", p["type"]})
    return ("text_of" if p["type"] == "str" else "number_of") in words


def _package(file: Path) -> Path:
    """Stage a copy of a rule folder at the import path the author used, even in a temporary checkout."""
    if file.suffix == ".py":
        for node in ast.parse(file.read_bytes(), filename=str(file)).body:
            if isinstance(node, ast.ImportFrom) and node.module:
                *package, name = node.module.split(".")
                if name == "kinds":
                    return Path(*package)
        return Path(".")
    return Path(file.parent.parent.resolve().name)
