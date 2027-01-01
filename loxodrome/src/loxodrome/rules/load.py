"""Read a folder containing `schema.toml` and `rules/`."""

from __future__ import annotations
import __future__

import ast
import importlib
import json
import os
import sys
import threading
import time
import types
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import cache, partial
from hashlib import sha256
from importlib.abc import MetaPathFinder, SourceLoader
from importlib.machinery import ModuleSpec
from importlib.util import cache_from_source
from pathlib import Path
from shlex import quote
from stat import S_IMODE
from tempfile import TemporaryDirectory, mkdtemp
from typing import Any, override

from loxodrome.rules import core, plain, settings
from loxodrome.rules.errors import SchemaError, told
from loxodrome.rules.files import Files
from loxodrome.rules.measurement import named_in
from loxodrome.rules.quantities import _checked_units, _rounds
from loxodrome.rules.rule import Example, Judge, rules_in, section
from loxodrome.rules.schema import Schema, _MapText, schema_of

#: Seconds to wait for another process that refreshes kinds.py. It needs some milliseconds.
_PATIENCE = 5.0

#: The folder where the imports of each opened project begin, and its modules that are not in `sys.modules` now.
_projects: dict[Path, dict[str, types.ModuleType]] = {}
#: The project that Python imports from at this moment, and the folders that the loader put on the path.
_inside: Path | None = None
_added: set[str] = set()
_swapping = threading.RLock()


def _legacy_imports(file: Path) -> bool:
    """When compilation failed, only old imports may fall back to Python alone."""
    new = (
        set(plain.UNITS)
        | {unit.kind.__name__ for unit in plain.UNITS.values()}
        | {"area", "bearing", "Bearing", "slope", "Height", "height_at"}
    )
    new -= {"Length", "mm", "meters"}
    for _, source in core.compiler_sources(str(file)):
        try:
            tree = ast.parse(source)
        except SyntaxError:
            # Preserve the compiler diagnostic and let the other rules load.
            return False
        modules = {"loxodrome.rules", "loxodrome.rules.quantities"}
        names: set[str] = set()
        star = False
        for node in ast.walk(tree):
            if not isinstance(node, ast.Import | ast.ImportFrom):
                continue
            owner = node.module if isinstance(node, ast.ImportFrom) else None
            for item in node.names:
                if owner in modules:
                    if item.name in new:
                        return False
                    star |= item.name == "*"
                path = f"{owner}.{item.name}" if owner else item.name
                if path in modules:
                    names.add(item.asname or item.name)
        for node in ast.walk(tree):
            if star and isinstance(node, ast.Name) and node.id in new:
                return False
            if isinstance(node, ast.Attribute) and node.attr in new and ast.unparse(node.value) in names:
                return False
    return True


def _reads_new(file: Path) -> bool:
    """Whether it imports from the file of a rule that returns Result. Python rounds nothing there.

    The compiler reads no further than an import that it refuses, so follow all of them here.
    """
    left, seen = [file], {file}
    while left:
        at = left.pop()
        try:
            tree = ast.parse(at.read_bytes())
        except SyntaxError:
            continue
        names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {item.name for item in node.names}
            elif isinstance(node, ast.ImportFrom):
                above = at.with_suffix("").parts[: -node.level] if node.level else ()
                owner = ".".join([*above, *([node.module] if node.module else [])])
                names |= {owner} | {f"{owner}.{item.name}" for item in node.names}
        for name in names:
            path = Path(*name.split("."))
            for other in (path.with_suffix(".py"), path / "__init__.py"):
                if other in seen or not other.is_file():
                    continue
                seen.add(other)
                if settings.read(other, other.read_bytes()).subjects:
                    return True
                left.append(other)
    return False


def _home(name: str, module: types.ModuleType) -> str:
    """The folder where the import of a module began. Empty for a part of Python or of this package."""
    if (top := name.partition(".")[0]) in sys.stdlib_module_names or top in ("loxodrome", "__main__"):
        return ""
    names = getattr(module, "__dict__", {})
    # Reading the path of a package without a file looks at its parent, which can be another project's.
    inner = getattr(names.get("__path__"), "_path", None) or ["-"]
    folder, _, base = str(names.get("__file__") or f"{inner[0]}{os.sep}__init__").rpartition(os.sep)
    place = folder if base.startswith("__init__") else f"{folder}{os.sep}{base.partition('.')[0]}"
    return place.removesuffix(os.sep + name.removesuffix(".__init__").replace(".", os.sep))


