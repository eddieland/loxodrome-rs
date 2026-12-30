"""Time both type checkers on rules as `lox check` calls them, from a process start to its end.

    python bench/pyrefly/time.py [ROUNDS]

Each count of rules is made of copies of the park's good ones. A cold run of mypy has no `.mypy_cache`.
An edit adds a line to one rule. pyrefly keeps nothing on disk, so all of its runs are cold.
"""

import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from compare import MYPY, PYREFLY


def run(tool: list[str], folder: Path, files: list[str], group: int) -> float:
    """Give the milliseconds for all files, so many to a process, when nothing is wrong."""
    start = time.perf_counter()
    for at in range(0, len(files), group):
        command = [sys.executable, "-m", *tool, *files[at : at + group]]
        got = subprocess.run(command, cwd=folder, capture_output=True, text=True)
        if got.returncode:
            raise SystemExit(got.stdout + got.stderr)
    return (time.perf_counter() - start) * 1000


def middle(once: Callable[[], float], rounds: int) -> str:
    """Give the median and the range."""
    all_ = [once() for _ in range(rounds)]
    return f"{statistics.median(all_):.0f} ms ({min(all_):.0f} to {max(all_):.0f})"


def row(good: list[Path], count: int, group: int, rounds: int, root: Path) -> str:
    """Time both on this many rules."""
    shutil.copytree("tests/park", root / "tests/park", ignore=shutil.ignore_patterns("*.pyc", "rules"))
    (root / "tests/park/rules").mkdir()
    files = [f"tests/park/rules/r{i}.py" for i in range(count)]
    for i, file in enumerate(files):
        shutil.copy(good[i % len(good)], root / file)

    def cold() -> float:
        shutil.rmtree(root / ".mypy_cache", ignore_errors=True)
        return run(MYPY, root, files, group)

    def edited() -> float:
        with (root / files[0]).open("a") as rule:
            rule.write(f"_X{time.time_ns()}: int = 1\n")
        return run(MYPY, root, files, group)

    cells = [middle(cold, rounds)]
    cells.append(middle(lambda: run(MYPY, root, files, group), rounds))
    cells.append(middle(edited, rounds))
    cells.append(middle(lambda: run(PYREFLY, root, files, group), rounds))
    return f"| {count}, {group} to a process | {' | '.join(cells)} |"


def main() -> None:
    """Print a table."""
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    good = [f for f in sorted(Path("tests/park/rules").glob("*.py")) if f.name != "__init__.py"]
    print("| rules | mypy, no cache | mypy, nothing changed | mypy, one edited | pyrefly |")
    print("| --- | --- | --- | --- | --- |")
    # `lox` gives a checker 64 files at a time.
    for count, group in ((1, 1), (100, 100), (1000, 1000), (1000, 64)):
        with tempfile.TemporaryDirectory() as temporary:
            print(row(good, count, group, rounds, Path(temporary)), flush=True)


if __name__ == "__main__":
    main()
