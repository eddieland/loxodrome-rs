"""Compile the park rules with two compilers and compare the modules byte by byte.

python -m bench.quantity_patterns.modules MAIN HEIGHT, where each is a `lox-compile` and the second has `height.diff`.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from loxodrome.rules import SchemaError
from loxodrome.rules.load import Use

PARK = Path("tests/park")


def main(compilers: list[str]) -> None:
    """Print each rule that differs and how many do not."""
    same = 0
    with tempfile.TemporaryDirectory() as folder:
        said, out = Path(folder) / "said.json", Path(folder) / "out.wasm"
        for file in sorted((PARK / "rules").glob("[!_]*.py")):
            loaded = Use(PARK, file)
            rule = loaded.rule(str(file))
            try:
                said.write_text(rule.said(loaded.schema) + "\n")
            except SchemaError as problem:
                print(f"left out: {problem}")
                continue
            built: list[bytes | str] = []
            for compiler in compilers:
                call = [compiler, "--kinds", loaded.schema.module.__name__, *map(str, (file, said, out, rule.times))]
                done = subprocess.run(call, capture_output=True, text=True)
                built.append((done.stdout + done.stderr).strip() if done.returncode else out.read_bytes())
            if isinstance(built[0], str):
                raise SystemExit(built[0])
            if built[0] == built[1]:
                same += 1
            else:
                print(built[1] if isinstance(built[1], str) else f"{file}: other bytes")
    print(f"{same} modules have the same bytes")


if __name__ == "__main__":
    main(sys.argv[1:])
