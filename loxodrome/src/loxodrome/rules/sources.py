"""Local sources of one load. The interpreter and compiler share the same bytes."""

from __future__ import annotations

import ast
import builtins
from collections.abc import Sequence
from importlib.machinery import SourceFileLoader
from importlib.util import find_spec, resolve_name
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.schema import _MapText


def name_of(file: Path) -> str:
    """The import name relative to the working directory."""
    if file.is_absolute():
        file = file.relative_to(Path.cwd())
    return ".".join(file.with_suffix("").parts)


class Sources:
    """Keep local modules private to a folder load, including their package parents."""

    # In a one-shot interpreter external imports can also see the active modules.
    process_modules: ClassVar[dict[str, ModuleType] | None] = None

    def __init__(self, kinds: str, generated: ModuleType | None = None) -> None:
        self.kinds = kinds
        self.generated = generated
        self.modules: dict[str, ModuleType] = {}
        self.failures: dict[str, Exception | SystemExit] = {}
        self.paths: dict[str, Path | None] = {}
        self.packages: set[str] = set()
        self.text: dict[Path, bytes] = {}
        self.trees: dict[Path, ast.Module] = {}
        self.imports: dict[Path, list[str]] = {}
        if generated and generated.__file__:
            self.read(Path(generated.__file__))

    def path(self, name: str) -> Path | None:
        """Ask the compiler which file, if any, defines this local name."""
        if name not in self.paths:
            try:
                path = core.source_path(name)
            except ValueError as error:
                raise SchemaError(str(error)) from None
            self.paths[name] = Path(path) if path else None
            package = path.endswith("/__init__.py") if path else Path(*name.split(".")).is_dir()
            if package:
                self.packages.add(name)
        return self.paths[name]

    def read(self, file: Path) -> bytes:
        """Read a source once, even when several rules use it."""
        if file.is_absolute():
            file = file.relative_to(Path.cwd())
        if file not in self.text:
            self.text[file] = file.read_bytes()
        return self.text[file]

    def tree(self, file: Path) -> ast.Module:
        """Use the original path in tracebacks and watch notifications."""
        if file not in self.trees:
            self.trees[file] = ast.parse(self.read(file), filename=str(file.absolute()))
        return self.trees[file]

    def files(self, rule: Path, *, before_fixes: bool = False) -> list[Path]:
        """Follow local imports in compiler order, without executing a module."""
        pending = [name_of(rule)]
        seen: set[str] = set()
        files = []
        for name in pending:
            if name in seen:
                continue
            seen.add(name)
            parent = name.rpartition(".")[0]
            if parent:
                pending.append(parent)
            file = self.path(name)
            if not file:
                # An unused, missing import is a load error. Do not let F401 erase it.
                if (
                    before_fixes
                    and not parent
                    and name != self.kinds
                    and name not in self.packages
                    and find_spec(name) is None
                ):
                    raise ImportError(f"No module named {name!r}")
                continue
            files.append(file)
            if name == self.kinds:
                continue
            if file not in self.imports:
                self.imports[file] = self._imports(file, name if name in self.packages else parent)
            pending.extend(self.imports[file])
        return files

    def _imports(self, file: Path, package: str) -> list[str]:
        names: list[str] = []
        for node in ast.walk(self.tree(file)):
            if isinstance(node, ast.Import):
                names.extend(item.name for item in node.names)
            elif isinstance(node, ast.ImportFrom):
                origin = resolve_name("." * node.level + (node.module or ""), package)
                names.append(origin)
                self.path(origin)
                if origin in self.packages:
                    names.extend(f"{origin}.{item.name}" for item in node.names)
        return names

    def inputs(self, rule: Path) -> list[tuple[str, str]]:
        """Keep source paths and text together through cache lookup and compilation."""
        return [(name_of(file), self.read(file).decode("utf-8")) for file in self.files(rule)]

    def example_count(self, rule: Path) -> int:
        """Count a literal list even when evaluating an example raised an exception."""
        for node in self.tree(rule).body:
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
        if name == self.kinds and self.generated:
            module = self.generated
        else:
            module = ModuleType(name)
        self.modules[name] = module
        if self.process_modules is not None:
            self.process_modules[name] = module
        package = name in self.packages
        module.__package__ = name if package else parent
        if package:
            module.__path__ = [str(Path(*name.split(".")).absolute())]
        if path and module is not self.generated:
            module.__file__ = str(path.absolute())
            scope = vars(module)
            scope["__builtins__"] = dict(vars(builtins), __import__=self._import)
            scope["<text receiver>"] = _receiver
            try:
                try:
                    tree = self.tree(path)
                except SyntaxError:
                    # Use the normal import diagnostic, including its traceback location.
                    SourceFileLoader(name, module.__file__).source_to_code(self.read(path), module.__file__)
                    raise
                for node in tree.body:
                    if isinstance(node, ast.FunctionDef):
                        _Searches().visit(node)
                exec(compile(ast.fix_missing_locations(tree), module.__file__, "exec", dont_inherit=True), scope)
            except (Exception, SystemExit) as error:
                self.failures[name] = error
                del self.modules[name]
                raise
        if above:
            setattr(above, child, module)
        return module

    def _import(
        self, name: str, globals: dict[str, Any], locals: dict[str, Any], fromlist: Sequence[str] | None, level: int
    ) -> ModuleType:
        if level:
            name = resolve_name("." * level + name, globals["__package__"])
        if not self.path(name) and name not in self.packages:
            return builtins.__import__(name, globals, locals, fromlist)
        module = self.module(name)
        if not fromlist:
            return self.module(name.partition(".")[0])
        if hasattr(module, "__path__"):
            for member in fromlist:
                full = f"{name}.{member}"
                if not hasattr(module, member) and (self.path(full) or full in self.packages):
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
