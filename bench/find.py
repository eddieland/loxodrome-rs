"""Time a whole lox find process over 200 compiled playground rules."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import printed


def main() -> None:
    """Compile the rules once, with distinct ids, before starting the clock."""
    with TemporaryDirectory() as temp:
        root = Path(temp)
        folder = root / "playground"
        output = root / "out"
        output.mkdir()
        shutil.copytree("example/playground", folder)
        (output / "schema.json").write_text(printed("layout", folder / "schema.toml"))
        rule = folder / "rules/swing_room.py"
        for i in range(200):
            source = rule.with_name(f"swing{i}.py")
            source.write_text(rule.read_text().replace("swing.room", f"swing.room{i}"))
            shutil.copyfile(rule.with_suffix(".toml"), source.with_suffix(".toml"))
        builds = Builds(root)
        for i in range(200):
            module = builds.module(rule.with_name(f"swing{i}.py"), use=Path("example/playground"))
            (output / f"swing{i}.wasm").write_bytes(module)
        command = [sys.executable, "-m", "loxodrome.rules.command", "find", str(output), "Swing.seats", "--json"]
        times = []
        for _ in range(6):
            start = perf_counter()
            answer = subprocess.check_output(command)
            times.append(perf_counter() - start)
            assert len(json.loads(answer)["rules"]) == 200
        print(f"200 rules, first search {times[0]:.3f} s, median with index {median(times[1:]):.3f} s")


if __name__ == "__main__":
    main()
