"""Local sources of one load. The interpreter and compiler share the same bytes."""

from __future__ import annotations

import ast
import builtins
import sys
from collections.abc import Sequence
from functools import cache, cached_property
from importlib.machinery import SourceFileLoader
from importlib.util import find_spec, resolve_name
from pathlib import Path
from types import ModuleType
from typing import Any

from loxodrome.rules import core, settings
from loxodrome.rules.errors import SchemaError, told
from loxodrome.rules.schema import _MapText


def name_of(file: Path) -> str:
    """The import name relative to the working directory."""
    if file.is_absolute():
        # A standalone Loaded module may come from outside the import root.
        file = file.relative_to(Path.cwd()) if file.is_relative_to(Path.cwd()) else Path(file.name)
    return ".".join(file.with_suffix("").parts)


class Source:
    """One file from discovery through execution and compilation."""

    def __init__(self, file: Path, owner: Sources) -> None:
        self.path, self.owner = file, owner
        self.data = file.read_bytes()

    @cached_property
    def tree(self) -> ast.Module:
        """Parse the bytes that will be sent to the compiler."""
        return ast.parse(self.data, filename=str(self.path.absolute()))

    @cached_property
    def author(self) -> settings.Settings:
        """Read settings from that same tree, before running the decorator."""
        return settings.read(self.path, self.data, self.tree)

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

    def __init__(self, kinds: str, generated: ModuleType | None = None) -> None:
        self.kinds = kinds
        self.generated = generated
        self.modules: dict[str, ModuleType] = {}
        self.failures: dict[str, Exception | SystemExit] = {}
        self.sources: dict[Path, Source] = {}
        # Bind each name once for this load, even if a file moves during import.
        self.path = cache(self._path)

    def source(self, file: Path) -> Source:
        """Share a file across all rules, including re-exports."""
        if file.is_absolute() and file.is_relative_to(Path.cwd()):
            file = file.relative_to(Path.cwd())
        if file not in self.sources:
            self.sources[file] = Source(file, self)
        return self.sources[file]

    @staticmethod
    def _path(name: str) -> Path | None:
        """A source file, a namespace directory or an external import."""
        try:
            path = core.source_path(name)
        except ValueError as error:
            raise SchemaError(str(error)) from None
        if path:
            return Path(path)
        directory = Path(*name.split("."))
        return directory if directory.is_dir() else None

    def files(self, rule: Path, *, before_fixes: bool = False) -> list[Source]:
        """Follow local imports once per name, without executing any code."""
        root = name_of(rule)
        pending, seen = [root], set[str]()
        files = []
        for name in pending:
            if name in seen:
                continue
            seen.add(name)
            parent = name.rpartition(".")[0]
            # Python executes parent initializers. Only an explicit import
            # from a package makes its initializer a compiler input.
            if parent and before_fixes:
                pending.append(parent)
            file = rule if name == root and rule.is_absolute() else self.path(name)
            if not file:
                # Do not let an unused, missing import disappear through F401.
                if before_fixes and not parent and name != self.kinds and find_spec(name) is None:
                    raise ImportError(f"No module named {name!r}")
                continue
            if file.is_dir() or (before_fixes and name == self.kinds):
                continue
            source = self.source(file)
            files.append(source)
            if before_fixes:
                source.author  # Diagnose malformed settings at their original lines.
            if name == self.kinds:
                continue
            package = name if file.name == "__init__.py" else parent
            for node in ast.walk(source.tree):
                if isinstance(node, ast.Import):
                    pending.extend(item.name for item in node.names)
                elif isinstance(node, ast.ImportFrom):
                    origin = resolve_name("." * node.level + (node.module or ""), package)
                    pending.append(origin)
                    path = self.path(origin)
                    if path and (path.is_dir() or path.name == "__init__.py"):
                        pending.extend(f"{origin}.{item.name}" for item in node.names)
        return files

    def load(self, file: Path) -> ModuleType:
        """Import a local file, retaining the original Python diagnostic."""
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
            # Decorators such as dataclass look up the defining module while
            # its body runs. Local imports always use this load's own table.
            previous = sys.modules.get(name, module)
            sys.modules[name] = module
            try:
                self.source(path).execute(module)
            except (Exception, SystemExit) as error:
                self.failures[name] = error
                del self.modules[name]
                raise
            finally:
                if previous is module:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = previous
        if above:
            setattr(above, child, module)
        return module

    def _import(
        self, name: str, globals: dict[str, Any], locals: dict[str, Any], fromlist: Sequence[str] | None, level: int
    ) -> ModuleType:
        if level:
            name = resolve_name("." * level + name, globals["__package__"])
        if not self.path(name):
            return builtins.__import__(name, globals, locals, fromlist)
        module = self.module(name)
        if not fromlist:
            return self.module(name.partition(".")[0])
        if hasattr(module, "__path__"):
            for member in fromlist:
                full = f"{name}.{member}"
                if not hasattr(module, member) and self.path(full):
                    self.module(full)
        return module


def _receiver(value: object) -> object:
    # Python dispatches 'part in text' on text alone. A map value already
    # knows the byte limit, but a literal or a constant on the right does not.
    return _MapText(value) if type(value) is str else value


class _Searches(ast.NodeTransformer):
    @staticmethod
    def receiver(value: ast.expr) -> ast.Call:
        name = ast.Name(id="<text receiver>", ctx=ast.Load())
        return ast.copy_location(ast.Call(func=name, args=[value], keywords=[]), value)

    def visit_Compare(self, node: ast.Compare) -> ast.Compare:
        self.generic_visit(node)
        for at, op in enumerate(node.ops):
            if isinstance(op, (ast.In, ast.NotIn)):  # codespell:ignore notin
                node.comparators[at] = self.receiver(node.comparators[at])
        return node

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr in ("startswith", "endswith"):
            node.func.value = self.receiver(node.func.value)
        return node
