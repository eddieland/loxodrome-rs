"""Run the examples, then ask strict mypy and strict Pyright for exactly the marked lines.

From the root of the checkout: uv run --locked python -m bench.quantity_patterns.check
Pyright is no dependency of this checkout. Put it on PATH.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from bench.quantity_patterns import rules

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
FILES = [HERE / name for name in ("patterns.py", "rules.py", "wrong.py")]


def marked() -> set[tuple[str, int]]:
    """Each line that has to be refused."""
    lines = (HERE / "wrong.py").read_text().splitlines()
    return {("wrong.py", at) for at, line in enumerate(lines, 1) if line.endswith("# wrong")}


def mypy() -> set[tuple[str, int]]:
    """What strict mypy refuses."""
    call = [sys.executable, "-m", "mypy", "--strict", "--python-version", "3.12", *map(str, FILES)]
    said = subprocess.run(call, cwd=ROOT, capture_output=True, text=True).stdout
    found = re.findall(r"^(?:.*/)?(\w+\.py):(\d+): error", said, re.MULTILINE)
    return {(name, int(line)) for name, line in found}


def pyright() -> set[tuple[str, int]]:
    """What strict Pyright refuses. The patterns read `_base` of a quantity as the library itself does."""
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder) / "pyrightconfig.json"
        # Pyright ignores an absolute path here.
        settings = {
            "include": [os.path.relpath(file, folder) for file in FILES],
            "extraPaths": [str(ROOT)],
            "typeCheckingMode": "strict",
            "pythonVersion": "3.12",
            "reportPrivateUsage": False,
        }
        project.write_text(json.dumps(settings))
        call = ["pyright", "--outputjson", "--pythonpath", sys.executable, "--project", str(project)]
        said = json.loads(subprocess.run(call, cwd=ROOT, capture_output=True, text=True).stdout)
    if said["summary"]["filesAnalyzed"] < len(FILES):
        raise SystemExit("pyright did not read all files")
    errors = [one for one in said["generalDiagnostics"] if one["severity"] == "error"]
    return {(Path(one["file"]).name, one["range"]["start"]["line"] + 1) for one in errors}


def main() -> int:
    """Zero if both refuse what is marked and nothing else."""
    rules.examples()
    want, bad = marked(), 0
    for name, got in (("mypy", mypy()), ("pyright", pyright())):
        print(f"{name}: refuses {len(got & want)} of {len(want)} marked lines, {len(got - want)} others")
        for file, line in sorted(got ^ want):
            bad += 1
            print(f"  {file}:{line} {'is marked and passes' if (file, line) in want else 'is refused'}")
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
