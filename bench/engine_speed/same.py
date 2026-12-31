"""Judge every map of the repository, and invented ones, with two builds of lox-judge. The bytes must be the same.

    make measures
    uv run --locked python -m bench.engine_speed.same OLD NEW [COUNT]

COUNT is how many parks to take from tests/hunt/maps.py, whole and with damage. Passes with their readings are in every
report. Each map runs with one worker, and in turn with four workers, batches on disk, a low limit of steps or as text.
"""

import itertools
import json
import random
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from importlib import import_module
from pathlib import Path
from shutil import copyfile
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.load import Loaded, Use

from tests.hunt.maps import park_map

FOLDERS = ["tests/park", "tests/frozen", "tests/survey", "tests/notices", "example/playground", "example/nightly"]
PLAIN = "tests/plain"
OUT = Path("target/speed/same")


def modules(folder: str) -> tuple[Path, list[str]]:
    """Compile the Python rules of a folder once."""
    if folder == PLAIN:
        # They have the names of rules of the park, so they get runs of their own.
        use = copy(Use(Path("tests/park")))
        files = sorted(Path(PLAIN, "rules").glob("*.py"))
        use.rules = [Loaded(import_module(".".join(one.with_suffix("").parts)), one) for one in files]
    else:
        use = Use(Path(folder))
    out = OUT / folder.replace("/", "_")
    out.mkdir(parents=True, exist_ok=True)
    (out / "schema.json").write_text(use.schema.layout)
    # Other commands build these again.
    built = [str(copyfile(one, out / one.name)) for one in sorted(Path(folder).glob("measures/*.wasm"))]
    for one in use.rules:
        said, module = out / f"{one.file.stem}.json", out / f"{one.file.stem}.wasm"
        said.write_text(one.said(use.schema))
        if core.command("compile", ["--kinds", use.schema.module.__name__, str(one.file), str(said), str(module), "1"]):
            raise SystemExit(f"{one.file} does not compile")
        built.append(str(module))
    return out / "schema.json", built


def damaged(rows: dict[str, Any], seed: int) -> dict[str, Any]:
    """Take away targets, cells and drawings, and shuffle the rows."""
    pick = random.Random(seed)
    rows = json.loads(json.dumps(rows))
    for table in rows.values():
        if not isinstance(table, list):
            continue
        pick.shuffle(table)
        if len(table) > 2:
            del table[pick.randrange(len(table))]
        for row in table:
            if isinstance(row, dict) and pick.random() < 0.1:
                names = [name for name in row if name != "id"]
                if names:
                    row[pick.choice(names)] = None
    return rows


def main() -> None:
    """Compare, and count what the reports hold."""
    old, new = sys.argv[1:3]
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 100
    maps = {folder: [str(one) for one in sorted(Path(folder).glob("**/*.json"))] for folder in FOLDERS}
    maps["example/playground"].append("example/data/playground.json")
    drawn = OUT / "drawn"
    drawn.mkdir(parents=True, exist_ok=True)
    for i in range(count):
        for name, rows in (("whole", park_map(i)), ("damaged", damaged(park_map(i), i))):
            file = drawn / f"{name}{i}.json"
            file.write_text(json.dumps(rows))
            maps["tests/park"].append(str(file))
    maps["tests/park"] += [str(one) for one in sorted(Path("target/bench").glob("*[a-z].json")) if "." not in one.stem]
    maps["tests/park"].append("bench/history/dangling.json")
    maps[PLAIN] = maps["tests/park"]
    ways = itertools.cycle([["--jobs", "4"], ["--spill"], ["--rule-steps", "20000"], ["--text"]])
    todo = []
    for folder, files in maps.items():
        schema, built = modules(folder)
        for file in files:
            for way in ([], next(ways)):
                todo.append((folder, file, way, [str(schema), file, *built]))
    seen: Counter[str] = Counter()

    def run(program: str, way: list[str], rest: list[str]) -> tuple[int, bytes, bytes]:
        with tempfile.TemporaryDirectory(dir=OUT) as folder:
            more = [*way, folder] if way == ["--spill"] else way
            passes = [] if way == ["--text"] else ["--record-passes"]
            done = subprocess.run([program, *more, *passes, *rest], capture_output=True, check=False)
            return done.returncode, done.stdout, done.stderr.replace(folder.encode(), b"")

    def both(job: tuple[str, str, list[str], list[str]]) -> tuple[Any, ...]:
        folder, file, way, rest = job
        return folder, file, way, run(old, way, rest), run(new, way, rest)

    with ThreadPoolExecutor(4) as pool:
        for _, file, way, one, other in pool.map(both, todo):
            if one != other:
                (OUT / "old").write_bytes(one[1] + one[2])
                (OUT / "new").write_bytes(other[1] + other[2])
                raise SystemExit(f"{file} {way}: another answer, see {OUT}/old and {OUT}/new")
            seen[f"exit {one[0]}"] += 1
            if way != ["--text"] and one[0] in (0, 1, 4):
                said = json.loads(one[1])
                for part in (said, said["tried"]):
                    for name in ("findings", "gaps", "passed", "stopped"):
                        seen[name] += len(part.get(name) or [])
    print(f"{len(todo)} pairs of reports have the same bytes. {dict(seen)}")


if __name__ == "__main__":
    main()
