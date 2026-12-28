"""Compare ordinary park modules, reports and warm CPU time with another checkout.

Build the Python package in each tree. In each checkout run make measures,
mkdir -p target/before and
make foreign-plain rule=tests/park/rules/post_room.rs profiling=target/before.
Then run uv run --locked python -m bench.decision_cost PATH_TO_OLD_TREE.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import statistics
import subprocess
import sys
from contextlib import ExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import process_time_ns


def _bytes() -> dict[str, str]:
    from loxodrome.rules import core
    from loxodrome.rules.fuzz.builds import Builds
    from loxodrome.rules.load import printed

    folder = Path("tests/park")
    layout = printed("layout", folder / "schema.toml")
    rows = (folder / "results.json").read_text()
    result = {}
    for lang in ("py", "ts", "rs"):
        file = folder / f"rules/post_room.{lang}"
        if lang == "rs":
            wasm = Path("target/before/post_room.rs.plain.wasm").read_bytes()
        else:
            with TemporaryDirectory() as work:
                build = Builds(Path(work))
                build.stage(folder, measures=False)
                build.module(file, explain=True)
                wasm = build.plain(file, 1)
        module = ("post_room.wasm", wasm, core.digest(file.read_bytes()), "")
        run = core.Kept.capture(layout, "", "", True, [module], rows)
        report = run.output(False)[1].encode()
        assert json.loads(report)["findings"]
        for label, content in (("module", wasm), ("report", report)):
            result[f"{lang} {label}"] = hashlib.sha256(content).hexdigest()
    return result


def _worker() -> None:
    sys.path.insert(0, str(Path.cwd() / "loxodrome/src"))
    from loxodrome import _loxodrome_rs as native
    from loxodrome.rules.load import Use
    from loxodrome.rules.run import Judge, Map

    assert Path(native.__file__).resolve().is_relative_to(Path.cwd())
    checks = _bytes()
    park = Path("example/nightly")
    use = Use(park, only=park / "rules/pit_depth.py")
    pits = [{"id": f"P{i:05}", "geometry": [i, 0], "depth": 300} for i in range(100_000)]
    rows = {"crs": "OGC:CRS84", "units": {"pit": {"depth": "mm"}}, "pit": pits}
    with closing(Map.of_rows(use.schema, rows)) as on, closing(Judge(use.schema, use.rule("pit.depth"))) as rule:
        assert not on.findings
        print(json.dumps(checks), flush=True)
        for line in sys.stdin:
            if line.strip() == "done":
                return
            start = process_time_ns()
            out = rule.all(record_passes=False)
            elapsed = (process_time_ns() - start) / 1e6
            assert not (out.gaps or out.findings or out.not_in_data or out.passed)
            print(elapsed, flush=True)


def main() -> None:
    """Use the same interpreter and CPU, alternating which release runs first."""
    if sys.argv[1] == "--worker":
        _worker()
        return
    if hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    samples: list[list[float]] = [[], []]
    with ExitStack() as stack:
        pipes = []
        checks = []
        for folder in (Path(sys.argv[1]), Path.cwd()):
            child = stack.enter_context(
                subprocess.Popen(
                    [sys.executable, str(Path(__file__).resolve()), "--worker"],
                    cwd=folder,
                    text=True,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                )
            )
            assert child.stdin and child.stdout
            pipes.append((child.stdin, child.stdout))
            checks.append(json.loads(child.stdout.readline()))
        for turn in range(34):
            for i in (0, 1) if turn % 2 == 0 else (1, 0):
                send, receive = pipes[i]
                print("run", file=send, flush=True)
                value = float(receive.readline())
                if turn >= 4:
                    samples[i].append(value)
        for send, _ in pipes:
            print("done", file=send, flush=True)
    print(json.dumps({"digests": checks, "cpu_ms": samples}))
    for name, values in zip(("base", "head"), samples):
        print(name, len(values), statistics.median(values), sorted(values)[math.ceil(len(values) * 0.95) - 1])
    assert checks[0] == checks[1], "Ordinary bytes changed"


if __name__ == "__main__":
    main()
