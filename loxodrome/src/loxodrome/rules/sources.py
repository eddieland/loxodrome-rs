"""Local sources of one load. The interpreter and compiler share the same bytes."""

from __future__ import annotations

import ast
import builtins
import importlib
import os
import sys
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dis import get_instructions
from functools import cache, cached_property
from importlib.machinery import SourceFileLoader
from importlib.util import find_spec, resolve_name
from pathlib import Path
from types import ModuleType
from typing import Any, override

from loxodrome.rules import core, settings
from loxodrome.rules.errors import SchemaError, told
from loxodrome.rules.schema import _MapText


@contextmanager
def registered(module: ModuleType) -> Generator[None]:
    """Decorators and type hints look up the defining module by name."""
    name = module.__name__
    previous = sys.modules.get(name, module)
    sys.modules[name] = module
    try:
        yield
    finally:
        if previous is module:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous


def relative(path: Path) -> Path:
    """Normalize a command argument without changing a symlink's import name."""
    try:
        return Path(os.path.abspath(path)).relative_to(Path.cwd())
    except ValueError:
        raise SchemaError(
            f"{path} is outside this folder. Run from the folder where the rule's imports begin"
        ) from None


def name_of(file: Path) -> str:
    """The import name relative to the working directory."""
    if "." in file.stem:
        raise SchemaError(f"Give {file} a Python name before .py.")
    if file.is_absolute():
        # A standalone Loaded module may come from outside the import root.
        file = file.relative_to(Path.cwd()) if file.is_relative_to(Path.cwd()) else Path(file.name)
    for parent in file.parent.parts:
        if "." in parent:
            raise SchemaError(f"Give the folder {parent} in {file} a Python name without dots.")
    return ".".join(file.with_suffix("").parts)


class Source:
    """One file from discovery through execution and compilation."""

    def __init__(self, file: Path, owner: Sources, data: bytes) -> None:
        self.path, self.owner = file, owner
        self.data = data

    @cached_property
    def tree(self) -> ast.Module:
        """Parse the bytes that will be sent to the compiler."""
        return ast.parse(self.data, filename=str(self.path.absolute()))

    @cached_property
    def author(self) -> settings.Settings:
        """Read settings from that same tree, before running the decorator."""
        return settings.read(self.path, self.data, self.tree)

    @cached_property
    def exports(self) -> set[str]:
        """An attribute of a package takes precedence over a child module."""
        code = compile(self.tree, str(self.path), "exec", dont_inherit=True)
        return {op.argval for op in get_instructions(code) if op.opname in ("STORE_NAME", "STORE_GLOBAL")}

    @cached_property
    def inputs(self) -> list[tuple[str, str]]:
        """Check the very inputs we will compile, even for an imported rule."""
        files = [(name_of(f.path), f.data.decode()) for f in self.owner.files(self.path)]
        if self.author.signature:
            try:
                core.check_plain(files, self.owner.kinds)
            except ValueError as error:
                raise SchemaError(str(error)) from None
        return files

    def execute(self, module: ModuleType) -> None:
        """Check even an indirectly imported rule before it can evaluate a default."""
        filename = str(self.path.absolute())
        try:
            author = self.author
        except SyntaxError as wrong:
            if not self.path.with_suffix(".toml").is_file():
                raise SchemaError(f"{self.path}:{wrong.lineno}: {wrong.msg}") from None
            # Keep the normal import diagnostic and its traceback location.
            SourceFileLoader(module.__name__, filename).source_to_code(self.data, filename)
            raise
        module.__file__ = filename
        scope = vars(module)
        scope["__builtins__"] = dict(vars(builtins), __import__=self.owner._import)
        scope["<text receiver>"] = _receiver
        if author.signature:
            self.inputs
            scope["<plain source>"] = author.digest
        for node in self.tree.body:
            if isinstance(node, ast.FunctionDef):
                _Searches().visit(node)
        exec(compile(ast.fix_missing_locations(self.tree), filename, "exec", dont_inherit=True), scope)


