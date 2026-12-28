"""A checker owned by one private watch build."""

from __future__ import annotations

import json
import os
import subprocess
from contextlib import ExitStack, suppress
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
        for _ in range(2):
            if self.worker is None:
                with log.open("wb") as errors:
                    self.worker = self.enter_context(
                        subprocess.Popen(
                            [*command, "--watch"],
                            cwd=origin,
                            stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE,
                            stderr=errors,
                        )
                    )
            proc = self.worker
            assert proc.stdin and proc.stdout
            with suppress(BrokenPipeError):
                proc.stdin.write(b"build\n")
                proc.stdin.flush()
                if proc.stdout.readline() == b"done\n":
                    return
            with suppress(BrokenPipeError):
                self.close()
            self.worker = None
            # An invalid rule exits with a diagnostic. Retry only a lost
            # connection to an interrupted worker.
            if proc.wait() > 0:
                break
        prefix = os.path.relpath(Path.cwd(), origin) + os.sep
        problem = log.read_text(encoding="utf-8", errors="replace").strip().replace(prefix, "")
        raise SchemaError(problem or f"could not build {Path(command[-2]).relative_to(Path.cwd())}")


def project() -> tuple[list[str], bool]:
    """Watch local config parents. Only reuse the checkout's self-contained resolution settings."""
    paths: set[str] = set()
    pending = [Path("tsconfig.json")]
    reusable = False
    while pending:
        path = pending.pop()
        if str(path) in paths:
            continue
        paths.add(str(path))
        try:
            config = json.loads(path.read_bytes())
        except (OSError, ValueError):
            continue
        if not isinstance(config, dict):
            continue
        options = config.get("compilerOptions")
        if path == Path("tsconfig.json") and isinstance(options, dict):
            reusable = (
                "extends" not in config
                and "references" not in config
                and options.get("paths") == {"loxodrome/rules": ["./typescript/rules.ts"]}
                and options.get("types") == []
                and not options.keys() & {"typeRoots", "rootDirs", "baseUrl", "plugins", "allowJs"}
            )
        parents = config.get("extends", [])
        for value in parents if isinstance(parents, list) else [parents]:
            if isinstance(value, str) and value.startswith(".") and "\0" not in value:
                parent = Path(os.path.normpath(path.parent / value))
                if ".." not in parent.parts:
                    pending.append(parent if parent.suffix == ".json" else Path(f"{parent}.json"))
    return sorted(paths), reusable
