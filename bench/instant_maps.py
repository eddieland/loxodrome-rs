"""Alternate identical map edits in two live checkouts and check both against a fresh build."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from .instant import RULE, checkout, park, verdict
else:
    from instant import RULE, checkout, park, verdict


class Watch:
    """A private copy of one edition, with its own installed CLI."""

    def __init__(self, root: Path, repo: Path, language: str) -> None:
        self.root = root
        original = Path.cwd()
        try:
            os.chdir(repo)
            self.env = checkout(root, False)
        finally:
            os.chdir(original)
        self.command: list[str | Path] = [
            repo / ".venv/bin/lox",
            "watch",
            RULE.with_suffix("." + language),
            "--json",
            "--map",
            "park.json",
        ]
        self.proc: subprocess.Popen[bytes] | None = None

    def answer(self, data: bytes) -> tuple[bytes, float]:
        """The timer on a save runs from rename through the complete JSON line."""
        pending = self.root / "saving"
        pending.write_bytes(data)
        pending.replace(self.root / "park.json")
        start = monotonic_ns()
        if self.proc is None:
            self.proc = subprocess.Popen(self.command, cwd=self.root, env=self.env, stdout=subprocess.PIPE)
        assert self.proc.stdout
        line = self.proc.stdout.readline()
        wall = (monotonic_ns() - start) / 1e6
        return line, wall

    def close(self) -> None:
        """Remove the watch's private target before starting another compiler."""
        if self.proc is not None and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGINT)
            self.proc.wait(timeout=30)


@contextmanager
def opened(repo: Path, language: str) -> Iterator[Watch]:
    """Each watch sees only its own map."""
    with TemporaryDirectory() as temp:
        watcher = Watch(Path(temp), repo, language)
        try:
            yield watcher
        finally:
            watcher.close()


def compare(previous: Path, language: str, edits: int) -> None:
    """Alternate which live watch goes first, leaving the fresh run outside both clocks."""
    with ExitStack() as stack:
        watches = [stack.enter_context(opened(repo, language)) for repo in (previous, Path.cwd())]
        for turn in range(edits + 1):
            data = park(100_000, turn)
            results = {i: watches[i].answer(data) for i in ((0, 1) if turn % 2 else (1, 0))}
            current = watches[1]
            fresh = subprocess.check_output([*current.command, "--once"], cwd=current.root, env=current.env)
            answer = json.loads(fresh)
            assert len(answer["judge"]["findings"]) == 4999 + 1000 * (turn % 2)
            assert not answer["judge"]["problems"] and not answer["judge"]["stopped"]
            for index, (line, wall) in results.items():
                record = json.loads(line)
                actual, expected = verdict(line), verdict(fresh)
                if language == "rs" and index == 0:
                    # Only the older compiler has a different Wasm profile.
                    old = record["judge"]["builds"]["post.clear"]["module"]
                    new = answer["judge"]["builds"]["post.clear"]["module"]
                    actual = actual.replace(f'"module": "{old}"'.encode(), f'"module": "{new}"'.encode(), 1)
                assert actual == expected, (language, turn, index)
                print(
                    json.dumps(
                        dict(
                            language=language,
                            rows=100_000,
                            turn=turn,
                            event=("early" if index == 0 else "current") if turn else "start",
                            wall=wall,
                            calls=record["calls"],
                            sha256=hashlib.sha256(verdict(line)).hexdigest(),
                        )
                    ),
                    flush=True,
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="prepared checkout with its own .venv/bin/lox")
    parser.add_argument("--languages", default="py,ts,rs")
    parser.add_argument("--edits", type=int, default=21)
    args = parser.parse_args()
    for name in args.languages.split(","):
        compare(args.before.resolve(), name, args.edits)
