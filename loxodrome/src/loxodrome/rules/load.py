"""Read a folder containing `schema.toml` and `rules/`."""

from __future__ import annotations
import __future__

import ast
import importlib
import json
import os
import sys
import time
import types
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import lru_cache, partial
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

#: The private copies that commands import from, and the folder where the imports of each original begin.
_copies: dict[Path, Path] = {}
#: The folders that rules were imported from.
_opened: set[Path] = set()
#: Modules that read no file. One with other imports may not say the same in another folder.
_CLOSED = {"__future__", "collections.abc", "dataclasses", "enum", "functools", "itertools", "math", "typing"}
_CLOSED |= {"loxodrome", "loxodrome.rules", "loxodrome.rules.quantities"}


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
    here = Path.cwd()
    if file.resolve().is_relative_to(here.resolve()):
        names = [_name(file)]
    else:
        # It has no name to import it by, but its imports begin here.
        names = [f"{module}.{item}".strip(".") for dots, module, item in _imports(file.read_bytes())[0] if not dots]
    files = {one for name in names for one in _runs(here, name)[0].values()}
    return any(settings.read(one, one.read_bytes()).subjects for one in files if one.resolve() != file.resolve())


@lru_cache(maxsize=4096)
def _imports(source: bytes) -> tuple[list[tuple[int, str, str]], bool]:
    """Each import as dots, module and name, and whether the text has no other way to read a file."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return [], False
    found, words = [], set()
    for node in ast.walk(tree):
        words.add(getattr(node, "id", getattr(node, "attr", "")))
        if isinstance(node, ast.Import):
            found += [(0, item.name, "") for item in node.names]
        elif isinstance(node, ast.ImportFrom):
            found += [(node.level, node.module or "", item.name) for item in node.names]
        elif isinstance(node, ast.Call) and ast.unparse(node.func).endswith(("import_module", "__import__")):
            found += [(0, str(one.value), "") for one in node.args if isinstance(one, ast.Constant)]
    return found, not any(word in ("open", "exec", "eval") or word.startswith("__") for word in words - {"__name__"})


def _runs(root: Path, name: str) -> tuple[dict[str, Path], set[str], str | None]:
    """The files below this folder that a module runs, the names without one, and a digest of them all.

    Where the digest is the same the module does the same. There is none if a file can read more than these.
    """
    files: dict[str, Path] = {}
    outside: set[str] = set()
    texts, left, closed = {}, [name], True
    while left:
        at = left.pop()
        if not at or at in files or at in outside:
            continue
        # Python runs the packages above it too.
        left.append(at.rpartition(".")[0])
        place = root.joinpath(*at.split("."))
        file = next((one for one in (place / "__init__.py", Path(f"{place}.py")) if one.is_file()), None)
        if file is None:
            outside.add(at)
            continue
        files[at], source = file, file.read_bytes()
        texts[at] = core.digest(source)
        found, alone = _imports(source)
        above = file.relative_to(root).with_suffix("").parts
        for dots, module, item in found:
            owner = ".".join([*(above[:-dots] if dots else ()), *([module] if module else [])])
            if owner not in _CLOSED:
                left += [owner, f"{owner}.{item}".strip(".")]
                place = root.joinpath(*owner.split("."))
                alone &= place.is_dir() or Path(f"{place}.py").is_file()
        closed &= alone
    return files, outside, core.digest(json.dumps(texts, sort_keys=True).encode()) if closed else None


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
        #: The old style, returning Measured, keeps the rounding of 0.1.1.
        self.rounds = not self._settings.subjects
        if source is not None:
            try:
                checked, self.checked_units = core.check_source(str(file), kinds)
            except ValueError as wrong:
                if self._settings.subjects:
                    raise SchemaError(str(wrong)) from None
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
    and malformed declarations raise SchemaError. So does a file of which
    Python already has another project's under the same name, unless both do
    the same. Open that project in a Python of its own.
    """

    def __init__(self, folder: Path, only: Path | None = None, *, errors: dict[Path, str] | None = None) -> None:
        self.folder = folder
        self._home = folder.absolute()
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
        return _import(self._home / file)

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
    there = _root(name) if name in sys.modules else None
    elsewhere = there is not None and there != _original(Path.cwd())
    if elsewhere and (before := schema_of(sys.modules[name]).layout):
        # Measurements can differ below the same kinds, and both projects would share this layout.
        # It also lists words.py, which only counts for a rule that imports it.
        if json.loads(before) | {"words": None} != json.loads(layout) | {"words": None}:
            raise _another(name, there)
    _on_path()
    if stale := _differs(_read(kinds), text.encode()):
        with _only_writer(folder):
            # Read both files again. Either can have changed while this process waited.
            text, layout = printed("python", file), printed("layout", file)
            content, previous = text.encode(), _read(kinds)
            if stale := _differs(previous, content):
                _check_previous(kinds, previous)
                if elsewhere or name not in sys.modules:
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


