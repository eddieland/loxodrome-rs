"""The files of a rule folder that an answer says nothing about."""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from os.path import realpath
from pathlib import Path
from typing import Any

from loxodrome.rules import core

SOURCES = (".py", ".rs", ".ts")


def files(use: Path) -> list[Path]:
    """Every source and module, also a link to nothing or a folder with such a name."""
    all = [file for file in (use / "rules").glob("*") if file.suffix in (*SOURCES, ".wasm")]
    # Without rules/ it is what lox compile --out wrote.
    return sorted(file for file in all or use.glob("*.wasm") if file.name != "__init__.py")


def module_id(file: Path) -> str | None:
    """The id that a module says, or an empty one if it holds measurements. None if nobody can tell."""
    try:
        module = file.read_bytes()
        if core.measures_in(module)[1]:
            return ""
        name = json.loads(core.rule_section(module))["rule"]["id"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return name if isinstance(name, str) else None


def left_out(
    use: Path, loaded: Mapping[Path, str], answered: Collection[str], asked: str | None = None, *, make: bool = False
) -> dict[str, Any] | None:
    """Begin with every file and take off only what was looked at for this very question.

    `loaded` has the id of each file that the caller read. Modules are read here
    as well. A file comes off if it holds measurements, if its rule is one of
    those `answered`, or if it is not the one that was `asked` for. Whatever is
    still there has to be named beside the answer, with any options.
    """
    known = {realpath(file): name for file, name in loaded.items()}
    ids: dict[Path, str | None] = {}
    for file in files(use):
        name = known.get(realpath(file))
        ids[file] = module_id(file) if name is None and file.suffix == ".wasm" else name

    def is_off(file: Path) -> bool:
        name = ids.get(file)
        return name is not None and (not name or name in answered or (asked is not None and name != asked))

    def stands(file: Path) -> Path:
        """Files of one name are one rule. As in judge its source in Python comes first, and then the one in Rust."""
        if file.suffix not in (".rs", ".ts") or ids[file] is not None:
            return file
        # Only its module can speak for one that nobody built. With make that can be an old one.
        others = [file.with_suffix(end) for end in (".py", ".rs", *(() if make else (".wasm",)))]
        # Measurements say nothing about the source beside them.
        return next((other for other in others if ids.get(other)), file)

    left = [file for file in ids if not is_off(stands(file))]
    if not left:
        return None
    it, one = ("it", "it") if len(left) == 1 else ("them", "one")
    why = f"Left out: {', '.join(map(str, left))}. This answer says nothing about {it}"
    why += f", and {one} may be a rule with this id." if asked is not None else "."
    if not make and any(file.suffix in (".rs", ".ts") for file in left):
        why += " Compile Rust or TypeScript with make in a checkout."
    return {"files": list(map(str, left)), "why": why}