class Sources:
    """Keep local modules private to a folder load, including their package parents."""

    def __init__(self, kinds: str, locate: Callable[[str], Path | None] | None = None) -> None:
        self.kinds = kinds
        self.generated: ModuleType | None = None
        self.modules: dict[str, ModuleType] = {}
        self.failures: dict[str, Exception | SystemExit] = {}
        self._sources: dict[Path, Source] = {}
        self.edited: set[Path] = set()
        self.unresolved: set[Path] = set()
        # Bind each name once for this load, even if a file moves during import.
        self.path = cache(locate or self.locate)

    def source(self, file: Path) -> Source:
        """Keep the bytes and parse tree together until a fix changes them."""
        if file not in self._sources:
            self._sources[file] = Source(file, self, file.read_bytes())
        return self._sources[file]

    def mount(self, file: Path, original: Source) -> None:
        """Keep a staged copy's import path and reuse the original parse."""
        source = self._sources[file] = Source(file, self, original.data)
        source.tree = original.tree

    def fix(self, file: Path, data: bytes) -> None:
        """Use the edited copy even when the original is a symlink."""
        self._sources[file] = Source(file, self, data)
        self.edited.add(file)

    @staticmethod
    def locate(name: str) -> Path | None:
        """A source file, a namespace directory or an external import."""
        path = core.source_path(name)
        if path:
            return Path(path)
        directory = Path(*name.split("."))
        if directory.is_dir() and ("." in name or not getattr(find_spec(name), "origin", None)):
            return directory
        return None

    def files(self, rule: Path, *, typing: bool = False) -> list[Source]:
        """Offer the compiler every top-level from-import. Never guess which names matter."""
        root = name_of(rule)
        if rule.is_symlink() and not rule.is_file():
            raise SchemaError(f"{rule} must link to an existing .py file.")
        names = [root]
        seen = set[str]()
        files = []
        for name in names:
            if name in seen or (typing and name == self.kinds):
                continue
            seen.add(name)
            parent = name.rpartition(".")[0]
            if typing and parent:
                names.append(parent)
            path = rule if name == root else self.path(name)
            if not path or path.is_dir():
                continue
            source = self.source(path)
            files.append(source)
            if name == self.kinds:
                continue
            package = name if path.name == "__init__.py" else parent
            for node in source.tree.body:
                if isinstance(node, ast.ImportFrom):
                    origin = resolve_name("." * node.level + (node.module or ""), package)
                    names.append(origin)
                    if (
                        typing
                        and origin != self.kinds
                        and (base := self.path(origin))
                        and (base.is_dir() or base.name == "__init__.py")
                    ):
                        # An initializer can create its own exports by importing submodules.
                        defined = set() if base.is_dir() or base == path else self.source(base).exports
                        for item in node.names:
                            child = f"{origin}.{item.name}"
                            if item.name not in defined and self.path(child):
                                names.append(child)
                elif typing and isinstance(node, ast.Import):
                    for item in node.names:
                        names.append(item.name)
                        first = item.name.partition(".")[0]
                        if not self.path(first) and find_spec(first) is None:
                            # Leave a missing import for Python to diagnose before Ruff can erase it.
                            self.unresolved.add(path)
        return files

    def load(self, file: Path) -> ModuleType:
        """Import a local file, retaining the original Python diagnostic."""
        if file.is_symlink() and not file.is_file():
            raise SchemaError(f"{file} must link to an existing .py file.")
        try:
            return self.module(name_of(file))
        except SchemaError:
            raise
        except (Exception, SystemExit) as wrong:
            raise SchemaError(f"{file} does not load. {told(wrong)}") from wrong

    def example_count(self, rule: Path) -> int:
        """Count a literal list even when evaluating an example raised an exception."""
        for node in self.source(rule).tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, (ast.List, ast.Tuple)):
                if any(isinstance(target, ast.Name) and target.id == "EXAMPLES" for target in node.targets):
                    return len(node.value.elts)
        return 0

    def module(self, name: str) -> ModuleType:
        """Execute each local source once. A directory without an initializer is a namespace."""
        if name in self.failures:
            raise self.failures[name]
        if name in self.modules:
            return self.modules[name]
        parent, _, child = name.rpartition(".")
        above = self.module(parent) if parent else None
        if name in self.modules:
            return self.modules[name]
        path = self.path(name)
        if path is None:
            raise ModuleNotFoundError(name)
        module = self.generated if name == self.kinds and self.generated else ModuleType(name)
        self.modules[name] = module
        package = path.is_dir() or path.name == "__init__.py"
        module.__package__ = name if package else parent
        if package:
            module.__path__ = [str(Path(*name.split(".")).absolute())]
        if not path.is_dir() and module is not self.generated:
            try:
                with registered(module):
                    self.source(path).execute(module)
            except (Exception, SystemExit) as error:
                self.failures[name] = error
                del self.modules[name]
                raise
        if above:
            setattr(above, child, module)
        return module

    def _import(
        self,
        name: str,
        globals: dict[str, Any] | None = None,
        locals: dict[str, Any] | None = None,
        fromlist: Sequence[str] | None = None,
        level: int = 0,
    ) -> ModuleType:
        if level:
            name = resolve_name("." * level + name, (globals or {})["__package__"])
        if not self.path(name):
            if name == "importlib":
                # Dynamic imports must see this load's modules and source bytes too.
                library = ModuleType(name)
                vars(library).update(vars(importlib))
                vars(library)["import_module"] = self._dynamic
                return library
            return builtins.__import__(name, globals, locals, fromlist)
        module = self.module(name)
        if not fromlist:
            return self.module(name.partition(".")[0])
        if hasattr(module, "__path__"):
            for member in fromlist:
                full = f"{name}.{member}"
                if full in self.modules or (not hasattr(module, member) and self.path(full)):
                    self.module(full)
        return module

    def _dynamic(self, name: str, package: str | None = None) -> ModuleType:
        name = resolve_name(name, package)
        if not self.path(name):
            return importlib.import_module(name)
        return self.module(name)


def _receiver(value: object) -> object:
    # Python dispatches 'part in text' on text alone. A map value already
    # knows the byte limit, but a literal or a constant on the right does not.
    return _MapText(value) if type(value) is str else value


class _Searches(ast.NodeTransformer):
    @staticmethod
    def receiver(value: ast.expr) -> ast.Call:
        name = ast.Name(id="<text receiver>", ctx=ast.Load())
        return ast.copy_location(ast.Call(func=name, args=[value], keywords=[]), value)

    @override
    def visit_Compare(self, node: ast.Compare) -> ast.Compare:
        self.generic_visit(node)
        for at, op in enumerate(node.ops):
            if isinstance(op, (ast.In, ast.NotIn)):  # codespell:ignore notin
                node.comparators[at] = self.receiver(node.comparators[at])
        return node

    @override
    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr in ("startswith", "endswith"):
            node.func.value = self.receiver(node.func.value)
        return node
