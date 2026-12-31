"""Local sources of one load. The interpreter and compiler share the same bytes."""

from __future__ import annotations

import ast
import builtins
import os
import symtable
import sys
from collections.abc import Iterator, Sequence
from dis import get_instructions
from functools import cache, cached_property
from importlib.machinery import SourceFileLoader
from importlib.util import find_spec, resolve_name
from keyword import iskeyword
from pathlib import Path
from types import ModuleType
from typing import Any, override

from loxodrome.rules import core, settings
from loxodrome.rules.errors import SchemaError, told
from loxodrome.rules.schema import _MapText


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
    if not file.stem.isidentifier() or iskeyword(file.stem):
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
        self.imports: list[ast.Import | ast.ImportFrom] = []

    @cached_property
    def tree(self) -> ast.Module:
        """Parse the bytes that will be sent to the compiler."""
        tree = ast.parse(self.data, filename=str(self.path.absolute()))
        for node in ast.walk(tree):
            match node:
                case ast.Import() | ast.ImportFrom():
                    self.imports.append(node)
                case ast.Name(id=name) | ast.Attribute(attr=name) | ast.alias(name=name):
                    if name in ("import_module", "__import__"):
                        raise SchemaError(
                            f"{self.path}:{node.lineno}: use import statements instead of dynamic imports."
                        )
        return tree

    @cached_property
    def author(self) -> settings.Settings:
        """Read settings from that same tree, before running the decorator."""
        return settings.read(self.path, self.data, self.tree)

    @cached_property
    def exports(self) -> set[str]:
        """A package member takes precedence over a child module of the same name."""
        code = compile(self.tree, str(self.path), "exec", dont_inherit=True)
        return {op.argval for op in get_instructions(code) if op.opname in ("STORE_NAME", "STORE_GLOBAL")}

    @cached_property
    def scopes(self) -> dict[tuple[str, int], symtable.SymbolTable]:
        """Index the top-level scopes once for all rules using this file."""
        table = symtable.symtable(self.data.decode("utf-8-sig"), str(self.path), "exec")
        return {(scope.get_name(), scope.get_lineno()): scope for scope in table.get_children()}

    def _reads(self, node: ast.stmt) -> Iterator[str]:
        if isinstance(node, ast.FunctionDef):
            scopes = [self.scopes[node.name, node.lineno]]
            for scope in scopes:
                yield from (s.get_name() for s in scope.get_symbols() if s.is_global() and s.is_referenced())
                scopes.extend(scope.get_children())
            # Defaults, decorators and annotations belong to the enclosing scope.
            roots = [part for part in ast.iter_child_nodes(node) if not isinstance(part, ast.stmt)]
        else:
            roots = [node]
        for root in roots:
            yield from (n.id for n in ast.walk(root) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load))

    def referenced(self, member: str | None) -> set[str]:
        """Follow local definitions from the rule or an imported name, never from EXAMPLES."""
        pending = [member] if member else []
        definitions: dict[str, ast.stmt] = {}
        for node in self.tree.body:
            if isinstance(node, ast.FunctionDef):
                definitions[node.name] = node
                if member is None and node.decorator_list:
                    pending.append(node.name)
            elif isinstance(node, ast.Assign | ast.AnnAssign):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                definitions.update((t.id, node) for t in targets if isinstance(t, ast.Name))
        used = set[str]()
        for name in pending:
            if name in used:
                continue
            used.add(name)
            if name in definitions:
                pending.extend(self._reads(definitions[name]))
        return used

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

    def __init__(self, kinds: str) -> None:
        self.kinds = kinds
        self.generated: ModuleType | None = None
        self.modules: dict[str, ModuleType] = {}
        self.failures: dict[str, Exception | SystemExit] = {}
        self._sources: dict[Path, Source] = {}
        self.edited: set[Path] = set()
        # Bind each name once for this load, even if a file moves during import.
        self.path = cache(self._path)

    def source(self, file: Path) -> Source:
        """Keep the bytes and parse tree together until a fix changes them."""
        if file not in self._sources:
            self._sources[file] = Source(file, self, file.read_bytes())
        return self._sources[file]

    def mount(self, file: Path, original: Source) -> None:
        """Keep a staged copy's import path and reuse the original parse."""
        source = self._sources[file] = Source(file, self, original.data)
        source.tree = original.tree
        source.imports = original.imports

    def fix(self, file: Path, data: bytes) -> None:
        """Use the edited copy even when the original is a symlink."""
        self._sources[file] = Source(file, self, data)
        self.edited.add(file)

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
        if directory.is_dir() and ("." in name or not getattr(find_spec(name), "origin", None)):
            return directory
        return None

    def files(self, rule: Path, *, before_fixes: bool = False, prefix: str = "") -> list[Source]:
        """Follow local imports once per name, without executing any code."""
        root = name_of(rule)
        if rule.is_symlink() and not rule.is_file():
            raise SchemaError(f"{rule} must link to an existing .py file.")
        pending: list[tuple[str, str | None]] = [(root, None)]
        seen = set[tuple[str, str | None]]()
        files: dict[Path, Source] = {}
        for name, member in pending:
            if (name, member) in seen:
                continue
            seen.add((name, member))
            parent = name.rpartition(".")[0]
            # Python executes parent initializers. Only an explicit import
            # from a package makes its initializer a compiler input.
            if parent and before_fixes:
                pending.append((parent, None))
            if before_fixes and name == self.kinds:
                continue
            file = rule if name == root and rule.is_absolute() else self.path(name)
            if not file:
                # Do not let an unused, missing import disappear through F401.
                if before_fixes and not parent and find_spec(name) is None:
                    raise SchemaError(f"No module named {name!r}")
                continue
            if file.is_dir():
                continue
            source = self.source(file)
            files[file] = source
            if name == self.kinds:
                continue
            source.author  # Parse imports and settings before executing the decorator.
            package = name if file.name == "__init__.py" else parent
            used = None if before_fixes else source.referenced(member)
            for node in source.imports:
                if isinstance(node, ast.Import):
                    if before_fixes:
                        pending.extend((item.name.removeprefix(prefix), None) for item in node.names)
                    continue
                origin = resolve_name("." * node.level + (node.module or ""), package).removeprefix(prefix)
                if used is not None:
                    if node in source.tree.body:
                        pending.extend((origin, item.name) for item in node.names if (item.asname or item.name) in used)
                    continue
                pending.append((origin, None))
                if origin != self.kinds and (path := self.path(origin)):
                    if path.is_dir() or path.name == "__init__.py":
                        defined = set() if path.is_dir() or path == file else self.source(path).exports
                        pending.extend(
                            (f"{origin}.{item.name}", None) for item in node.names if item.name not in defined
                        )
        return list(files.values())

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