def _taken(root: Path, name: str, home: str) -> bool:
    """Whether a module from elsewhere has the name of a file here, or of a folder unless it is installed."""
    top = root / name.partition(".")[0]
    files = (Path(f"{top}.py"), top / "__init__.py")
    return any(one.is_file() for one in files) or (top.is_dir() and not home.endswith("-packages"))


@contextmanager
def project(*, stay: bool = False, root: Path | None = None) -> Iterator[None]:
    """Let Python import from the project here and from no other one. It has a single place for each name.

    With `stay` the modules keep their places afterwards, for code that imports from the project just opened.
    """
    global _inside
    root = (root or Path.cwd()).resolve()
    with _swapping:
        if (outer := _inside) == root:
            yield
            return
        for gone in [one for one in _projects if not one.is_dir()]:
            _projects[gone].clear()
        mine, path, before = _projects.setdefault(root, {}), sys.path.copy(), sys.modules.copy()
        real = cache(Path.resolve)
        homes = {name: real(Path(home)) for name, one in before.items() if (home := _home(name, one))}
        away = {
            name: sys.modules.pop(name)
            for name, home in homes.items()
            if home != root and (home in _projects or _taken(root, name, home.name))
        }
        sys.modules.update(mine)
        mine.clear()
        sys.path[:] = [str(root), *(one for one in path if one not in _added | {"", str(root)})]
        _inside = root
        try:
            yield
        finally:
            _inside = outer
            new = {name: one for name, one in sys.modules.copy().items() if name in away or name not in before}
            ours = [name for name, one in new.items() if (home := _home(name, one)) and real(Path(home)) == root]
            sys.path[:] = path
            if stay and (str(root) not in path or len(_projects) > 1):
                _added.update({str(root)} - set(path))
                sys.path[:] = [str(root), *(one for one in path if one != str(root))]
            for name in ours:
                # A module of no project keeps its place.
                if not stay or (name in away and homes[name] not in _projects):
                    mine[name] = sys.modules.pop(name)
            for name in sorted(away):
                # A folder there can be a file here. What is in it has no place either.
                above = name.rpartition(".")[0]
                lost = above and not hasattr(sys.modules.get(above), "__path__") and homes[name] in _projects
                if name in sys.modules or lost:
                    _projects[homes[name]][name] = away[name]
                else:
                    sys.modules[name] = away[name]


