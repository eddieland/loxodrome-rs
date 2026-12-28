"""Finds the schema and the rules of one use: a folder with `schema.toml` and `rules/`."""

from __future__ import annotations

import importlib
import json
import sys
import types
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError, told
from loxodrome.rules.measurement import named_in
from loxodrome.rules.rule import Example, Judge, rules_in, section
from loxodrome.rules.schema import Schema, schema_of


class Loaded:
    """A rule file."""

    def __init__(self, module: types.ModuleType, file: Path) -> None:
        self.file = file
        self.source = core.digest(file.read_bytes()) if file.is_file() else None
        found = rules_in(module)
        if len(found) != 1:
            raise SchemaError(f"{file} has {len(found)} functions with `@rule(…)` above them. Write one in each file")
        [self.rule] = found
        self.judge: Judge = self.rule.judge
        self.examples: list[Example] = getattr(module, "EXAMPLES", [])
        #: How many times the usual budget it may take: `budgets.toml` beside the schema.
        self.times = 1
        #: Names of the measurements that it can ask for.
        self.measures = named_in(module)
        #: The file beside it, with its limit, and what stands there.
        self.beside = file.with_suffix(".toml")
        self.settings = self.beside.read_text(encoding="utf-8") if self.beside.is_file() else ""

    def said(self, schema: Schema) -> str:
        """What the rule says about itself, as the core reads it: `engine/src/rule.rs`."""
        try:
            said = section(schema, self.rule, self.examples, self.measures)
        except (TypeError, AttributeError, ValueError) as error:
            raise SchemaError(f"{self.file}: cannot read the rule or its examples. {told(error)}") from None
        try:
            return core.fill_settings(schema.layout, said, self.settings)
        except ValueError as wrong:
            raise SchemaError(f"{self.beside}: {wrong}") from None


class Use:
    """A schema with its rules, and where its files are. Or with one of them, if another may be broken."""

    def __init__(self, folder: Path, only: Path | None = None, *, errors: dict[Path, str] | None = None) -> None:
        self.folder = folder
        python_folder(folder)
        self.schema: Schema = schema_at(folder)
        budgets = _budgets(folder)
        self.ids: dict[Path, str] = {}
        by_id: dict[str, list[Loaded]] = {}
        for file in files(folder / "rules"):
            if (only is not None and only != file) or (errors is not None and file in errors):
                continue
            try:
                one = Loaded(self.module(f"rules/{file.name}"), file)
                one.times, _ = budgets.get(one.rule.id, (1, ""))
                self.ids[file] = one.rule.id
                by_id.setdefault(one.rule.id, []).append(one)
            except (SchemaError, OSError, ValueError) as error:
                if errors is None:
                    raise
                errors[file] = str(error)
        self.rules = []
        for name, group in by_id.items():
            if len(group) == 1:
                self.rules.extend(group)
                continue
            paths = ", ".join(str(one.file) for one in group)
            reason = f"two rules are called {name}: {paths}" if len(group) == 2 else f"duplicate id {name}: {paths}"
            if errors is None:
                raise SchemaError(reason)
            for one in group:
                errors[one.file] = reason

    @classmethod
    def collect(cls, folder: Path, errors: dict[Path, str]) -> Use:
        """Load all good sources. Imported helpers can change size and back within one second."""
        # Ignore old timestamp-based bytecode, even for same-size edits.
        with TemporaryDirectory() as cache:
            previous = sys.pycache_prefix
            try:
                sys.pycache_prefix = cache
                return cls(folder, errors=errors)
            finally:
                sys.pycache_prefix = previous

    def module(self, file: str) -> types.ModuleType:
        """Import a file of this use."""
        return _import(self.folder / file)

    def rule(self, id: str) -> Loaded:
        """A rule by its id, or by its file."""
        for one in self.rules:
            if one.rule.id == id or one.file == Path(id):
                return one
        raise SchemaError(f"there is no rule {id}. There are: {', '.join(one.rule.id for one in self.rules)}")


def python_folder(folder: Path) -> None:
    """Diagnose the import path before generating kinds or running the type checker."""
    path = folder.resolve()
    if path.is_relative_to(Path.cwd()):
        for part in path.relative_to(Path.cwd()).parts or (path.name,):
            if "-" in part:
                raise SchemaError(
                    f"Rename {part} to {part.replace('-', '_')} because Python cannot import a folder with a hyphen."
                )


def files(folder: Path) -> list[Path]:
    """The Python files of a folder, by name."""
    return sorted(file for file in folder.glob("*.py") if file.name != "__init__.py")


def schema_at(folder: Path) -> Schema:
    """The schema of a use, without its rules. Prints `kinds.py` from `schema.toml` first if that changed."""
    file, kinds = folder / "schema.toml", folder / "kinds.py"
    if not file.is_file():
        raise SchemaError(f"{folder} has no schema.toml")
    text = printed("python", file)
    stale = not kinds.is_file() or kinds.read_text(encoding="utf-8") != text
    name = _name(kinds)
    layout = printed("layout", file)
    if name in sys.modules:
        schema = schema_of(sys.modules[name])
        if stale or (schema.layout and json.loads(schema.layout)["digest"] != json.loads(layout)["digest"]):
            raise SchemaError(f"Restart Python because {file} has changed since {name} was imported.")
    else:
        if stale:
            kinds.write_text(text, encoding="utf-8")
        module = types.ModuleType(name)
        module.__file__ = str(kinds)
        exec(compile(text, str(kinds), "exec"), module.__dict__)
        sys.modules[name] = module
        schema = schema_of(module)
    schema.layout = layout
    for table in json.loads(schema.layout)["kinds"]:
        for field in table["properties"]:
            prop = schema.properties[field["number"]]
            prop.required = field.get("required", False)
            if field["type"] in {"line", "line_z", "line_maybe_z", "polygon", "point"} and not prop.links:
                # Column adapters also need the shape of an optional drawing.
                prop.owner.shape = {"polygon": "area", "point": "point"}.get(field["type"], "line")
            prop.datum = field.get("datum")
            if prop.datum:
                prop.height_unit = field["unit"]
    schema.folder = folder
    return schema


def printed(what: str, file: Path) -> str:
    """A schema as `python`, or as plain data: `layout`."""
    try:
        return core.print_schema(what, file.as_posix())
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None


def _budgets(folder: Path) -> dict[str, tuple[int, str]]:
    try:
        return core.budgets((folder / "budgets.toml").as_posix())
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None


def _name(file: Path) -> str:
    """Files are imported by their path from here, such as `example.playground.kinds`."""
    here = Path.cwd()
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    if not file.resolve().is_relative_to(here.resolve()):
        raise SchemaError(f"{file} is not below {here}. Run this from the folder that holds yours")
    return ".".join(file.resolve().relative_to(here.resolve()).with_suffix("").parts)


def _import(file: Path) -> types.ModuleType:
    name = _name(file)
    try:
        return importlib.import_module(name)
    except SchemaError:
        raise
    except Exception as wrong:
        raise SchemaError(f"{file} does not load. {told(wrong)}") from wrong
