"""Content keys for a single invocation. Never carry a tool or source digest into the next build."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from importlib.metadata import version
from pathlib import Path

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
                files.extend([*self._words, *self._shared, *self._siblings(file)])
        return self._key([target, tools], files)

    @cached_property
    def rust_kinds(self) -> str:
        """Cargo compares only the times of what a build script reads, even with checksum freshness."""
        return self._key([], [self.use / "schema.toml", *self._words]).text

    def _key(self, parts: list[object], files: Iterable[Path]) -> Key:
        paths = frozenset(files)
        for path in paths - self._read.keys():
            # Look at the time first, so that a save between the two counts as one after the reading.
            self._read[path] = stamp(path), _content(path)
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
        return [
            _tool("cargo", "--version"),
            _tool("rustc", "-vV"),
            _tool("clippy-driver", "--version"),
            # Cargo also reads settings of the user and of every folder above, and what those include.
            _tool("cargo", "-Zunstable-options", "config", "get", "--format=json"),
            {k: v for k, v in os.environ.items() if k.startswith(names)},
        ]

    @cached_property
    def _node(self) -> list[object]:
        return [_tool("node", "--version"), os.getenv("NODE_OPTIONS")]

    @cached_property
    def _shared(self) -> set[Path]:
        """The rules that the rest of the crate refers back to, so that any rule can reach them."""
        shared = set()
        for path in self.use.rglob("*.rs"):
            # `say.rs` takes every rule by name, one after the other.
            if path.parent == self.use / "rules" or path == self.use / "say.rs":
                continue
            # Ignore the registry's list of modules, and comments.
            text = re.sub(r"(?m)^\s*//.*$", "", path.read_text(encoding="utf-8"))
            names = set(re.findall(r"\w+", re.sub(r"rules!\s*\([\w,\s]*\)", "", text)))
            shared |= self._reached(names)
        # Trait implementations and exported macros can affect an unnamed caller.
        for rule, names in self._names.items():
            if names & {"impl", "macro_export"}:
                shared |= self._siblings(rule)
        return shared

    @cached_property
    def _rules(self) -> dict[str, Path]:
        return {path.stem: path for path in (self.use / "rules").glob("*.rs")}

    @cached_property
    def _names(self) -> dict[Path, set[str]]:
        return {p: set(re.findall(r"\w+", p.read_text(encoding="utf-8"))) for p in self._rules.values()}

    def _siblings(self, file: Path) -> set[Path]:
        """A rule can import another one directly, including a re-export of its examples."""
        return {file} | self._reached(self._names[file])

    def _reached(self, names: set[str]) -> set[Path]:
        seen: set[Path] = set()
        pending = [names]
        while pending:
            names = pending.pop()
            # Reading the registry can take the example builder of any rule.
            if "all" in names and names & {"super", "rules"}:
                return set(self._rules.values())
            found = {self._rules[name] for name in self._rules.keys() & names} - seen
            seen |= found
            pending.extend(self._names[path] for path in found)
        return seen


_CHECKOUT = "Makefile", "Cargo.toml", "Cargo.lock", "rust-toolchain.toml", ".clippy.toml"
_TYPESCRIPT = "tsconfig.json", "package.json", "pnpm-lock.yaml", "node_modules/typescript/package.json"


def _tool(*args: str) -> str:
    return subprocess.check_output(args, text=True, stderr=subprocess.PIPE).strip()


def _content(path: Path) -> object:
    if not path.is_file():
        return None
    if path.suffix != ".rs" or b"env" not in (data := path.read_bytes()):
        return digest(path)
    # `env!("SEATS")` and a build script compile the environment in. Take every quoted name that stands there.
    asked = {name.decode() for name in re.findall(rb'"(\w+)"', data)}
    return hashlib.sha256(data).hexdigest(), {name: os.environ[name] for name in sorted(asked & os.environ.keys())}