class Loaded:
    """A trusted rule module and its source path.

    Use `Use.rule` to obtain one. The file must declare exactly one rule
    or loading raises SchemaError. Examples come from uppercase `EXAMPLES`.
    """

    def __init__(
        self, module: types.ModuleType | None, file: Path, author: settings.Settings | None = None, *, kinds: str = ""
    ) -> None:
        #: Path to the rule's Python file.
        self.file = file
        #: Digest of the source bytes if the file exists.
        source = file.read_bytes() if file.is_file() else None
        self.source = core.digest(source) if source is not None else None
        self._settings = author or settings.read(file, source)
        self.checked_units = False
        #: Why the compiler refuses a rule that has units or reads from a new one.
        #: Python alone must not judge it either.
        self.refused: str | None = None
        #: Where its imports begin, if Python alone runs the rule. Such a rule can import inside a function.
        self.root: Path | None = None
        #: The old style, returning Measured, keeps the rounding of 0.1.1.
        self.rounds = not self._settings.subjects
        if source is not None:
            try:
                checked, self.checked_units = core.check_source(str(file), kinds)
            except ValueError as wrong:
                if self._settings.subjects:
                    raise SchemaError(str(wrong)) from None
                self.root = Path.cwd()
                # The compile step says why, under the id of the rule.
                if not _legacy_imports(file) or _reads_new(file):
                    self.refused = str(wrong)
            else:
                if checked != self.source or (self._settings.subjects and checked != self._settings.digest):
                    raise SchemaError(f"{file}: the source changed while loading the rule. Try again")
        if module is None:
            token, rounds = _checked_units.set(self.checked_units), _rounds.set(self.rounds)
            try:
                module = _import(file)
            finally:
                _rounds.reset(rounds)
                _checked_units.reset(token)
        found = rules_in(module, self._settings)
        if len(found) != 1:
            raise SchemaError(f"{file} has {len(found)} functions with `@rule(…)` above them. Write one in each file")
        [self.rule] = found
        #: Decorated measuring function.
        self.judge: Judge = self.rule.judge
        #: Examples declared by the module, in source order.
        self.examples: list[Example] = getattr(module, "EXAMPLES", [])
        #: Budget multiplier from `budgets.toml` beside the schema.
        self.times = 1
        helpers: list[types.ModuleType] = []
        #: Names of the measurements that it can ask for.
        self.measures = named_in(module, helpers=helpers)
        if source is not None:
            tree, self._settings.tree = self._settings.tree, None
            _limit_searches(module, file, source, tree)
        for helper in helpers:
            # As in the compiler, only a file at its local import path is a
            # rule source. A project can also contain a virtual environment.
            path = Path(*helper.__name__.split(".")).with_suffix(".py")
            if (origin := getattr(helper, "__file__", None)) and Path(origin).resolve() == path.resolve():
                _limit_searches(helper, path)
        #: Path where a separate settings file would live.
        self.beside = file.with_suffix(".toml")
        #: Author settings, empty if absent.
        self.settings = self._settings.text
        if self._settings.lines:
            self._settings.compare(self.rule._received, vars(module))
        elif self.rule._received:
            if self.beside.exists() or self.beside.is_symlink():
                raise SchemaError(
                    f"{file}:{self.judge.__code__.co_firstlineno} and {self.beside} both supply settings. Keep one."
                )
            raise SchemaError(
                f"{file}:{self.judge.__code__.co_firstlineno}: write settings directly in @rule or use {self.beside}"
            )

    def said(self, schema: Schema) -> str:
        """Return the rule declaration as JSON for this schema, including settings.

        A declaration that does not fit raises SchemaError.
        """
        return self.for_compiler(self.section(schema))

    def for_compiler(self, declaration: str) -> str:
        """Attach the signature's source digest only to the compiler input."""
        if self.rule.plain:
            return json.dumps(dict(json.loads(declaration), plain_source=self.source))
        return declaration

    def section(self, schema: Schema) -> str:
        """The module declaration used by a judge."""
        try:
            said = section(schema, self.rule, self.examples, self.measures)
        except (TypeError, AttributeError, ValueError) as error:
            raise SchemaError(f"{self.file}: cannot read the rule or its examples. {told(error)}") from None
        return replace(self._settings, text=self.settings).fill(schema.layout, said, from_source=True)


class Use:
    """Load a folder with schema.toml and Python rules.

    Pass `Path(".")` from the project root. To isolate a broken neighbour
    set `only` to one source path under the same folder. Loading generates
    kinds.py and imports trusted code. Invalid schemas, duplicate rule ids
    and malformed declarations raise SchemaError.
    """

    @project(stay=True)
    def __init__(self, folder: Path, only: Path | None = None, *, errors: dict[Path, str] | None = None) -> None:
        self.folder = folder
        self._absolute = folder.absolute()
        python_folder(folder)
        #: Schema generated for this folder.
        self.schema: Schema = schema_at(folder)
        # Ignore old timestamp-based bytecode, even for same-size edits.
        with TemporaryDirectory() as cache:
            previous = sys.pycache_prefix
            try:
                sys.pycache_prefix = cache
                self._load(only, errors)
            finally:
                sys.pycache_prefix = previous

    def _load(self, only: Path | None, errors: dict[Path, str] | None) -> None:
        folder = self.folder
        budgets = _budgets(folder)
        self.ids: dict[Path, str] = {}
        loaded = []
        for file in sorted(Files(folder).rules(".py", empty=True)):
            if only is not None and only != file:
                continue
            if errors is None or file not in errors:
                try:
                    one = Loaded(None, file, kinds=self.schema.module.__name__)
                except (SchemaError, OSError, ValueError) as error:
                    if errors is None:
                        raise
                    errors[file] = str(error)
                else:
                    one.times, _ = budgets.get(one.rule.id, (1, ""))
                    self.ids[file] = one.rule.id
                    loaded.append(one)
                    continue
            # Do not execute a rejected file just to find out which id it claims.
            if (declared := declared_id(file)) is not None:
                self.ids[file] = declared
        for file, reason in shared(self.ids).items():
            if errors is None:
                raise SchemaError(reason)
            errors[file] = f"{reason}. {errors[file]}" if file in errors else reason
        #: Loaded rules, ordered by source file name.
        self.rules = [one for one in loaded if errors is None or one.file not in errors]

    @classmethod
    def collect(cls, folder: Path, errors: dict[Path, str]) -> Use:
        """Load all good sources. Imported helpers can change size and back within one second."""
        return cls(folder, errors=errors)

    def module(self, file: str) -> types.ModuleType:
        """Import a trusted Python file relative to this project folder."""
        return _import(self._absolute / file)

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


