"""A checker owned by one private watch build."""

from __future__ import annotations

import os
import subprocess
from contextlib import ExitStack
from pathlib import Path

from loxodrome.rules.errors import SchemaError


class Reader(ExitStack):
    """Each request opens a new snapshot of the same one-rule project."""

    worker: subprocess.Popen[bytes] | None = None

    def __enter__(self) -> Reader:
        super().__enter__()
        return self

    def __call__(self, origin: Path, command: list[str]) -> None:
        """Write the tree and declaration or raise the same diagnostic as a one-shot build."""
        log = Path(command[-1]).with_suffix(".log")
        if self.worker is None:
            with log.open("wb") as errors:
                self.worker = self.enter_context(
                    subprocess.Popen(
                        [*command, "--watch"], cwd=origin, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors
                    )
                )
        proc = self.worker
        assert proc.stdin and proc.stdout
        try:
            proc.stdin.write(b"build\n")
            proc.stdin.flush()
            if proc.stdout.readline() == b"done\n":
                return
        except BrokenPipeError:
            pass
        self.close()
        self.worker = None
        prefix = os.path.relpath(Path.cwd(), origin) + os.sep
        problem = log.read_text(encoding="utf-8", errors="replace").strip().replace(prefix, "")
        raise SchemaError(problem or f"could not build {Path(command[-2]).relative_to(Path.cwd())}")
