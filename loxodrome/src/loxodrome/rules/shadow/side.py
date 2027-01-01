"""Judge one side in an interpreter of its own, where its imports find its own files."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from loxodrome.rules.errors import SchemaError

from .compare import Record

_KINDS = re.compile(rb"(?m)^\s*(?:from|import)\s+((?:\w+\.)*)kinds\b")
_OWN = "Each side runs its own package from its own folder."


def judge(folder: Path, other: Path, snapshot: Path) -> Record:
    """The full report of a folder, as `lox judge` gives it in the same environment.

    One thing is refused: a module under the package name of either side has to come from the folder
    of this one. All other imports are the environment.
    """
    root, elsewhere = _root(folder), _root(other)
    # With -P Python looks for modules where it does for the command lox, and not here first.
    command = [sys.executable, "-P", "-c", f"from {__name__} import main; main()"]
    places = [folder.resolve().relative_to(root), other.resolve().relative_to(elsewhere), snapshot]
    child = subprocess.run([*command, *map(str, places)], cwd=root, stdout=subprocess.PIPE)
    if child.returncode == 130:
        raise KeyboardInterrupt
    try:
        said, loaded = child.stdout.splitlines()[-2:]
        report: Record = json.loads(said)
        strange, report["also_runs"] = json.loads(loaded)
    except ValueError:
        raise SchemaError(f"{folder}: judge gave no readable report (exit {child.returncode}).") from None
    if strange:
        raise SchemaError(
            f"{folder}: Python took {strange} from another folder. {_OWN} "
            "Correct the import, or add the file, with every __init__.py above it."
        )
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
            f"{folder} imports {names[0]}kinds, which is not its own. {_OWN} "
            f"Write its own name in all of its imports, or keep them and put it at "
            f"{Path('copy', *names[0].split('.'))} under a new folder."
        )
    return Path.cwd() if home.is_relative_to(Path.cwd()) else home


def main() -> None:
    """Judge as `lox judge` does, in the folder where the imports begin, and add a line on what Python loaded."""
    from loxodrome.rules.command import run

    use, other, snapshot = map(Path, sys.argv[1:])
    flags = ["--record-passes", "--record-skips", f"--map={snapshot}", "--"]
    status = run(["judge", *flags, str(use)], "json", "--json")
    outside = _outside(use.resolve())
    print(json.dumps([_strange(use, other, outside), [name for name in outside if _of_project(name, outside[name])]]))
    sys.exit(status)


def _outside(home: Path) -> dict[str, Path]:
    """The loaded modules that are not from this folder, with their files."""
    found = {}
    for name, module in sorted(sys.modules.items()):
        file = getattr(module, "__file__", None)
        # A link in the folder is of the folder, and so is a file that Python found by another path.
        if isinstance(file, str) and not any(
            place.is_relative_to(home) for place in (Path(os.path.abspath(file)), Path(file).resolve())
        ):
            found[name] = Path(os.path.abspath(file))
    return found


def _of_project(name: str, file: Path) -> bool:
    """Whether a module is neither installed nor an empty `__init__.py`, which runs nothing."""
    if name.partition(".")[0] == "loxodrome" or file.is_relative_to(Path(os.__file__).parent):
        return False
    empty = file.name == "__init__.py" and file.is_file() and not file.stat().st_size
    return not empty and not {"site-packages", "dist-packages"} & set(file.parts)


def _strange(use: Path, other: Path, outside: dict[str, Path]) -> str | None:
    """A module under the package name of either side that is not from this folder."""
    # Without a package, as in `from kinds import Post`, only these two names are sure to be of the folder.
    names = [name for side in (use, other) for name in ([".".join(side.parts)] if side.parts else ["kinds", "rules"])]
    # Python runs the packages above a folder by itself. The other side can be one of them.
    above = {".".join(place.parts) for place in use.parents}
    for name in outside:
        if name not in above and f"{name}.".startswith(tuple(f"{one}." for one in names)):
            return name
    return None
