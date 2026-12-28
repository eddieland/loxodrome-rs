"""Install the skills shipped in this wheel. Never fetch a different edition."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def install(folder: Path, *, check: bool = False) -> int:
    """Check the whole plan before changing any files owned by the project."""
    source = Path(__file__).parent.parent / "skills"
    pages = {str(p.relative_to(source)): p.read_bytes() for p in sorted(source.glob("lox-*/**/*.md"))}
    if not pages:
        raise OSError("This package contains no skills.")
    root = folder / ".agents/skills"
    other = folder / ".claude/skills"
    record = root / ".loxodrome.json"
    for directory in (root.parent, root, other.parent, other):
        _directory(directory)
    _regular(record)
    previous = _read(record)
    current = {name: _digest(content) for name, content in pages.items()}
    writes: dict[Path, bytes] = {}
    retired = []
    links = {}
    conflicts = []
    names = previous.keys() | current.keys()
    for name in sorted(names):
        path = root / name
        _directory(root / Path(name).parts[0])
        _directory(path.parent)
        _regular(path)
        existing = _digest(path.read_bytes()) if path.exists() else None
        if existing == current.get(name):
            continue
        if existing is not None and existing != previous.get(name):
            conflicts.append(path)
        elif name in pages:
            writes[path] = pages[name]
        else:
            retired.append(path)

    for name in sorted({Path(n).parts[0] for n in names}):
        link = other / name
        target = Path("../../.agents/skills") / name
        if link.is_symlink() and link.readlink() == target:
            if f"{name}/SKILL.md" not in pages:
                retired.append(link)
        elif link.exists() or link.is_symlink():
            conflicts.append(link)
        elif f"{name}/SKILL.md" in pages:
            links[link] = target

    if conflicts:
        print("Local changes. Move these aside or restore them before updating:", file=sys.stderr)
        for path in conflicts:
            print(f"  {path}", file=sys.stderr)
        return 1
    if not (writes or retired or links) and current == previous:
        print(f"Skills match the installed package in {root}.")
        return 0
    if check:
        print(f"Skills missing or outdated in {root}. Run lox skills in the project root.")
        return 1
    for path, content in writes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        _write(path, content)
    for path in retired:
        path.unlink()
    for link, target in links.items():
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target, target_is_directory=True)
    if current != previous:
        _write(record, (json.dumps(current, indent=2, sort_keys=True) + "\n").encode())
    print(f"Installed skills in {root} with links in {other}.")
    return 0


def _directory(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise OSError(f"Expected a directory, without links, at {path}.")


def _regular(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise OSError(f"Expected a regular file at {path}.")


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _read(record: Path) -> dict[str, str]:
    if not record.exists():
        return {}
    try:
        saved = json.loads(record.read_bytes())
    except ValueError as error:
        raise OSError(f"Cannot read {record}.") from error
    if not isinstance(saved, dict) or not all(
        re.fullmatch(r"lox-[a-z-]+/(SKILL|references/[a-z-]+)\.md", name)
        and isinstance(value, str)
        and re.fullmatch("[0-9a-f]{64}", value)
        for name, value in saved.items()
    ):
        raise OSError(f"Invalid skill list in {record}.")
    return saved


def _write(path: Path, content: bytes) -> None:
    # Replace the directory entry. A hard link elsewhere must keep its contents.
    with TemporaryDirectory(dir=path.parent) as temp:
        new = Path(temp) / path.name
        new.write_bytes(content)
        new.replace(path)
