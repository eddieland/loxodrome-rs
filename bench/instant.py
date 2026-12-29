"""Time real lox watch saves in a private checkout. Run with .venv/bin/python on Linux."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import signal
import statistics
import subprocess
import sys
import threading
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns

PARK = Path("tests/park")
RULE = PARK / "rules/post_clear.py"
LOX = Path(sys.executable).with_name("lox")
PHASES = "notice start stage lower compile optimize module examples load tree judge write other".split()


def park(rows: int, edit: int = 0) -> bytes:
    """One post and one nearby slide per site. Move exactly 1% of the rows for each map save."""
    count = rows // 2
    posts, slides = [], []
    for i in range(count):
        x, y = i % 400 * 100_000, i // 400 * 100_000
        # At the equator P0 and P1 are 300.12 mm apart, between the saved search radii.
        posts.append(dict(id=f"P{i}", geometry=[2696, 0] if i == 1 else [x, y]))
        offset = (15000, 10000, 17800, 18500, 15800, 16800, 17000, 7000, 21000, 16000)[i % 10]
        if edit and i % 50 == 4:
            offset = (9000 if edit % 2 else 16000) + edit
        h = y + offset
        owner = i if i % 10 == 7 else (i + 1) % count
        slides.append(dict(id=f"S{i}", geometry=[[x - 9000, h], [x + 9000, h]], posts=[f"P{owner}"]))
    return json.dumps(dict(crs="OGC:CRS84", net=[], post=posts, slide=slides), separators=(",", ":")).encode()


def checkout(root: Path, phases: bool) -> dict[str, str]:
    """Use the whole park crate so Rust edits are real. Don't touch the original files."""
    for name in (
        "Makefile",
        "Cargo.toml",
        "Cargo.lock",
        "rust-toolchain.toml",
        "tsconfig.json",
        "package.json",
        "package-lock.json",
    ):
        shutil.copyfile(name, root / name)
    for folder in (
        "engine",
        "schema",
        "compiler",
        "digest",
        "profile",
        "host",
        "python",
        "rust",
        "loxodrome-rs",
        "example/playground",
        "tests/park",
        "tests/survey",
        "tests/frozen",
        "typescript",
    ):
        shutil.copytree(folder, root / folder, ignore=shutil.ignore_patterns("__pycache__", "kinds.py", "kinds.ts"))
    (root / "node_modules").symlink_to(Path("node_modules").resolve())
    env = dict(os.environ)
    if phases:
        probe = root / "probe"
        probe.mkdir()
        shutil.copyfile(Path(__file__).with_name("instant_phases.py"), probe / "sitecustomize.py")
        env["PYTHONPATH"] = os.pathsep.join([str(probe), *filter(None, [env.get("PYTHONPATH")])])
        env["SAVE_TIMES"] = str(probe / "clock")
        env["SAVE_RUST"] = str(probe / "rust")
        # Time the Wasm crate's passes, excluding the host declaration binary and dependencies.
        wrapper = probe / "rustc-wrapper"
        wrapper.write_text("""#!/bin/sh
case " $* " in
  *" --crate-name park "*" --target wasm32-unknown-unknown "*)
    exec "$@" -Ztime-passes -Ztime-passes-format=json 2>>"$SAVE_RUST" ;;
  *) exec "$@" ;;
esac
""")
        wrapper.chmod(0o755)
        env["RUSTC_WRAPPER"] = str(wrapper)
        script = root / "typescript/build.mjs"
        script.write_text(
            'import { appendFileSync } from "node:fs";\n'
            + 'appendFileSync(process.env.SAVE_TIMES, "node " + process.uptime()*1000 + "\\n");\n'
            + script.read_text()
        )
    return env


