"""Time ordinary Python watch output. Run .venv/bin/python bench/instant_terminal.py from the root."""

from __future__ import annotations

import hashlib
import json
import os
import select
import signal
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns

if __package__:
    from .instant import LOX, RULE, checkout, park
else:
    from instant import LOX, RULE, checkout, park


def answer(proc: subprocess.Popen[bytes], expected: bytes) -> int:
    """Stop at the final byte of the expected terminal answer, with a timeout for missed saves."""
    assert proc.stdout
    data = bytearray()
    while len(data) < len(expected):
        assert select.select([proc.stdout], [], [], 30)[0], "no answer"
        part = os.read(proc.stdout.fileno(), len(expected) - len(data))
        assert part, proc.poll()
        data.extend(part)
    end = monotonic_ns()
    assert data == expected, (data[:180], expected[:180])
    return end


def run(root: Path, rows: int) -> None:
    """Change the search distance on every save. Two keys alternate between new and gone."""
    env = checkout(root, False)
    (root / "park.json").write_bytes(park(rows))
    rule = RULE.read_text()
    command = [LOX, "watch", RULE, "--map", "park.json"]

    def save(turn: int) -> None:
        radius = 300 + (0.30 if turn % 2 else 0.01) + turn / 10000
        pending = root / "saving"
        pending.write_text(rule.replace("mm(300)", f"mm({radius:.4f})") if turn else rule)
        pending.replace(root / RULE)

    # There is no framing on the terminal. Establish both complete messages
    # with fresh runs before timing. Live watch ignores the --once history.
    reference = []
    for turn in range(3):
        save(turn)
        reference.append(subprocess.check_output([*command, "--once"], cwd=root, env=env))
    assert reference[1] != reference[2] and all(len(x.splitlines()) == 2 for x in reference[1:])
    save(0)
    with subprocess.Popen(command, cwd=root, env=env, stdout=subprocess.PIPE) as proc:
        try:
            answer(proc, reference[0])
            for turn in range(1, 102):
                expected = reference[1 if turn % 2 else 2]
                save(turn)
                start = monotonic_ns()
                end = answer(proc, expected)
                print(
                    json.dumps(
                        dict(
                            language="py",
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
    for size in (32, 100_000):
        with TemporaryDirectory() as tmp:
            run(Path(tmp), size)
