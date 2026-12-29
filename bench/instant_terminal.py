"""Time terminal replies from Python or Rust watch. Run .venv/bin/python bench/instant_terminal.py from the root."""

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
    from .instant import LOX, RULE, checkout, park
else:
    from instant import LOX, RULE, checkout, park


def answer(proc: subprocess.Popen[bytes], expected: bytes, timeout: int = 30) -> int:
    """Stop at the final byte of the expected terminal answer, with a timeout for missed saves."""
    assert proc.stdout
    data = bytearray()
    while len(data) < len(expected):
        assert select.select([proc.stdout], [], [], timeout)[0], "no answer"
        part = os.read(proc.stdout.fileno(), len(expected) - len(data))
        assert part, proc.poll()
        data.extend(part)
    end = monotonic_ns()
    assert data == expected, (data[:180], expected[:180])
    return end


def run(root: Path, rows: int, rust: bool = False) -> None:
    """Change the search distance on every save. Two keys alternate between new and gone."""
    env = checkout(root, False)
    (root / "park.json").write_bytes(park(rows))
    path = RULE
    rule = path.read_text()
    command: list[Path | str] = [LOX, "watch", path, "--map", "park.json"]

    def save(turn: int) -> None:
        radius = 300 + (0.30 if turn % 2 else 0.01) + turn / 10000
        pending = root / "saving"
        literal = "mm(300.0)" if path.suffix == ".rs" else "mm(300)"
        pending.write_text(rule.replace(literal, f"mm({radius:.4f})") if turn else rule)
        pending.replace(root / path)

    # There is no framing on the terminal. Establish both complete messages
    # with fresh runs before timing. Live watch ignores the --once history.
    reference = []
    for turn in range(3):
        save(turn)
        reference.append(subprocess.check_output([*command, "--once"], cwd=root, env=env))
    assert reference[1] != reference[2] and all(len(x.splitlines()) == 2 for x in reference[1:])
    if rust:
        # Both park rules have the same examples and findings. Require the
        # same terminal output as fresh Python apart from the preview notice.
        notice = b"Rust preview (step counts can differ, overflow checks on)\n"
        reference = [notice + message for message in reference]
        path = RULE.with_suffix(".rs")
        rule = path.read_text()
        command[2] = path
    save(0)
    with subprocess.Popen(command, cwd=root, env=env, stdout=subprocess.PIPE) as proc:
        try:
            answer(proc, reference[0], 300 if rust else 30)
            for turn in range(1, 102):
                expected = reference[1 if turn % 2 else 2]
                save(turn)
                start = monotonic_ns()
                end = answer(proc, expected)
                print(
                    json.dumps(
                        dict(
                            language=path.suffix[1:],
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
    parser.add_argument("--rust", action="store_true")
    args = parser.parse_args()
    for size in (32, 100_000):
        with TemporaryDirectory() as tmp:
            run(Path(tmp), size, args.rust)
