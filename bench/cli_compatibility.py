"""Compare a reference lox with this interpreter's lox, including whitespace."""

import os
import shlex
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.console import COMMANDS

# Compare a cold compile first. A successful check now warms the judge's cache.
CASES = """compile .
check .
check . bin.fill
find . Bin.level
find . Bin.level --json
describe .
types .
layout .
said . bin.fill
schema-change . schema.toml
schema-change . schema.toml --json
upgrade .
compile .
try . --json
try rules/bin_fill.py --json
judge . --map map.json
judge . --map map.json --json
judge . --map map.json --json --make
judge . --map map.json --record-passes
judge . --map map.json --json --keep run.lox
report run.lox
replay run.lox
explain bin.fill/B . --map map.json
explain bin.fill/B . --map map.json --json
find nowhere --json
watch rules/bin_fill.py --map map.json --once --json"""


def main() -> None:
    """Supply the reference executable. Report every difference before failing."""
    reference, candidate = Path(sys.argv[1]).absolute(), Path(sys.executable).with_name("lox")
    env = dict(os.environ, COLUMNS="80")
    for key in ("LOX_OUTPUT", "OPENCODE", "CLAUDECODE", "GEMINI_CLI", "CODEX_THREAD_ID"):
        env.pop(key, None)
    with TemporaryDirectory() as work:
        old, new = Path(work, "old"), Path(work, "new")
        old.mkdir()
        new.mkdir()

        differences = []

        def compare(cmd: str, cwd: str = ".") -> None:
            args = shlex.split(cmd)
            a = subprocess.run([reference, *args], cwd=old / cwd, env=env, capture_output=True)
            b = subprocess.run([candidate, *args], cwd=new / cwd, env=env, capture_output=True)
            for key in ("returncode", "stdout", "stderr"):
                if getattr(a, key) != getattr(b, key):
                    differences.append((cwd, cmd, key))
            print(a.returncode, cwd, cmd or "(bare)")

        for call in ("", "jduge", "--unknown", "check", "check . --bad", "judge --mapp file", "report --token hidden"):
            compare(call)
        compare("--help")
        for name in COMMANDS:
            if name not in ("init", "completion"):
                compare(f"{name} --help")
        compare("check .")
        for folder in (old, new):
            subprocess.run([candidate, "init"], cwd=folder, env=env, capture_output=True, check=True)
        for call in CASES.splitlines():
            compare(call)
        for folder in (old, new):
            file = folder / "rules/bin_fill.py"
            file.write_text(file.read_text().replace('fails("B", mm(801)', 'fails("B", mm(802)'))
        compare("check .")
        compare("check .", "rules")
        compare("upgrade .", "rules")
        for folder in (old, new):
            (folder / "grain-bins").mkdir()
            (folder / "grain-bins/schema.toml").write_bytes((folder / "schema.toml").read_bytes())
        compare("check .", "grain-bins")
        assert not differences, differences


if __name__ == "__main__":
    main()
