"""The one list of rules and modules in a folder, and what becomes of each file on it."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from os.path import realpath
from pathlib import Path
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError

SOURCES = (".py", ".rs", ".ts")
MODULE = ".wasm"
#: Why nobody can tell which rule a module is.
UNKNOWN = ("cannot be read", "no id")


class Files:
    """Every source and compiled module of `rules/`, listed once for a whole command.

    A folder that cannot be read raises OSError. A link to nothing and a folder
    with such a name are on the list, so whoever takes one has to say what is
    wrong with it.
    """

    def __init__(self, use: Path) -> None:
        self.folder = use / "rules"
        self.inside = _listed(self.folder, (*SOURCES, MODULE))
        #: Without rules/ the modules that lox compile --out wrote.
        self.all = self.inside or _listed(use, (MODULE,))

    def rules(self, *endings: str, empty: bool = False) -> list[Path]:
        """One file per name in `rules/`, in this order of preference."""
        by_name: dict[str, Path] = {}
        for ending in endings or SOURCES:
            for file in self.inside:
                if file.name.endswith(ending):
                    by_name.setdefault(file.stem, file)
        if not by_name and not empty:
            raise SchemaError(f"{self.folder} has no rules. Add a Python rule with settings")
        return [by_name[name] for name in sorted(by_name)]

    def taken(self, *, make: bool = False, empty: bool = False) -> dict[Path, Path]:
        """The rules that judge takes, each with the file that says which rule it is.

        A module says so for its Rust or TypeScript source, unless make builds that
        again. Any other module is left over, as from a rule with a new name, and
        counts only in a folder without sources.
        """
        sources = self.rules(empty=True)
        if not sources:
            return {file: file for file in self.rules(MODULE, empty=empty)}
        found = {}
        for file in sources:
            module = file.with_suffix(MODULE)
            found[file] = module if file.suffix != ".py" and not make and module.is_file() else file
        return found

    def unread(self) -> str:
        """The files that nobody can read, in a sentence, or nothing."""
        dead = [str(file) for file in self.all if _read(file) is None]
        return f"Cannot read {', '.join(dead)}. Correct or remove {'it' if len(dead) == 1 else 'them'}" if dead else ""

    def left_out(
        self,
        judged: Mapping[Path, str],
        *,
        loaded: Mapping[Path, str] | None = None,
        asked: str | None = None,
        chosen: bool = False,
        make: bool = False,
    ) -> dict[str, Any] | None:
        """Say beside an answer what `unseen` names."""
        left = self.unseen(judged, loaded=loaded, asked=asked, chosen=chosen, make=make)
        if not left:
            return None
        it, one = ("it", "it") if len(left) == 1 else ("them", "one")
        why = f"Left out: {named(left)}. This answer says nothing about {it}"
        why += f", and {one} may be a rule with this id." if asked is not None else "."
        if not make and "not compiled" in left.values():
            why += " Compile Rust or TypeScript with make in a checkout."
        return {"files": list(map(str, left)), "why": why}

    def unread_ids(self, judged: Mapping[Path, str]) -> dict[str, Any] | None:
        """Say which sources in Python have an id that nobody can read beside a module that was judged.

        `unseen` takes them for one rule. But the module can be an old one of a rule with a
        new name. Nobody reads an id in Rust or TypeScript, where the module always says it.
        """
        answers = {_place(file): name for file, name in judged.items()}
        found = [
            str(file)
            for file in self.all
            if file.suffix == ".py"
            and _place(file) not in answers
            and answers.get(_place(file.with_suffix(MODULE)))
            and _read(file) is not None
            and core.rule_id(str(file)) is None
        ]
        if not found:
            return None
        why = f"Cannot read the id in {', '.join(found)}. This answer is from the module of the same name,"
        return {"files": found, "why": why + " which could be an old build of another rule."}

    def unseen(
        self,
        judged: Mapping[Path, str],
        *,
        loaded: Mapping[Path, str] | None = None,
        asked: str | None = None,
        chosen: bool = False,
        make: bool = False,
    ) -> dict[Path, str]:
        """Every file with a reason that is not one of these.

        - one of those `judged`, by its path and whatever id another file has,
        - the source or the compiled form of one that was judged. That is every file with the
          same name, unless an id that can be read says that it is another rule,
        - no rule but measurements, or
        - known to be another rule than the one that was `asked` for. If the person
          has `chosen` a file for that id, the others with this id were not wanted.

        What nobody can read is always named. `judged` and `loaded` give the id of
        each file that the caller read. Modules are read here as well.
        """
        answers = {_place(file): name for file, name in judged.items()}
        known = {**{_place(file): name for file, name in (loaded or {}).items()}, **answers}
        ids = {file: known.get(_place(file)) for file in self.all}
        ids.update({file: module_id(file) for file, name in ids.items() if name is None and file.suffix == MODULE})
        left = {}
        for file in self.all:
            if _place(file) in answers:
                continue
            forms = [file.with_suffix(ending) for ending in (*SOURCES, MODULE)]
            own = next((answers[_place(form)] for form in forms if _place(form) in answers), None)
            name = ids[file]
            if _read(file) is None:
                left[file] = UNKNOWN[0]
                continue
            if name is None and file.suffix in (".rs", ".ts"):
                # Another form speaks for one that nobody built. With make the module can be an old one.
                speaking = forms[:-1] if make else forms
                name = next((ids[form] for form in speaking if ids.get(form)), None)
            elif name is None and asked is None and own:
                name = (core.rule_id(str(file)) if file.suffix == ".py" else None) or own
            if name == "" or (name and (name == own or (asked is not None and (name != asked or chosen)))):
                continue
            left[file] = name or {".py": "not loaded", MODULE: UNKNOWN[1]}.get(file.suffix, "not compiled")
        return left


def named(left: Mapping[Path, str]) -> str:
    """The files with their reasons, as every command says them."""
    return ", ".join(f"{file} ({reason})" for file, reason in left.items())


def module_id(file: Path) -> str | None:
    """The id that a module says, or an empty one if it holds measurements. None if nobody can tell."""
    module = _read(file)
    if module is None:
        return None
    try:
        if core.measures_in(module)[1]:
            return ""
        name = json.loads(core.rule_section(module))["rule"]["id"]
    except (ValueError, KeyError, TypeError):
        return None
    return name if isinstance(name, str) else None


def _read(file: Path) -> bytes | None:
    try:
        # Never wait for a pipe.
        return file.read_bytes() if file.is_file() else None
    except OSError:
        return None


def _place(file: Path) -> Path:
    # Without following the file itself. Two links to one target are two entries.
    return Path(realpath(file.parent), file.name)


def _listed(folder: Path, endings: tuple[str, ...]) -> list[Path]:
    # Path.glob gives an empty answer for a folder that it may not read.
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        if folder.is_symlink():
            raise
        return []
    return sorted(folder / name for name in names if name.endswith(endings) and name != "__init__.py")
