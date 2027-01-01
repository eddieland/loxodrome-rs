"""Judge one side in an interpreter of its own, where its imports find its own files."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import sysconfig
from pathlib import Path

from loxodrome import output
from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError

from .compare import Record

_KINDS = re.compile(rb"(?m)^\s*(?:from|import)\s+((?:\w+\.)*)kinds\b")
_TAKEN = (
    "Python took {name} from another folder. Give {use} a file of its own for it, with every __init__.py above, "
    "or take the other folder out of Python's path."
)


def judge(folder: Path, other: Path, snapshot: Path) -> Record:
    """The full report of a folder. It is refused if it would run files of the other one."""
    root, home, elsewhere = _root(folder), folder.resolve(), _root(other)
    # Two folders below one root could share a file, and then neither side says whose it is.
    inside = home if root == elsewhere else root
    command = [sys.executable, "-c", f"from {__name__} import main; main()"]
    places = [home.relative_to(root), inside, other.resolve(), elsewhere, snapshot]
    child = subprocess.run([*command, *map(str, places)], cwd=root, stdout=subprocess.PIPE)
    if child.returncode == 130:
        raise KeyboardInterrupt
    try:
        report: Record = json.loads(child.stdout.splitlines()[-1])
    except (ValueError, IndexError):
        raise SchemaError(f"{folder}: judge gave no readable report (exit {child.returncode}).") from None
    if child.returncode not in (0, 1, 3, 4) or "findings" not in report:
        why = " ".join(issue["message"] for issue in report["cli"]["problems"])
        raise SchemaError(f"{folder}: {why or 'judge gave no report'}")
    # Python names a file by its place on this machine. Keep the part that an import would name.
    machine = sorted({str(root), str(snapshot.parent), *filter(None, sys.path)}, key=len, reverse=True)
    parts = (report, report["tried"])
    said = [(row, "why") for part in parts for row in part["stopped"]]
    said += [(row, "text") for row in report["problems"]] + [(row, "message") for row in report["cli"]["problems"]]
    for row, field in said:
        for place in machine:
            row[field] = row[field].replace(place + os.sep, "")
    return report


def _root(folder: Path) -> Path:
    """Where the imports of a folder begin, read from how its rules import their kinds."""
    if not (folder / "schema.toml").is_file():
        raise SchemaError(f"{folder} has no schema.toml")
    home = folder.resolve()
    found: set[str] = {name.decode() for file in home.glob("rules/*.py") for name in _KINDS.findall(file.read_bytes())}
    names: list[str] = sorted(found, key=len, reverse=True)
    for name in names:
        package = tuple(name.split(".")[:-1])
        if home.parts[len(home.parts) - len(package) :] == package:
            return home.parents[len(package) - 1] if package else home
    if names:
        raise SchemaError(
            f"{folder} imports {names[0]}kinds, which is not its own. Each side runs only its own files. "
            f"Write its own name in all of its imports, or keep them and put it at "
            f"{Path('copy', *names[0].split('.'))} under a new folder."
        )
    return Path.cwd() if home.is_relative_to(Path.cwd()) else home


def main() -> None:
    """Judge as `lox judge` does, in the folder where the imports begin. The last line is the report."""
    from loxodrome.rules.command import run

    use, inside, other, elsewhere, snapshot = map(Path, sys.argv[1:])
    status, why = 2, _foreign(use, inside, other)
    if not why:
        flags = ["--record-passes", "--record-skips", f"--map={snapshot}", "--"]
        status = run(["judge", *flags, str(use)], "json", "--json")
        why = _foreign(use, inside, other) or _taken(use, other, elsewhere)
    if why:
        output.emit("judge", 2, {}, issues=[output.problem(why, "Give each side its own files.")])
        status = 2
    sys.exit(status)


def _foreign(use: Path, inside: Path, other: Path) -> str | None:
    """Whether a rule reads a file that is not of this side, by its imports or by what Python loaded."""
    home = use.resolve()
    for rule in sorted(use.glob("rules/*.py")):
        try:
            sources = core.compiler_sources(str(rule))
        except ValueError:
            continue  # Judge says why.
        for name, _ in sources:
            file = Path.cwd() / f"{name.replace('.', '/')}.py"
            real = file.resolve()
            if not file.is_relative_to(inside) or (real.is_relative_to(other) and not real.is_relative_to(home)):
                return f"{rule} runs {name}, which is outside {use}. Each side runs only its own files."
            loaded = getattr(sys.modules.get(name), "__file__", None)
            if loaded and Path(loaded).resolve() != real:
                return _TAKEN.format(name=name, use=use)
    return None


def _taken(use: Path, other: Path, elsewhere: Path) -> str | None:
    """Whether Python loaded a file of the other side, also one that this side does not have."""
    home, here = use.resolve(), Path.cwd()
    # The environment of a project can lie in its folder. What is installed there belongs to neither side.
    paths = sysconfig.get_paths()
    installed = [Path(paths[name]).resolve() for name in ("stdlib", "platstdlib", "purelib", "platlib")]
    for name, module in sorted(sys.modules.items()):
        file = getattr(module, "__file__", None)
        if not isinstance(file, str) or name.partition(".")[0] == "loxodrome":
            continue
        real = Path(file).resolve()
        theirs = (real.is_relative_to(other) and not real.is_relative_to(home)) or (
            real.is_relative_to(elsewhere) and not real.is_relative_to(here)
        )
        if theirs and not any(real.is_relative_to(place) for place in installed):
            return _TAKEN.format(name=name, use=use)
    return None
