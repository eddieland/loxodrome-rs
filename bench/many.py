"""Build an invented greenhouse in a fresh folder and time the installed Python CLI."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCHEMA = """crs = "OGC:CRS84"
name = "nursery"
version = 1

[kind.Tray]
about = "One planting tray."

[kind.Tray.geometry]
holds = "point"
required = true
about = "Centre of the tray."
"""
CROPS = ("basil", "chive", "dill", "sage", "mint", "thyme", "sorrel", "parsley")
LIMITS = (("AtMost", 0, 1), ("Below", -1, 0), ("AtLeast", 0, -1), ("Above", 1, 0))


def generate(folder: Path, old: bool = False, *, count: int = 256) -> None:
    """Eight crops, four comparisons, four calculations and two sets of limits."""
    folder.mkdir()
    rules = folder / "rules"
    rules.mkdir()
    schema = SCHEMA
    for name in CROPS:
        schema += f'\n[kind.Tray.{name}]\nholds = "whole number"\nabout = "Number of {name} seedlings."\n'
    (folder / "schema.toml").write_text(schema)
    for i in range(count):
        crop = CROPS[i % 8]
        kind, ok, bad = LIMITS[i // 8 % 4]
        neighbour = CROPS[(i + 1) % 8]
        operation = i // 32 % 4
        limit = 5 + i % 8 + i // 128
        a, b = f"tray.{crop}", f"tray.{neighbour}"
        reading = (a, f"{a} + {b}", f"abs({a} - {b})", f"{a} if {a} > {b} else {b}")[operation]
        what = (
            crop,
            f"{crop} and {neighbour}",
            f"the difference between {crop} and {neighbour}",
            f"the larger of {crop} and {neighbour}",
        )[operation]
        offset = (0, 2, -2, 0)[operation]
        severity = ("error", "warning", "info")[i % 3]
        stem = f"tray_{i:03}"
        source = rules / f"{stem}.py"
        declaration = f'severity="{severity}", limit={kind}("seedlings", value={limit}, why="Plan space for {crop}.")'
        if old:
            declaration = f'limit={kind}("seedlings")'
            source.with_suffix(".toml").write_text(
                f'severity = "{severity}"\nseedlings = {limit}\nwhy = "Plan space for {crop}."\n'
            )
        source.write_text(f'''from loxodrome.rules import {kind}, Example, Measured, draw, fails, no_verdict, rule

from {folder.name}.kinds import Tray


@rule("tray.r{i:03}", version=1, {declaration})
def inspect_tray(tray: Tray) -> Measured:
    """Count {what}."""
    return Measured({reading})


EXAMPLES = [
    Example("Enough", [draw(Tray, "A", [(0, 0)], {crop}={limit + ok - offset}, {neighbour}=2)]),
    Example(
        "Outside",
        [draw(Tray, "A", [(0, 0)], {crop}={limit + bad - offset}, {neighbour}=2)],
        fails("A", {limit + bad}, at=(0, 0)),
    ),
    Example("Uncounted", [draw(Tray, "A", [(0, 0)])], no_verdict("A", "missing_value")),
]
''')
    trays = [{"id": f"T{i}", "geometry": [10000 * i, 0], **{c: i for c in CROPS}} for i in range(16)]
    trays.append({"id": "unknown", "geometry": [200000, 0]})
    (folder / "data").mkdir()
    (folder / "data/trays.json").write_text(json.dumps({"crs": "OGC:CRS84", "tray": trays}))


def run(folder: Path, *args: str) -> tuple[int, str, str, int]:
    """Linux wait4 reports the largest process in KiB, including tools the CLI waits for."""
    command = [sys.executable, "-m", "loxodrome.rules.command", *args]
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        with subprocess.Popen(command, cwd=folder.parent, stdout=stdout, stderr=stderr) as process:
            _, status, usage = os.wait4(process.pid, 0)
            process.returncode = os.waitstatus_to_exitcode(status)
        stdout.seek(0)
        stderr.seek(0)
        return process.returncode, stdout.read().decode(), stderr.read().decode(), usage.ru_maxrss


def measure(folder: Path, old: bool) -> None:
    """Compare a checkout without folder commands by running its single-file commands in order."""
    rules = sorted((folder / "rules").glob("*.py"))

    def step(label: str, command: str, expected: int, *flags: str) -> str:
        start = time.monotonic()
        peak = 0
        for path in rules if old and command in ("compile", "try") else [folder]:
            status, text, error, rss = run(folder, command, str(path.relative_to(folder.parent)), *flags)
            peak = max(peak, rss)
            if status != expected:
                raise RuntimeError(f"{command} {path} returned {status}\n{error[-1200:]}\n{text[:600]}")
        print(f"{label:20} {time.monotonic() - start:7.2f} s {peak / 1024:6.1f} MiB {status=}", flush=True)
        return text

    step("check", "check", 0)
    step("compile", "compile", 0)
    tried = step("try", "try", 0, "--json")
    if not old:
        assert len(json.loads(tried)["rules"]) == 256
    before = json.loads(step("judge", "judge", 4, "--json"))
    assert len(before["builds"]) == 256 and not before["stopped"]
    file = rules[125]
    original = file.read_text()
    try:
        file.write_text(original.replace("Count ", "Recount "))
        rebuilt = step("rebuild one", "compile", 0)
        if not old:
            assert "1 built, 255 reused" in rebuilt
        changed = json.loads(step("judge again", "judge", 4, "--json"))
        assert sum(before["builds"][k] != v for k, v in changed["builds"].items()) == 1
        file.write_text(original + "\ninvalid syntax\n")
        bad = step("broken", "judge", 1 if not old else 2, "--json")
        if not old:
            rest = json.loads(bad)
            assert len(rest["builds"]) == 255 and len(rest["stopped"]) == 1
            assert rest["findings"] == [f for f in before["findings"] if f["rule"] != "tray.r125"]
            assert rest["gaps"] == [g for g in before["gaps"] if g["rule"] != "tray.r125"]
        file.write_text(original.replace("tray.r125", "tray.r126"))
        duplicate = json.loads(step("duplicate", "judge", 1, "--json"))
        assert len(duplicate["builds"]) == (255 if old else 254)
        assert len(duplicate["stopped"]) == (1 if old else 2)
        if not old:
            assert {Path(s["file"]).name for s in duplicate["stopped"]} == {"tray_125.py", "tray_126.py"}
            assert all(s["rule"] == "tray.r126" for s in duplicate["stopped"])
    finally:
        file.write_text(original)


def check_times() -> None:
    """Time fresh processes with empty project caches, then the same files unchanged."""
    for count in (1, 30, 300):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "nursery"
            generate(folder, count=count)
            for state in ("cold", "unchanged"):
                start = time.monotonic()
                status, output, error, peak = run(folder, "check", folder.name)
                seconds = time.monotonic() - start
                if status or output.count("ok    tray.") != count:
                    raise RuntimeError(f"{status=}\n{error[-1200:]}\n{output[:600]}")
                print(f"{count:3} {state:9} {seconds:.3f} s {peak / 1024:.1f} MiB", flush=True)


def main() -> None:
    """Generate in a new folder. Never overwrite an existing ruleset."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--check", action="store_true", help="time check twice on 1, 30 and 300 rules")
    parser.add_argument("--time", action="store_true", help="also time the commands against the new rules")
    parser.add_argument("--old", action="store_true", help="time the single-file interface from f84c645")
    args = parser.parse_args()
    if args.check:
        check_times()
        return
    if not args.folder or not args.folder.name.isidentifier():
        parser.error("choose a Python identifier for the folder")
    generate(args.folder, args.old)
    if args.time or args.old:
        measure(args.folder, args.old)


if __name__ == "__main__":
    main()
