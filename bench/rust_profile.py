"""Time Rust terminal saves and replay the saved guests on one host. See isolated-save.md."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shlex
import statistics
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

from loxodrome.rules import core
from loxodrome.rules.load import printed
from loxodrome.rules.watch_build import Compiler, Module

if TYPE_CHECKING or __package__:
    from . import instant_terminal
    from .instant import PARK, RULE, park
else:
    import instant_terminal
    from instant import PARK, RULE, park

POST = RULE.with_suffix(".rs")
STEEP = POST.with_name("chute_steep.rs")


def probe(out: Path) -> int:
    """Run the installed CLI with two stopwatches. Write samples only on exit."""
    from loxodrome.rules.command import main

    if "--once" in sys.argv:
        return main()
    build, guest = Compiler.build, core.WatchRule
    samples = []
    modules: list[bytes] = []

    def timed(compiler: Compiler, observe: bool) -> Module:
        start = monotonic_ns()
        module = build(compiler, observe)
        elapsed = (monotonic_ns() - start) / 1e6
        assert compiler.rust.session and not compiler.why, compiler.why
        samples.append(dict(build=elapsed))
        if not modules:
            modules.append(module.wasm)
        return module

    class Timer:
        def __init__(self, *args: Any) -> None:
            self.rule = guest(*args)

        def __getattr__(self, name: str) -> Any:
            return getattr(self.rule, name)

        def judge(self, profile: str, aside: bool) -> tuple[str, int]:
            start = monotonic_ns()
            result = self.rule.judge(profile, aside)
            samples[-1]["judge"] = (monotonic_ns() - start) / 1e6
            assert not aside and result[1] == 16
            return result

    with patch.object(Compiler, "build", timed), patch.object(core, "WatchRule", Timer):
        status = main()
    (out / "post_clear.wasm").write_bytes(modules[0])
    (out / "stages.json").write_text(json.dumps(samples))
    return status


def summary(values: list[float]) -> str:
    """Median and nearest-rank p95 in milliseconds."""
    return f"{statistics.median(values):.3f} / {sorted(values)[math.ceil(0.95 * len(values)) - 1]:.3f}"


def saves(out: Path, turns: int) -> None:
    """Measure the ordinary terminal workload, retaining the unedited guests for replay."""
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        launcher = Path(tmp) / "lox"
        command = shlex.join([sys.executable, str(Path(__file__).resolve()), "--probe", str(out)])
        launcher.write_text(f'#!/bin/sh\nexec {command} "$@"\n')
        launcher.chmod(0o700)
        root = Path(tmp) / "checkout"
        root.mkdir()
        with patch.object(instant_terminal, "LOX", launcher):
            instant_terminal.run(root, 32, "rs", turns)
        samples = json.loads((out / "stages.json").read_text())
        assert len(samples) == turns + 1
        for part in ("build", "judge"):
            print(part, summary([s[part] for s in samples[1:]]), file=sys.stderr)
        compiler = Compiler(Path(tmp), STEEP)
        try:
            module = compiler.build(False)
            assert compiler.rust.session, "expected private build"
            (out / "chute_steep.wasm").write_bytes(module.wasm)
        finally:
            compiler.close()


def chutes(count: int) -> str:
    """Each surveyed chute has 128 stretches. One in eight has a steep middle stretch."""
    rows = []
    for i in range(count):
        points = [
            [j * 18000, i * 100000, 50000 - 100 * j - (1600 if i % 8 == 0 and j >= 64 else 0)] for j in range(129)
        ]
        rows.append(dict(id=f"C{i}", geometry=points))
    return json.dumps(dict(crs="OGC:CRS84", chute=rows))


def replay(old: Path, new: Path, source: Path, rows: str, calls: int, turns: int) -> None:
    """Compare two prebuilt guests on one indexed map. Each turn must judge every subject."""
    layout = printed("layout", PARK / "schema.toml")
    settings = source.with_suffix(".toml").read_text()
    measures = [core.Measures(layout, p.read_bytes()) for p in sorted((PARK / "measures").glob("*.wasm"))]
    rules = {}
    digests = {}
    for label, folder in (("old", old), ("rule", new)):
        wasm = (folder / f"{source.stem}.wasm").read_bytes()
        rule = core.WatchRule(layout, wasm, measures, 1, False)
        assert not rule.lay(layout, settings, "")
        assert not any(errors for _, errors in rule.check(layout, core.rule_section(wasm)))
        rules[label] = rule
        digests[label] = core.digest(wasm)
        print(source.stem, label, len(wasm), digests[label], file=sys.stderr)
    opened = core.open_map(layout)
    try:
        core.edit(rows)
        expected: dict[str, str] = {}
        hashes = {}
        samples: dict[str, list[float]] = {k: [] for k in rules}
        for turn in range(turns + 1):
            for label in list(rules)[:: -1 if turn % 2 else 1]:
                rule = rules[label]
                start = monotonic_ns()
                report, count = rule.judge("", False)
                elapsed = (monotonic_ns() - start) / 1e6
                assert count == calls, count
                if not expected:
                    said = json.loads(report)
                    assert not said["problems"] and not said["stopped"] and not said["gaps"], str(said)[:500]
                    findings = len(said["findings"])
                    assert findings > 0
                    # Each report must name the exact guest it ran. Only
                    # this one field can differ between the two builds.
                    name = source.stem.replace("_", ".")
                    assert list(said["builds"]) == [name]
                    assert said["builds"][name]["module"] == digests[label]
                    marker = f'"module":"{digests[label]}"'
                    assert report.count(marker) == 1
                    for profile, digest in digests.items():
                        expected[profile] = report.replace(marker, f'"module":"{digest}"')
                        hashes[profile] = hashlib.sha256(expected[profile].encode()).hexdigest()
                assert report == expected[label], (source, label, turn)
                if turn:
                    samples[label].append(elapsed)
                    print(
                        json.dumps(
                            dict(
                                rule=source.stem,
                                profile=label,
                                turn=turn,
                                judge=elapsed,
                                calls=calls,
                                findings=findings,
                                sha256=hashes[label],
                            )
                        ),
                        flush=True,
                    )
        for label, times in samples.items():
            print(source.stem, label, summary(times), file=sys.stderr)
    finally:
        core.drop_map(opened)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        dest = Path(sys.argv[2])
        del sys.argv[1:3]
        sys.exit(probe(dest))
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--save", type=Path)
    action.add_argument("--judge", nargs=2, type=Path, metavar=("OLD", "NEW"))
    parser.add_argument("--turns", type=int, default=31)
    args = parser.parse_args()
    if args.save:
        saves(args.save.resolve(), args.turns)
    else:
        before, after = args.judge
        replay(before, after, POST, park(100_000).decode(), 50_000, args.turns)
        replay(before, after, STEEP, chutes(2048), 2048, args.turns)