def shared(ids: dict[Path, str]) -> dict[Path, str]:
    """Why a file cannot be judged if another one has the same id. A key would not say which one it means."""
    by_id: dict[str, list[Path]] = {}
    for file, name in ids.items():
        by_id.setdefault(name, []).append(file)
    reasons = {}
    for name, group in by_id.items():
        if len(group) > 1:
            paths = ", ".join(map(str, group))
            reason = f"two rules are called {name}: {paths}" if len(group) == 2 else f"duplicate id {name}: {paths}"
            reasons.update(dict.fromkeys(group, reason))
    return reasons


@project(stay=True)
def schema_at(folder: Path) -> Schema:
    """Load the folder's schema and generate kinds.py without replacing local edits.

    Run from a directory where the generated module can be imported.
    Invalid schema declarations raise SchemaError. No rule files are loaded.
    """
    file, kinds = folder / "schema.toml", folder / "kinds.py"
    if not file.is_file():
        raise SchemaError(f"{folder} has no schema.toml")
    text, layout = printed("python", file), printed("layout", file)
    name = _name(kinds)
    if stale := _differs(_read(kinds), text.encode()):
        with _only_writer(folder):
            # Read both files again. Either can have changed while this process waited.
            text, layout = printed("python", file), printed("layout", file)
            content, previous = text.encode(), _read(kinds)
            if stale := _differs(previous, content):
                _check_previous(kinds, previous)
                if name not in sys.modules:
                    _generate(kinds, previous, content)
                    stale = False
    if name in sys.modules:
        schema = schema_of(sys.modules[name])
        if stale or (schema.layout and json.loads(schema.layout)["digest"] != json.loads(layout)["digest"]):
            raise SchemaError(f"Restart Python because {file} has changed since {name} was imported.")
    else:
        module = types.ModuleType(name)
        module.__file__ = str(kinds.resolve())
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


def _read(kinds: Path) -> bytes | None:
    try:
        return kinds.read_bytes()
    except FileNotFoundError:
        return None


def _differs(found: bytes | None, content: bytes) -> bool:
    return found is None or found.replace(b"\r\n", b"\n") != content


@contextmanager
def _only_writer(folder: Path) -> Iterator[None]:
    """Let one process at a time refresh kinds.py.

    The lock is on the folder itself. It leaves no file and ends with the process.
    Without one, _install still replaces no foreign file, so nobody has to wait for ever.
    """
    if sys.platform == "win32":
        yield
        return
    import fcntl

    held = os.open(folder, os.O_RDONLY)
    try:
        end = time.monotonic() + _PATIENCE
        while time.monotonic() < end:
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                time.sleep(0.01)
            except OSError:  # Some network drives have no locks.
                break
            else:
                break
        yield
    finally:
        os.close(held)


def _generated(kinds: Path, previous: bytes) -> bool:
    receipt = kinds.parent / "__pycache__" / "kinds.py.sha256"
    if receipt.is_file() and receipt.read_bytes() == sha256(previous).digest():
        return True

    # A fresh checkout can have CRLF throughout. Never strip individual edits.
    source = previous.replace(b"\r\n", b"\n")
    if source != previous and source.replace(b"\n", b"\r\n") != previous:
        return False
    header, _, body = source.partition(b"\n")
    if body.startswith(b'"""The schema '):
        return header == b"# loxodrome kinds.py sha256 " + sha256(body).hexdigest().encode()

    # The old layout digest alone survives edits. Compare every byte, including
    # the descriptions and engine words, without importing the file on disk.
    if source.startswith(b'"""The schema '):
        return source == printed("python-0.1.0", kinds.with_name("schema.toml")).encode()
    return False


def _check_previous(kinds: Path, previous: bytes | None) -> None:
    if kinds.is_symlink() or (previous is not None and not _generated(kinds, previous)):
        raise SchemaError(
            f"{kinds} differs from the schema and may have local edits. "
            f"Move it aside and run lox check {quote(str(kinds.parent))} to regenerate it."
        )


