"""Content keys for a single invocation. Never carry a tool or source digest into the next build."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from functools import cached_property
from importlib.metadata import version
from pathlib import Path

from loxodrome import _loxodrome_rs
from loxodrome.rules import core
from loxodrome.rules.load import Loaded


def digest(path: Path) -> str:
    """Hash the bytes, even after a same-size save that preserved the timestamp."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _key(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _files(paths: Iterable[Path]) -> str:
    return _key({str(p): digest(p) if p.is_file() else None for p in paths})


class Inputs:
    """Read the common inputs once, and only for the languages being built."""

    def __init__(self, use: Path) -> None:
        self.use = use
        self._libraries: dict[tuple[Path, ...], str] = {}

    def python(self, one: Loaded, declared: str, flags: list[str]) -> str:
        """Compare the loaded declaration too. Trusted Python can construct examples at import time."""
        return _key(
            self._python,
            self.schema,
            core.compiler_sources(str(one.file)),
            one.settings,
            declared,
            one.times,
            flags,
            bool(one.rule._received),
        )

    @cached_property
    def schema(self) -> str:
        """Include the installed editions of custom measurements."""
        return _files([self.use / "schema.toml", *(self.use / "measures").glob("*.wasm")])

    @cached_property
    def _python(self) -> str:
        library = Path(__file__).parent
        return _key(
            sys.version,
            version("mypy"),
            version("ruff"),
            digest(Path(_loxodrome_rs.__file__)),
            _files([library / "rule.toml", *library.glob("*.py")]),
        )

    def foreign(self, file: Path, target: str, imports: list[Path]) -> str:
        """Make chooses different recipes for a normal module and one with source locations."""
        # Many projects read exactly the same TypeScript declarations.
        libraries = tuple(p for p in imports if "node_modules" in p.parts)
        if libraries not in self._libraries:
            self._libraries[libraries] = _files(libraries)
        files = [file, file.with_suffix(".toml"), self.use / "budgets.toml"]
        files.extend(p for p in imports if "node_modules" not in p.parts)
        # The notice fixtures borrow Python's decorator settings.
        if self.use == Path("tests/notices"):
            files.append(file.with_suffix(".py"))
        language = self._typescript if file.suffix == ".ts" else self._rust_rule(file)
        return _key(target, self.schema, self._checkout, language, self._libraries[libraries], _files(files))

    @cached_property
    def rust_kinds(self) -> str:
        """Cargo still uses timestamps for build scripts, even with checksum freshness."""
        return _files([self.use / "schema.toml", *self.use.glob("words*.rs")])

    def measurements(self) -> str:
        """The module of custom measurements is built before loading its own edition."""
        sources = self.use / "measures"
        paths = (p for p in sources.rglob("*") if p.is_file() and p.suffix != ".wasm")
        return _key(self._checkout, self._rust, self.rust_kinds, _files(paths))

    @cached_property
    def _checkout(self) -> str:
        paths = [
            Path(name)
            for name in (
                "Makefile",
                "Cargo.toml",
                "Cargo.lock",
                "rust-toolchain.toml",
                ".cargo/config",
                ".cargo/config.toml",
            )
        ]
        flags = {
            k: v
            for k, v in os.environ.items()
            if k.startswith(
                ("CARGO_PROFILE_", "CARGO_TARGET_", "RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS", "RUSTC", "RUSTUP_TOOLCHAIN")
            )
        }
        return _key(
            _tool("make", "--version"),
            _tool("cargo", "--version"),
            _tool("rustc", "-vV"),
            flags,
            _files(paths),
            _crates("schema", "engine", "digest"),
        )

    @cached_property
    def _typescript(self) -> str:
        paths = [
            Path("tsconfig.json"),
            Path("package.json"),
            Path("pnpm-lock.yaml"),
            Path("node_modules/typescript/package.json"),
            self.use / "words.ts",
            *Path("typescript").rglob("*"),
        ]
        return _key(_tool("node", "--version"), os.getenv("NODE_OPTIONS"), _files(paths), _crates("compiler"))

    @cached_property
    def _rust(self) -> str:
        return _key(_tool("clippy-driver", "--version"), _files([Path(".clippy.toml")]), _crates("rust"))

    @cached_property
    def _crate(self) -> str:
        paths = [
            p
            for p in self.use.rglob("*.rs")
            if p.parent != self.use / "rules" and not p.is_relative_to(self.use / "target")
        ]
        # Shared code can itself refer back to a rule. Ignore the registry's
        # list of modules and doc comments when looking for those references.
        shared = set()
        for path in paths:
            text = re.sub(r"(?m)^\s*//.*$", "", path.read_text(encoding="utf-8"))
            text = re.sub(r"rules!\s*\([\w,\s]*\)", "", text)
            for name in self._rules.keys() & set(re.findall(r"\w+", text)):
                shared.update(self._siblings(self._rules[name]))
        # Trait implementations and exported macros can affect an unnamed caller.
        for rule, names in self._names.items():
            if names & {"impl", "macro_export"}:
                shared.update(self._siblings(rule))
        return _files([self.use / "Cargo.toml", *paths, *shared])

    def _rust_rule(self, file: Path) -> str:
        # The registry lists all the rules. A rule can also import a sibling
        # directly (including a re-export of another rule's examples).
        return _key(self._rust, self._crate, _files(self._siblings(file) - {file}))

    @cached_property
    def _rules(self) -> dict[str, Path]:
        return {path.stem: path for path in (self.use / "rules").glob("*.rs")}

    @cached_property
    def _names(self) -> dict[Path, set[str]]:
        return {p: set(re.findall(r"\w+", p.read_text(encoding="utf-8"))) for p in self._rules.values()}

    def _siblings(self, file: Path) -> set[Path]:
        seen = {file}
        pending = [file]
        while pending:
            names = self._names[pending.pop()]
            # Reading the registry can take the example builder of any rule.
            if "all" in names and ("super" in names or "rules" in names):
                return set(self._rules.values())
            for name in self._rules.keys() & names:
                path = self._rules[name]
                if path not in seen:
                    seen.add(path)
                    pending.append(path)
        return seen


def _tool(*args: str) -> str:
    return subprocess.check_output(args, text=True).strip()


def _crates(*names: str) -> str:
    files = []
    for name in names:
        root = Path(name)
        files.extend([root / "Cargo.toml", root / "build.rs", *(root / "src").rglob("*")])
    return _files(files)
