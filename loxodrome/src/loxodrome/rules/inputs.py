"""Content keys for a single invocation. Never carry a tool or source digest into the next build."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from loxodrome import _loxodrome_rs
from loxodrome.rules import core
from loxodrome.rules.load import Loaded

Stamp = tuple[int, int, int, int]


def stamp(path: Path | str) -> Stamp | None:
    """Every save moves the change time, even one that restores the old text and timestamp."""
    try:
        s = os.stat(path)
    except FileNotFoundError:
        # A dangling settings link still competes with a decorator.
        try:
            s = os.lstat(path)
        except FileNotFoundError:
            return None
    return s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_size


def digest(path: Path) -> str:
    """Hash the bytes, even after a same-size save that preserved the timestamp."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


# This process keeps the library that it began with, also after another one is installed.
_LIBRARY = Path(__file__).parent
_LOADED = {p: stamp(p) for p in [_LIBRARY / "rule.toml", *_LIBRARY.glob("*.py")]}
_BEGAN = time.time_ns()


def _compiler() -> Path:
    """Only a build may ask for it. The manual reads the commands with a stand-in, which has no file."""
    return Path(_loxodrome_rs.__file__)


@dataclass(frozen=True)
class Key:
    """What a module is built from, and the files to look at again after the build."""

    text: str
    files: frozenset[Path]


class Inputs:
    """Read each common input once, and only for the languages being built."""

    def __init__(self, use: Path) -> None:
        self.use = use
        self._read: dict[Path, tuple[Stamp | None, object]] = {}
        self._environment: dict[Path, object] = {}
        self._crates: dict[frozenset[Path], _Crate] = {}

    def settled(self, key: Key, since: int | None = None) -> bool:
        """Whether no input was saved after it was read, or after a build began that named it only at its end."""
        for path in key.files:
            before = _LOADED.get(path, self._read[path][0])
            if stamp(path) != before or (since and before and before[2] > since):
                return False
            # A compiler installed since the import is not the one that this process runs.
            if before and before[2] > _BEGAN and path == _compiler():
                return False
        return True

    def apart(self, file: Path | None, imports: list[Path], since: int) -> bool:
        """Whether the rules that are no input of this one stood still too. An edit could have made them one."""
        if file is None or file.suffix != ".rs":
            return True
        stamps = self._crate(frozenset(imports)).stamps
        return all(before and before[2] <= since and stamp(path) == before for path, before in stamps.items())

    def python(self, one: Loaded, declared: str, flags: list[str]) -> Key:
        """Compare the loaded declaration too. Trusted Python can construct examples at import time."""
        names = [name for name, _ in core.compiler_sources(str(one.file))]
        helpers = [Path(*name.split(".")).with_suffix(".py") for name in names[1:]]
        said = [one.settings, declared, one.times, flags, bool(one.rule._received)]
        return self._key([self._checkers, names, said], [*_LOADED, _compiler(), *self._schema, one.file, *helpers])

    def foreign(self, file: Path | None, target: str, imports: list[Path]) -> Key:
        """Make chooses different recipes for a normal module, one with source locations and the measurements."""
        files = [*imports, *map(Path, _CHECKOUT)]
        tools = self._cargo
        if file is None:
            # These are built before anything can load their own edition.
            files.extend([self.use / "schema.toml", *self._words])
        else:
            # Without settings of its own a rule can borrow those of the Python rule beside it.
            own = file.with_suffix(".toml")
            files.extend([file, own, self.use / "budgets.toml", *self._schema])
            if not own.is_file():
                files.append(file.with_suffix(".py"))
            if file.suffix == ".ts":
                tools = [*tools, *self._node]
                files.extend([self.use / "words.ts", *map(Path, _TYPESCRIPT), *Path("typescript").rglob("*")])
            else:
                files = [*files, *self._words, file]
                apart = self._crate(frozenset(imports)).apart(file)
                files = [path for path in files if path not in apart]
        return self._key([target, tools, self._asked(files)], files)

    def rust_kinds(self, imports: list[Path] | None) -> str:
        """Cargo compares only the times of what a build script reads, even with checksum freshness."""
        if imports is None:
            return _unknown()
        shared = set(imports) - self._crate(frozenset(imports)).rules
        return self._key([self._asked(shared)], [self.use / "schema.toml", *self._words, *shared]).text

    def _asked(self, files: Iterable[Path]) -> dict[str, object]:
        asked = {}
        for path in files:
            if path not in self._environment:
                self._environment[path] = _variables(path, self._given)
            if found := self._environment[path]:
                asked[str(path)] = found
        return asked

    @cached_property
    def _given(self) -> dict[bytes, str]:
        return {os.fsencode(name): value for name, value in environment().items()}

    def _key(self, parts: list[object], files: Iterable[Path]) -> Key:
        paths = frozenset(files)
        for path in paths - self._read.keys():
            # Look at the time first, so that a save between the two counts as one after the reading.
            self._read[path] = stamp(path), digest(path) if path.is_file() else None
        read = {str(p): self._read[p][1] for p in paths}
        return Key(hashlib.sha256(json.dumps([parts, read], sort_keys=True).encode()).hexdigest(), paths)

    @cached_property
    def _schema(self) -> list[Path]:
        """Include the installed editions of custom measurements."""
        return [self.use / "schema.toml", *(self.use / "measures").glob("*.wasm")]

    @cached_property
    def _words(self) -> list[Path]:
        return list(self.use.glob("words.*rs"))

    @cached_property
    def _checkers(self) -> list[str]:
        return [sys.version, version("mypy"), version("ruff")]

    @cached_property
    def _cargo(self) -> list[object]:
        names = ("CARGO", "RUSTC", "RUSTFLAGS", "RUSTUP_TOOLCHAIN")
        variables = {k: v for k, v in environment().items() if k.startswith(names)}
        # Cargo also reads settings of the user and of every folder above, and what those include.
        settings = _tool("cargo", "-Zunstable-options", "config", "get", "--format=json")
        # They can name another compiler, a wrapper or a linker.
        programs = filter(None, map(shutil.which, [*re.findall(r'"([^"]+)"', settings), *variables.values()]))
        return [
            _tool("cargo", "--version"),
            _tool("rustc", "-vV"),
            _tool("clippy-driver", "--version"),
            settings,
            variables,
            [digest(Path(program)) for program in programs],
        ]

    @cached_property
    def _node(self) -> list[object]:
        return [_tool("node", "--version"), os.getenv("NODE_OPTIONS")]

    def _crate(self, imports: frozenset[Path]) -> _Crate:
        if imports not in self._crates:
            self._crates[imports] = _Crate(self.use, imports)
        return self._crates[imports]