def stages(root: Path, begin: int, end: int, cold: bool) -> dict[str, float]:
    """Turn elapsed times and event timestamps into separate parts of this answer."""
    marks: dict[str, float] = defaultdict(float)
    for line in (root / "probe/clock").read_text().splitlines():
        name, value = line.split()
        marks[name] += float(value)
    for line in (root / "probe/rust").read_text().splitlines():
        if line.startswith("time: "):
            item = json.loads(line[6:])
            if item["pass"] in ("macro_expand_crate", "resolve_crate", "type_check_crate", "MIR_checking"):
                marks["lower"] += item["time"] * 1000
            if item["pass"] in ("finish_ongoing_codegen", "maybe_perform_lto"):
                marks["optimize"] += item["time"] * 1000
    if marks["rust"]:
        marks["compile"] += marks["rust"] - marks["lower"] - marks["optimize"]
    marks["lower"] += marks["ts"] - marks["node"]
    marks["start"] = marks["node"] + marks["worker"] - marks["launch"]
    if cold:
        marks["start"] += marks["ready"] - begin / 1e6
    marks["notice"] = marks["evaluate"] - (marks["ready"] if cold else begin / 1e6)
    marks["write"] = end / 1e6 - marks["output"]
    marks["other"] = (end - begin) / 1e6 - sum(marks[k] for k in PHASES)
    return {k: round(marks[k], 3) for k in PHASES}


def processes() -> set[tuple[str, int]]:
    """A PID and its procfs inode identify each process present before launch."""
    with os.scandir("/proc") as entries:
        return {(p.name, p.inode()) for p in entries if p.name.isdecimal()}


def rss(pid: int, existing: set[tuple[str, int]] | None = None) -> int:
    """Sum resident KiB for the watcher and its descendants, including shared pages per process."""
    tree = defaultdict(list)
    resident = {}
    # Walking every process's status can outlast a small answer. Processes
    # present before launch cannot be descendants of the new watcher.
    for name, _ in processes().difference(existing or set()):
        status = Path("/proc") / name / "stat"
        try:
            fields = status.read_text(errors="replace").rsplit(")", 1)[1].split()
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        child = int(status.parent.name)
        tree[int(fields[1])].append(child)
        resident[child] = int(fields[21])

    def pages(parent: int) -> int:
        return resident.get(parent, 0) + sum(pages(child) for child in tree[parent])

    return pages(pid) * os.sysconf("SC_PAGE_SIZE") // 1024


def measure(
    proc: subprocess.Popen[bytes], sample_memory: bool, existing: set[tuple[str, int]] | None = None
) -> tuple[bytes, int, int]:
    """Drain the pipe until a complete verdict arrives, sampling memory in parallel."""
    assert proc.stdout is not None
    if not sample_memory:
        return proc.stdout.readline(), monotonic_ns(), 0
    peak = 0
    done = threading.Event()

    def sample() -> None:
        nonlocal peak
        while not done.is_set():
            peak = max(peak, rss(proc.pid, existing))
            done.wait(0.01)

    thread = threading.Thread(target=sample)
    thread.start()
    try:
        line = proc.stdout.readline()
        return line, monotonic_ns(), peak
    finally:
        done.set()
        thread.join()


def verdict(line: bytes) -> bytes:
    """Keep the original bytes including the entire diff and all digests. Only the work counter may differ."""
    report, counter = line.rsplit(b', "calls": ', 1)
    calls, changes = counter.split(b', "diff": ', 1)
    assert calls.isdigit()
    return report + b', "diff": ' + changes


