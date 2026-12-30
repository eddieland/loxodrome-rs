"""Give the ordinary mistakes to `lox compile` with no type checker, to see what loxodrome says of them itself.

    python bench/pyrefly/later.py

A `mypy.py` that finds nothing stands in the folder, so Ruff and the compiler are what is left.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from mistakes import MISTAKES

LOX = [str(Path(sys.executable).with_name("lox")), "--text", "compile", "tests/park", "--out", "out"]


def main() -> None:
    """Print a table."""
    print("| ordinary mistake | what stops it with no type checker |\n| --- | --- |")
    schema = Path("tests/park/schema.toml").resolve()
    with tempfile.TemporaryDirectory() as temporary:
        os.chdir(temporary)
        Path("mypy.py").write_text("raise SystemExit(0)\n")
        rules = Path("tests/park/rules")
        rules.mkdir(parents=True)
        shutil.copy(schema, rules.parent)
        for name, source in MISTAKES.items():
            whole = re.sub(
                r"limit=(AtMost\([^)]*)\)", r'severity="warning", limit=\1, value=5, why="A word on why.")', source
            )
            (rules / "wrong.py").write_text(whole + "\n\nEXAMPLES: list[Any] = []\n")
            got = subprocess.run(LOX, capture_output=True, text=True)
            said = re.findall(r"wrong\.py:(\d+:\d+: .*)", got.stdout + got.stderr)
            print(f"| {name} | {said[0] if got.returncode else 'nothing'} |".replace(" | None", " \\| None"))


if __name__ == "__main__":
    main()