def _generate(kinds: Path, previous: bytes | None, content: bytes) -> None:
    cache = kinds.parent / "__pycache__"
    receipt = cache / "kinds.py.sha256"
    cache.mkdir(exist_ok=True)
    mode = 0o666
    if previous is not None:
        mode = S_IMODE(kinds.stat().st_mode)
        if not mode & 0o222:
            raise SchemaError(f"{kinds} is read-only. Check its permissions before regenerating it.")
        with kinds.open("r+b"):  # Check actual write access without truncating.
            pass
    with TemporaryDirectory(dir=cache) as folder:
        # Finish writing in private. Once published, even our own inode may hold an edit.
        staged = Path(folder) / "source"
        with open(staged, "xb", opener=lambda path, flags: os.open(path, flags, mode)) as output:
            output.write(content)
            if previous is not None:
                os.fchmod(output.fileno(), mode)
        # Stage the rollback before changing either file.
        rollback = Path(folder) / "previous"
        if receipt.exists():
            rollback.write_bytes(receipt.read_bytes())
        stamp = Path(folder) / "digest"
        stamp.write_bytes(sha256(content).digest())
        # A same-size refresh within one second can leave stale bytecode in either cache.
        for optimization in ("", "1", "2"):
            bytecode = Path(cache_from_source(str(kinds.absolute()), optimization=optimization))
            bytecode.unlink(missing_ok=True)
            if sys.pycache_prefix is not None:
                (cache / bytecode.name).unlink(missing_ok=True)
        stamp.replace(receipt)
        try:
            _install(kinds, previous, staged, mode, cache)
        except (OSError, SchemaError):
            if rollback.exists():
                rollback.replace(receipt)
            else:
                receipt.unlink(missing_ok=True)
            raise


def _move_new(source: Path, target: Path) -> None:
    """Install a complete file only if the name is still free, including on rollback."""
    try:
        os.link(source, target, follow_symlinks=False)
    except FileExistsError:
        raise
    except OSError:
        # Filesystems without hard links need an exclusive rename.
        if sys.platform == "win32":
            source.rename(target)
            return
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        src, dst = os.fsencode(source), os.fsencode(target)
        if sys.platform == "linux" and hasattr(libc, "renameat2"):
            result = libc.renameat2(-100, src, -100, dst, 1)  # AT_FDCWD, RENAME_NOREPLACE
        elif sys.platform == "darwin":
            result = libc.renamex_np(src, dst, 4)  # RENAME_EXCL
        else:
            raise
        if result:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), target) from None
    else:
        source.unlink()


def _install(kinds: Path, previous: bytes | None, staged: Path, mode: int, cache: Path) -> None:
    saved = None
    if previous is not None:
        # Keep the displaced inode. Even an editor holding it open can still save to it.
        saved = Path(mkdtemp(prefix="kinds-", dir=cache)) / "original"
        try:
            kinds.rename(saved)
        except OSError:
            saved.parent.rmdir()
            raise
    try:
        if saved is not None and (
            saved.is_symlink() or saved.read_bytes() != previous or S_IMODE(saved.stat().st_mode) != mode
        ):
            raise SchemaError(f"{kinds} changed during generation.")
        try:
            _move_new(staged, kinds)
        except FileExistsError:
            # Without a lock another process can be first. Go on only with the very same file.
            if kinds.is_symlink() or kinds.read_bytes() != staged.read_bytes():
                raise
    except (OSError, SchemaError):
        if saved is not None:
            try:
                _move_new(saved, kinds)
            except OSError as error:
                raise SchemaError(f"Could not refresh {kinds}. Recover the displaced file from {saved}.") from error
            saved.parent.rmdir()
        raise


def _budgets(folder: Path) -> dict[str, tuple[int, str]]:
    try:
        return core.budgets((folder / "budgets.toml").as_posix())
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None


def _name(file: Path) -> str:
    """Files are imported by their path from here, such as `example.playground.kinds`."""
    here = Path.cwd()
    if not file.resolve().is_relative_to(here.resolve()):
        raise SchemaError(f"{file} is not below {here}. Run this from the folder that holds yours")
    return ".".join(file.resolve().relative_to(here.resolve()).with_suffix("").parts)