def run(
    root: Path,
    env: dict[str, str],
    language: str,
    rows: int,
    turns: int,
    edits: int,
    verify: bool,
    *,
    sample_memory: bool,
) -> None:
    """Collect a cold answer followed by independent, novel rule and snapshot edits."""
    source = RULE.with_suffix(f".{language}")
    rule = source.read_text()
    literal = "mm(300.0)" if language == "rs" else "mm(300)"
    assert rule.count(literal) == 1
    (root / source).write_text(rule)
    (root / "park.json").write_bytes(park(rows))
    command: list[str | Path] = [LOX, "watch", source, "--json", "--map", "park.json"]
    proc = None
    existing = processes() if sample_memory else None
    try:
        for i in range(turns + edits + 1):
            if "SAVE_TIMES" in env:
                for name in ("SAVE_TIMES", "SAVE_RUST"):
                    Path(env[name]).write_text("")
            if i:
                if i <= turns:
                    event, path = "rule", root / source
                    radius = 300 + (0.30 if i % 2 else 0.01) + i / 10000
                    data = rule.replace(literal, f"mm({radius:.4f})").encode()
                else:
                    event, path, data = "map", root / "park.json", park(rows, i - turns)
                pending = root / "saving"
                pending.write_bytes(data)
                pending.replace(path)
                start = monotonic_ns()
            else:
                event = "cold"
                start = monotonic_ns()
                proc = subprocess.Popen(command, env=env, cwd=root, stdout=subprocess.PIPE)
            assert proc is not None
            line, end, peak = measure(proc, sample_memory, existing)
            answer = json.loads(line)
            assert "judge" in answer and not answer["judge"]["stopped"] and not answer["judge"]["problems"], line[:2000]
            findings = answer["judge"]["findings"]
            keys = {f["key"] for f in findings}
            assert ("post.clear/P0" in keys) == ("post.clear/P1" in keys) == bool(min(i, turns) % 2), line[:2000]
            expected = (rows // 2 + 8) // 10 - 1 + 2 * (min(i, turns) % 2)
            if i > turns and (i - turns) % 2:
                expected += rows // 100
            assert len(keys) == len(findings) == expected
            if verify:
                fresh = subprocess.check_output([*command, "--once"], cwd=root)
                actual, expected_line = verdict(line), verdict(fresh)
                if actual != expected_line:
                    at = len(os.path.commonprefix([actual, expected_line]))
                    raise AssertionError(
                        f"{language} {rows} rows, turn {i}, byte {at}\n"
                        f"live  {actual[at : at + 160]!r}\nfresh {expected_line[at : at + 160]!r}"
                    )
            # Keep the exact hash above all comparisons. For comparing Rust
            # profiles also record a hash with just the module ID elided.
            # The fresh comparison above always includes the module ID.
            module = answer["judge"]["builds"]["post.clear"]["module"]
            visible = verdict(line).replace(f'"module": "{module}"'.encode(), b'"module": ""', 1)
            phases = stages(root, start, end, i == 0) if "SAVE_TIMES" in env else {}
            print(
                json.dumps(
                    dict(
                        language=language,
                        rows=rows,
                        event=event,
                        wall=(end - start) / 1e6,
                        calls=answer["calls"],
                        findings=len(keys),
                        sha256=hashlib.sha256(verdict(line)).hexdigest(),
                        without_module=hashlib.sha256(visible).hexdigest(),
                        **({"MiB": peak / 1024} if sample_memory else {}),
                        **phases,
                    )
                ),
                flush=True,
            )
    finally:
        if proc is not None and proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            assert proc.wait(30) == 130


def table() -> None:
    """Median and nearest-rank p95. Read JSON lines from one or several repetitions."""
    groups = defaultdict(list)
    for line in sys.stdin:
        row = json.loads(line)
        groups[row["language"], row["rows"], row["event"]].append(row)
    if not groups:
        return
    columns = [key for key in ("wall", "MiB", "calls", *PHASES) if key in row]
    print("language rows event N", *columns)
    for key, data in groups.items():
        values = []
        for col in columns:
            nums = sorted(d[col] for d in data)
            values.append(f"{statistics.median(nums):.2f}/{nums[math.ceil(len(nums) * 0.95) - 1]:.2f}")
        print(*key, len(data), *values)


def main() -> None:
    """See bench/instant.md for the workload and commands."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--languages", default="py,ts,rs")
    parser.add_argument("--rows", default="32,100000")
    parser.add_argument("--turns", type=int, default=7)
    parser.add_argument("--edits", type=int, default=7)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--phases", action="store_true")
    parser.add_argument("--verify", action="store_true", help="compare every answer with --once outside the clock")
    parser.add_argument("--no-rss", action="store_true", help="time only the pipe, without sampling memory")
    parser.add_argument("--table", action="store_true")
    args = parser.parse_args()
    if args.table:
        table()
        return
    if args.phases and Path("loxodrome/src/loxodrome/rules/watch_build.py").exists():
        parser.error("--phases needs the original worker at d33cd87. Omit --phases for live timings.")
    if args.verify and args.phases:
        parser.error("use --verify separately from --phases")
    if not (0 <= args.turns <= 1000 and 0 <= args.edits <= 1000):
        parser.error("use up to 1000 saves of each kind")
    assert (PARK / "measures/park-measures.wasm").exists(), "run make measures"
    for _ in range(args.repeat):
        for language in args.languages.split(","):
            for n in map(int, args.rows.split(",")):
                if n != 32 and (n < 100 or n % 100):
                    parser.error("use 32 rows or a multiple of 100")
                with TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    env = checkout(root, args.phases)
                    run(
                        root,
                        env,
                        language,
                        n,
                        args.turns,
                        args.edits if n % 100 == 0 else 0,
                        args.verify,
                        sample_memory=not args.no_rss,
                    )


if __name__ == "__main__":
    main()