def copied(copy: Path, folder: Path, use: Path = Path()) -> None:
    """Say that a private copy has the files of this folder, which its rules import as `use`."""
    folder, package = folder.resolve(), use.parts
    if package and folder.parts[-len(package) :] == package:
        folder = folder.parents[len(package) - 1]
    _copies[copy.resolve()] = folder


def _original(root: Path) -> Path:
    return _copies.get(root.resolve(), root.resolve())


def _root(name: str, file: str | None = None) -> Path | None:
    """The folder where the import of a module began. None for a folder without a file and for Python's own."""
    if not isinstance(file := file or getattr(sys.modules.get(name), "__file__", None), str):
        return None
    path, parts = Path(file).with_suffix(""), tuple(name.split("."))
    if path.name == "__init__" != parts[-1]:
        path = path.parent
    if path.parts[-len(parts) :] != parts or (root := path.parents[len(parts) - 1]) == Path(os.__file__).parent:
        return None
    return _original(root)


def _another(name: str, root: Path | None) -> SchemaError:
    here = _original(Path.cwd())
    return SchemaError(f"{name} comes from {root}, not from {here}. Open this project in a Python of its own.")


def _on_path() -> None:
    """Let Python look here before it looks in another project, and leave the order alone otherwise."""
    here, home = str(Path.cwd()), _original(Path.cwd())
    others = _opened - {home}
    before = sys.path[: sys.path.index(here)] if here in sys.path else None
    first = before is not None and not (others and any(_original(Path(one)) in others for one in before))
    if not first or home not in _opened:
        _spare_late_imports()
    if not first:
        if before is not None:
            sys.path.remove(here)
        sys.path.insert(0, here)
    _opened.add(home)


def _spare_late_imports() -> None:
    """Refuse if a function of another project has yet to import a file, and would find one from here."""
    here = Path.cwd()
    for name, module in sys.modules.copy().items():
        for late, digest in getattr(module, "__dict__", {}).get("<late>", {}).items():
            if (root := _root(name)) and root != _original(here):
                files, _, ours = _runs(here, late)
                if late in files and (ours is None or ours != digest):
                    raise _another(late, root)


def _check_loaded(files: dict[str, Path], outside: set[str]) -> None:
    """Refuse if Python has a file of another project for one of these, unless it does the same."""
    here = Path.cwd()
    home = _original(here)
    # Name a helper before the file that imports it.
    for at in reversed(files):
        if getattr(sys.modules.get(at), "__file__", None) == str(files[at]):
            continue
        if (root := _root(at)) and root != home:
            theirs = _remember(at, root)
            if theirs is None or theirs != _runs(here, at)[2]:
                raise _another(at, root)
    # Python would go on to the folder of the other project.
    for root in _opened - {home}:
        for at in outside:
            if _root(at) == root or at in _runs(root, at)[0]:
                raise _another(at, root)


def _remember(name: str, root: Path) -> str | None:
    """What a module was made from. Its files can change or go."""
    kept: dict[str, Any] = vars(sys.modules[name])
    if "<runs>" not in kept:
        files, outside, kept["<runs>"] = _runs(root, name)
        kept["<late>"] = {at: _runs(root, at)[2] for at in {*files, *outside} - set(sys.modules)}
    digest: str | None = kept["<runs>"]
    return digest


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
        for finder in sys.meta_path:
            if finder is not self and (spec := finder.find_spec(fullname, path, target)):
                # The folder of another project is on the path as well.
                if spec.origin and (root := _root(fullname, spec.origin)) in _opened - {_original(Path.cwd())}:
                    raise _another(fullname, root)
                if fullname != self.checked and file.is_file() and isinstance(spec.loader, SourceLoader):
                    source = file.read_bytes()
                    rounds = b"loxodrome.rules" not in source or not settings.read(file, source).subjects
                    spec.loader.exec_module = partial(_alone, rounds, spec.loader.exec_module)  # pyrefly: ignore[method-assign]
                return spec
        return None


def _import(file: Path) -> types.ModuleType:
    name = _name(file)
    _on_path()
    guard = _ImportedRules(name)
    sys.meta_path.insert(0, guard)
    try:
        here = Path.cwd()
        files, outside, _ = _runs(here, name)
        _check_loaded(files, outside)
        module = importlib.import_module(name)
        for at in files:
            if isinstance(sys.modules.get(at), types.ModuleType):
                _remember(at, here)
        return module
    except SchemaError:
        raise
    except (Exception, SystemExit) as wrong:
        raise SchemaError(f"{file} does not load. {told(wrong)}") from wrong
    finally:
        sys.meta_path.remove(guard)