def declared_id(file: Path) -> str | None:
    """Recover a single literal @rule id when validation or import failed."""
    try:
        body = ast.parse(file.read_bytes(), filename=str(file)).body
    except (OSError, SyntaxError, ValueError):
        return None
    names = {"rule", "loxodrome.rules.rule"}
    for node in body:
        if isinstance(node, ast.ImportFrom) and node.module == "loxodrome.rules":
            names.update(item.asname for item in node.names if item.name == "rule" and item.asname)
        elif isinstance(node, ast.ImportFrom) and node.module == "loxodrome":
            names.update(f"{item.asname or 'rules'}.rule" for item in node.names if item.name == "rules")
        elif isinstance(node, ast.Import):
            names.update(f"{item.asname}.rule" for item in node.names if item.name == "loxodrome.rules" and item.asname)
    ids: list[str] = []
    for node in body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for call in node.decorator_list:
            if not isinstance(call, ast.Call) or ast.unparse(call.func) not in names:
                continue
            arg = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg == "id"), None)
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                ids.append(arg.value)
    return ids[0] if len(ids) == 1 else None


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


def _limit_searches(
    module: types.ModuleType, file: Path, source: bytes | None = None, tree: ast.Module | None = None
) -> None:
    """Give search receivers the byte limit, even when the rule was imported before Use."""
    namespace = vars(module)
    if "<text receiver>" in namespace:
        return
    if tree is None:
        tree = ast.parse(source if source is not None else file.read_bytes(), filename=str(file))
    elif not any(
        isinstance(n, (ast.In, ast.NotIn)) or (isinstance(n, ast.Attribute) and n.attr in ("startswith", "endswith"))
        for n in ast.walk(tree)
    ):
        # A checked signature already supplied the tree. No text operations
        # means there is no bytecode to replace.
        return
    # An editor or test running compile() can pass on its annotation mode.
    functions_here = (
        fn for fn in namespace.values() if isinstance(fn, types.FunctionType) and fn.__globals__ is namespace
    )
    flags = next((fn.__code__.co_flags for fn in functions_here), 0) & __future__.annotations.compiler_flag

    def functions() -> dict[str, types.CodeType]:
        code = compile(tree, str(file), "exec", flags, dont_inherit=True)
        return {one.co_name: one for one in code.co_consts if isinstance(one, types.CodeType)}

    # Compare with the code that was loaded. Never run a decorator or
    # module body twice, or substitute code from a later edit to the file.
    before = functions()
    _Searches().visit(tree)
    ast.fix_missing_locations(tree)
    for name, checked in functions().items():
        fn = namespace.get(name)
        if not isinstance(fn, types.FunctionType) or fn.__globals__ is not namespace:
            continue
        if fn.__code__ == before.get(name) and fn.__code__ != checked:
            namespace["<text receiver>"] = _receiver
            fn.__code__ = checked.replace(co_filename=fn.__code__.co_filename)


def _alone(rounds: bool, run: Callable[[types.ModuleType], None], module: types.ModuleType) -> None:
    """A helper's constants belong to every rule that imports it, not to the first one."""
    token = _rounds.set(rounds)
    try:
        run(module)
    finally:
        _rounds.reset(token)


@dataclass(eq=False)
class _ImportedRules(MetaPathFinder):
    """A helper can import another rule before the folder loader reaches it."""

    checked: str

    @override
    def find_spec(self, fullname: str, path: Any, target: Any = None) -> ModuleSpec | None:
        """Check local declarations, leaving module resolution to the normal finders."""
        file = Path(*fullname.split(".")).with_suffix(".py")
        if fullname == self.checked or not file.is_file():
            return None
        source = file.read_bytes()
        rounds = b"loxodrome.rules" not in source or not settings.read(file, source).subjects
        for finder in sys.meta_path:
            if finder is not self and (spec := finder.find_spec(fullname, path, target)):
                if isinstance(spec.loader, SourceLoader):
                    spec.loader.exec_module = partial(_alone, rounds, spec.loader.exec_module)  # pyrefly: ignore[method-assign]
                return spec
        return None


@project(stay=True)
def _import(file: Path) -> types.ModuleType:
    name = _name(file)
    guard = _ImportedRules(name)
    sys.meta_path.insert(0, guard)
    try:
        return importlib.import_module(name)
    except SchemaError:
        raise
    except (Exception, SystemExit) as wrong:
        raise SchemaError(f"{file} does not load. {told(wrong)}") from wrong
    finally:
        sys.meta_path.remove(guard)
