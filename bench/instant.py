"""Time saves to terminal verdicts on 32 park rows. Run .venv/bin/python -m bench.instant after make types measures."""

import argparse
import json
import math
import os
import select
import shutil
import signal
import statistics
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from typing import Any
from unittest.mock import patch

RULE = Path("tests/park/rules/post_clear.py")


def checkout(root: Path) -> None:
    """Use the whole park crate so Rust edits are real. Leave the original files untouched."""
    files = "Makefile Cargo.toml Cargo.lock rust-toolchain.toml tsconfig.json package.json package-lock.json"
    for name in files.split():
        shutil.copyfile(name, root / name)
    for name in (
        "engine schema compiler digest profile host python rust loxodrome-rs "
        "example/playground tests/park tests/survey tests/frozen typescript"
    ).split():
        shutil.copytree(name, root / name, ignore=shutil.ignore_patterns("__pycache__", "kinds.py", "kinds.ts"))
    (root / "node_modules").symlink_to(Path("node_modules").resolve())


def _park() -> str:
    # P0 and P1 are 300.12 mm apart. Moving the search radius past them changes both answers.
    posts, slides = [], []
    for i in range(16):
        x = i * 100_000
        posts.append(dict(id=f"P{i}", geometry=[2696 if i == 1 else x, 0]))
        h = (15000, 10000, 17800, 18500, 15800, 16800, 17000, 7000, 21000, 16000)[i % 10]
        owner = i if i % 10 == 7 else (i + 1) % 16
        slides.append(dict(id=f"S{i}", geometry=[[x - 9000, h], [x + 9000, h]], posts=[f"P{owner}"]))
    return json.dumps(dict(crs="OGC:CRS84", net=[], post=posts, slide=slides), separators=(",", ":"))


def _watch() -> int:
    from loxodrome.rules import core
    from loxodrome.rules.command import main
    from loxodrome.rules.watch_build import Compiler

    samples: dict[str, list[float]] = {"build": [], "judge": []}

    def timed(method: Callable[..., Any]) -> Callable[..., Any]:
        def call(*args: Any, **kwargs: Any) -> Any:
            start = perf_counter_ns()
            result = method(*args, **kwargs)
            samples[method.__name__].append((perf_counter_ns() - start) / 1e6)
            return result

        return call

    with (
        patch.object(Compiler, "build", timed(Compiler.build)),
        patch.object(core.WatchRule, "judge", timed(core.WatchRule.judge)),
    ):
        status = main()
    Path("../times.json").write_text(json.dumps(samples))
    return status


def _run(root: Path, language: str, turns: int) -> None:
    root.mkdir()
    checkout(root)
    (root / "park.json").write_text(_park())
    source = RULE.with_suffix("." + language)
    rule = source.read_text()
    literal = "mm(300.0)" if language == "rs" else "mm(300)"
    assert rule.count(literal) == 1 and 1 <= turns <= 1000
    command: list[str | Path] = [sys.executable, Path(__file__).resolve(), "watch", source, "--map", "park.json"]
    wall = []
    with subprocess.Popen(command, cwd=root, stdout=subprocess.PIPE) as proc:
        try:
            assert proc.stdout
            for i in range(turns + 1):
                if i:
                    radius = 300 + (0.30 if i % 2 else 0.01) + i / 10000
                    pending = root.parent / "new"
                    pending.write_text(rule.replace(literal, f"mm({radius:.4f})"))
                    pending.replace(root / source)
                start = perf_counter_ns()
                assert select.select([proc.stdout], [], [], 600)[0], "no answer"
                message = os.read(proc.stdout.fileno(), 4096)
                elapsed = (perf_counter_ns() - start) / 1e6
                if not i:
                    assert message.count(b"  passed\n") == 10 and b"post.clear/P11" in message, message
                    continue
                label = "new" if i % 2 else "gone"
                expected = "".join(f"{label} finding post.clear/P{n}  error 0 mm (limit 1500)\n" for n in (0, 1))
                assert message == expected.encode(), message
                wall.append(elapsed)
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                assert proc.wait(30) == 130
    samples = json.loads((root.parent / "times.json").read_text())
    for phase, values in dict(save=wall, **samples).items():
        # Skip the initial build, including any retries during import discovery.
        data = values[-turns:]
        assert len(data) == turns
        p95 = sorted(data)[math.ceil(0.95 * turns) - 1]
        print(language, phase, turns, f"ms median {statistics.median(data):.3f} p95 {p95:.3f}", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["watch"]:
        sys.exit(_watch())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--languages", default="py,ts,rs")
    parser.add_argument("--turns", type=int, default=11)
    args = parser.parse_args()
    for name in args.languages.split(","):
        with TemporaryDirectory() as tmp:
            _run(Path(tmp) / "checkout", name, args.turns)
