"""Pair ordinary terminal saves with a separately installed checkout of instant-save."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns

if __package__:
    from .instant import RULE, checkout, park
    from .instant_terminal import answer
else:
    from instant import RULE, checkout, park
    from instant_terminal import answer


def save(root: Path, turn: int) -> None:
    """Use the same sequence of new radii in each checkout."""
    source = RULE.read_text()
    radius = 300 + (0.30 if turn % 2 else 0.01) + turn / 10000
    pending = root / "saving"
    pending.write_text(source.replace("mm(300)", f"mm({radius:.4f})") if turn else source)
    pending.replace(root / RULE)


@contextmanager
def watcher(revision: Path, rows: bytes, expected: list[bytes]) -> Iterator[tuple[Path, subprocess.Popen[bytes]]]:
    """Keep one compiler and map open, and check the first reply before saving."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        origin = Path.cwd()
        try:
            os.chdir(revision)
            assert RULE.read_bytes() == (origin / RULE).read_bytes()
            env = checkout(root, False)
        finally:
            os.chdir(origin)
        (root / "park.json").write_bytes(rows)
        command = [revision / ".venv/bin/lox", "watch", RULE, "--map", "park.json"]
        if not expected:
            for turn in range(3):
                save(root, turn)
                expected.append(subprocess.check_output([*command, "--once"], env=env, cwd=root))
            assert expected[1] != expected[2]
            save(root, 0)
        with subprocess.Popen(command, env=env, cwd=root, stdout=subprocess.PIPE) as proc:
            try:
                answer(proc, expected[0])
                yield root, proc
            finally:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGINT)
                    assert proc.wait(30) == 130


def main() -> None:
    """Both watchers stay open. Only one is judging at a time."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="trusted checkout of instant-save with uv sync and make measures")
    parser.add_argument("--turns", type=int, default=201)
    args = parser.parse_args()
    if not 1 <= args.turns <= 1000:
        parser.error("use 1 to 1000 saves")
    for size in (32, 100_000):
        rows = park(size)
        expected: list[bytes] = []
        with watcher(args.baseline.resolve(), rows, expected) as old, watcher(Path.cwd(), rows, expected) as new:
            for turn in range(1, args.turns + 1):
                reply = expected[1 if turn % 2 else 2]
                # Change the order every two turns. Both new and gone go first equally often.
                order = [("instant-save", old), ("live", new)]
                if (turn - 1) % 4 >= 2:
                    order.reverse()
                for revision, (root, proc) in order:
                    save(root, turn)
                    start = monotonic_ns()
                    end = answer(proc, reply)
                    print(
                        json.dumps(
                            dict(
                                language=revision,
                                rows=size,
                                event="terminal",
                                turn=turn,
                                wall=(end - start) / 1e6,
                                sha256=hashlib.sha256(reply).hexdigest(),
                            )
                        ),
                        flush=True,
                    )


if __name__ == "__main__":
    main()