class _Crate:
    """Which rules of a crate can reach each other. Every other file that Cargo lists counts for all of them."""

    def __init__(self, use: Path, imports: frozenset[Path]) -> None:
        self.stamps = {path: stamp(path) for path in imports if path.parent == use / "rules"}
        code = {path: _code(path) for path in imports if path.parts[0] not in _OURS}
        # The kinds come from the schema and name no rule. Nor does documentation reach the code.
        every = "".join(code.values())
        documents = {Path(name).name for name in _DOCUMENT.findall(every)}
        documents = {name for name in documents if name not in _DOCUMENT.sub("", every)}
        for path in code:
            if path == use / "schema.toml" or path.name in documents:
                code[path] = ""
        registered = re.findall(r"\w+", " ".join(name for text in code.values() for name in _REGISTRY.findall(text)))
        named = {name: use / "rules" / f"{name}.rs" for name in registered}
        self.rules = {path for path in named.values() if path in code}
        self._links: dict[Path, set[Path]] = {}
        for path, text in code.items():
            text = _REGISTRY.sub("", text)
            words = set(re.findall(r"\w+", text))
            # Reading the registry can take the example builder of any rule.
            whole = re.search(r'(?<![."])\ball\b(?!\s*[:.])', text) or _COMPUTED.search(text)
            self._links[path] = self.rules if whole else {named[name] for name in named.keys() & words} & self.rules
        # What is no rule can be used by all of them. So can a rule that does more than to define its own names.
        self._shared = self._reached({path for path in code if path not in self.rules or _OPEN.search(code[path])})

    def apart(self, rule: Path) -> set[Path]:
        return self.rules - self._shared - self._reached({rule})

    def _reached(self, seen: set[Path]) -> set[Path]:
        pending = list(seen)
        while pending:
            found = self._links.get(pending.pop(), set()) - seen
            seen |= found
            pending.extend(found)
        return seen


#: Our own crates, which know no rule.
_OURS = "rust", "engine", "digest", "schema", "compiler"
#: The list of rules, and the program that takes each of them by its name.
_REGISTRY = re.compile(r"\brules!\s*\(([\w,\s]*)\)|\bloxodrome_rules::say\(&\w+::rules::all\(\)\)")
#: A file whose name does not stand there can be any rule. Only the kinds of the schema are known.
_COMPUTED = re.compile(r"""\binclude\w*!\s*[({\[]\s*(?!["\s]|concat!\(env!\("OUT_DIR"\), "/kinds.rs"\))""")
_DOCUMENT = re.compile(r'#!?\[doc\s*=\s*include_str!\("([^"]+)"\)\]')
#: An implementation, an attribute or an unknown macro can change a rule that does not name it.
_OPEN = re.compile(
    r"\b(?:impl|mod|unsafe|extern)\b|#!?\[(?!(?:allow|expect|inline|must_use)\b)"
    r"|\b(?!(?:vec|matches|format|panic|assert|assert_eq)!)\w+!(?!=)"
)
_CHECKOUT = "Makefile", "Cargo.toml", "Cargo.lock", "rust-toolchain.toml", ".clippy.toml"
_TYPESCRIPT = "tsconfig.json", "package.json", "pnpm-lock.yaml", "node_modules/typescript/package.json"


def environment() -> dict[str, str]:
    """What a build gets. Make also hands down its own flags and the parameters of our Makefile, in small letters."""
    parameters = re.findall(r"\b([a-z_]+)=", os.getenv("MAKEFLAGS", ""))
    ours = {"_", "MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "MAKELEVEL", *parameters}
    return {name: value for name, value in os.environ.items() if name not in ours}


def _unknown() -> str:
    """Nothing equals this, so what it stands for is built each time."""
    return uuid4().hex


def _tool(*args: str) -> str:
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.PIPE).strip()
    except (OSError, subprocess.CalledProcessError):
        # The build will say what is wrong, if it needs this tool.
        return _unknown()


def _code(path: Path) -> str:
    """A file of any name can be compiled in. Lines of comments name rules without using them."""
    text = path.read_bytes().decode(errors="replace") if path.is_file() else ""
    return text if "/*" in text else re.sub(r"(?m)^\s*//.*$", "", text)


def _variables(path: Path, given: dict[bytes, str]) -> object:
    """A constant in one file can name the variable that another one reads, so take all that stand there."""
    data = path.read_bytes() if path.is_file() else b""
    if re.search(rb'env!\s*[({\[]\s*[^"\s]|\bvars(?:_os)?\s*\(', data):
        return _unknown()
    there = [name for name in given if name in data]
    words = set(re.findall(rb"\w+", data)) if there else set()
    return {os.fsdecode(name): given[name] for name in there if name in words}
