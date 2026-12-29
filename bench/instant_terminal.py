"""Time ordinary watch output. Run .venv/bin/python bench/instant_terminal.py from the root."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import select
import signal
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from .instant import LOX, RULE, checkout, park, processes, rss
else:
    from instant import LOX, RULE, checkout, park, processes, rss


def answer(proc: subprocess.Popen[bytes], expected: bytes) -> int:
    """Stop at the final byte of the expected terminal answer, with a timeout for missed saves."""
    assert proc.stdout
    data = bytearray()
    while len(data) < len(expected):
        assert select.select([proc.stdout], [], [], 600)[0], "no answer"
        part = os.read(proc.stdout.fileno(), len(expected) - len(data))
        assert part, proc.poll()
        data.extend(part)
    end = monotonic_ns()
    assert data == expected, (data[:180], expected[:180])
    return end


def run(root: Path, rows: int, language: str = "py", turns: int = 101, *, memory: bool = False) -> None:
    """Change the search distance on every save. Two keys alternate between new and gone."""
    env = checkout(root, False)
    (root / "park.json").write_bytes(park(rows))
    source = RULE.with_suffix(f".{language}")
    rule = source.read_text()
    literal = "mm(300.0)" if language == "rs" else "mm(300)"
    assert rule.count(literal) == 1
    command: list[str | Path] = [LOX, "watch", source, "--map", "park.json"]

    def save(turn: int) -> None:
        radius = 300 + (0.30 if turn % 2 else 0.01) + turn / 10000
        pending = root / "saving"
        pending.write_text(rule.replace(literal, f"mm({radius:.4f})") if turn else rule)
        pending.replace(root / source)

    # There is no framing on the terminal. Establish both complete messages
    # with fresh runs before timing. Live watch ignores the --once history.
    reference = []
    for turn in range(3):
        save(turn)
        reference.append(subprocess.check_output([*command, "--once"], cwd=root, env=env))
    assert reference[1] != reference[2] and all(len(x.splitlines()) == 2 for x in reference[1:])
    save(0)
    existing = processes() if memory else set()

    def sample(pid: int, turn: int) -> None:
        if memory:
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            watch = int(fields[21]) * os.sysconf("SC_PAGE_SIZE") // 1024
            print(
                json.dumps(
                    dict(
                        language=language,
                        rows=rows,
                        event="resident",
                        turn=turn,
                        watch_kib=watch,
                        total_kib=rss(pid, existing),
                    )
                ),
                flush=True,
            )

    with subprocess.Popen(command, cwd=root, env=env, stdout=subprocess.PIPE) as proc:
        try:
            answer(proc, reference[0])
            sample(proc.pid, 0)
            for turn in range(1, turns + 1):
                expected = reference[1 if turn % 2 else 2]
                save(turn)
                start = monotonic_ns()
                end = answer(proc, expected)
                sample(proc.pid, turn)
                print(
                    json.dumps(
                        dict(
                            language=language,
                            rows=rows,
                            event="terminal",
                            wall=(end - start) / 1e6,
                            sha256=hashlib.sha256(expected).hexdigest(),
                        )
                    ),
                    flush=True,
                )
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                assert proc.wait(30) == 130


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--languages", default="py")
    parser.add_argument("--turns", type=int, default=101)
    parser.add_argument("--rows", default="32,100000")
    parser.add_argument("--memory", action="store_true", help="report resident KiB after each complete answer on Linux")
    args = parser.parse_args()
    for name in args.languages.split(","):
        for size in map(int, args.rows.split(",")):
            with TemporaryDirectory() as tmp:
                run(Path(tmp), size, name, args.turns, memory=args.memory)
