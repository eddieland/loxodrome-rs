"""Time a whole lox find process over 200 compiled park rules."""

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
        output = root / "out"
        output.mkdir()
        builds = Builds(root)
        use = Path("tests/park")
        builds.stage(use)
        folder = builds.root / use
        (output / "schema.json").write_text(printed("layout", folder / "schema.toml"))
        for module in (folder / "measures").glob("*.wasm"):
            shutil.copyfile(module, output / module.name)
        rules = sorted(f for f in (folder / "rules").glob("*.py") if f.with_suffix(".toml").is_file())
        for i in range(200):
            rule = rules[i % len(rules)]
            name = rule.stem.replace("_", ".")
            source = rule.with_name(f"sample{i}.py")
            source.write_text(rule.read_text().replace(f'"{name}"', f'"{name}{i}"'))
            shutil.copyfile(rule.with_suffix(".toml"), source.with_suffix(".toml"))
            (output / f"sample{i}.wasm").write_bytes(builds.module(source, use=use))
        # Every rule qualifies. Include full JSON evidence and process startup.
        command = [
            sys.executable,
            "-m",
            "loxodrome.rules.command",
            "find",
            str(output),
            "--without",
            "Property",
            "--json",
        ]
        times = []
        for _ in range(6):
            start = perf_counter()
            answer = subprocess.check_output(command)
            times.append(perf_counter() - start)
            assert len(json.loads(answer)["rules"]) == 200
        print(f"200 rules, first search {times[0]:.3f} s, median with index {median(times[1:]):.3f} s")


if __name__ == "__main__":
    main()
