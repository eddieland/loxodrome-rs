"""Read a folder containing `schema.toml` and `rules/`."""

from __future__ import annotations

import importlib
import json
import sys
import types
from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError, told
from loxodrome.rules.measurement import named_in
from loxodrome.rules.rule import Example, Judge, rules_in, section
from loxodrome.rules.schema import Schema, schema_of


class Loaded:
    """A trusted rule module and its source path.

    Use `Use.rule` to obtain one. The file must declare exactly one rule
    or loading raises SchemaError. Examples come from uppercase `EXAMPLES`.
    """

    def __init__(self, module: types.ModuleType, file: Path) -> None:
        #: Path to the rule's Python file.
        self.file = file
        #: Digest of the source bytes if the file exists.
        self.source = core.digest(file.read_bytes()) if file.is_file() else None
        found = rules_in(module)
        if len(found) != 1:
            raise SchemaError(f"{file} has {len(found)} functions with `@rule(…)` above them. Write one in each file")
        [self.rule] = found
        #: Decorated measuring function.
        self.judge: Judge = self.rule.judge
        #: Examples declared by the module, in source order.
        self.examples: list[Example] = getattr(module, "EXAMPLES", [])
        #: Budget multiplier from `budgets.toml` beside the schema.
        self.times = 1
        #: Names of the measurements that it can ask for.
        self.measures = named_in(module)
        #: Path to the TOML file with the limit, severity and reason.
        self.beside = file.with_suffix(".toml")
        #: Text of that file, empty if the file is absent.
        self.settings = self.beside.read_text(encoding="utf-8") if self.beside.is_file() else ""

    def said(self, schema: Schema) -> str:
        """Return the rule declaration as JSON for this schema, including settings.

        A declaration that does not fit raises SchemaError.
        """
        said = section(schema, self.rule, self.examples, self.measures)
        try:
            return core.fill_settings(schema.layout, said, self.settings)
        except ValueError as wrong:
            raise SchemaError(f"{self.beside}: {wrong}") from None


class Use:
    """Load a folder with schema.toml and Python rules.

    Pass `Path(".")` from the project root. To isolate a broken neighbour
    set `only` to one source path under the same folder. Loading generates
    kinds.py and imports trusted code. Invalid schemas, duplicate rule ids
    and malformed declarations raise SchemaError.
    """

    def __init__(self, folder: Path, only: Path | None = None) -> None:
        self.folder = folder
        python_folder(folder)
        #: Schema generated for this folder.
        self.schema: Schema = schema_at(folder)
        found = [file for file in files(folder / "rules") if only in (None, file)]
        #: Loaded rules, ordered by source file name.
        self.rules = [Loaded(self.module(f"rules/{file.name}"), file) for file in found]
        budgets = _budgets(folder)
        for one in self.rules:
            one.times, _ = budgets.get(one.rule.id, (1, ""))
        names = [one.rule.id for one in self.rules]
        for twice in {name for name in names if names.count(name) > 1}:
            raise SchemaError(f"two rules are called {twice}")

    def module(self, file: str) -> types.ModuleType:
        """Import a trusted Python file relative to this project folder."""
        return _import(self.folder / file)

    def rule(self, id: str) -> Loaded:
        """Look up a loaded rule by report id or file path.

        For example, `park.rule("tree.load")` returns a Loaded object.
        An unknown name raises SchemaError.
        """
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
    """Load the folder's schema and generate kinds.py when needed.

    Run from a directory where the generated module can be imported.
    Invalid schema declarations raise SchemaError. No rule files are loaded.
    """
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
