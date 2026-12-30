"""Run one `lox` command and print on stderr where its time went, in ms.

Every wait of the command is charged to the innermost part that is open, so the parts add up to the whole.
`SPAWNED` holds the clock at the moment the parent started this process.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable
from typing import Any

STARTED = float(os.environ.get("SPAWNED") or time.monotonic())
spent: Counter[str] = Counter()
calls: Counter[str] = Counter()
open_parts = ["start of Python and imports"]
last = STARTED


def switch() -> None:
    """Charge the time since the last switch to the part that was open."""
    global last
    now = time.monotonic()
    spent[open_parts[-1]] += now - last
    last = now


def charge(holder: Any, name: str, part: str | Callable[..., str]) -> None:
    """Count every call of `holder.name` as `part`."""
    inner = getattr(holder, name)

    def timed(*args: Any, **named: Any) -> Any:
        label = part if isinstance(part, str) else part(*args)
        switch()
        open_parts.append(label)
        calls[label] += 1
        try:
            return inner(*args, **named)
        finally:
            switch()
            open_parts.pop()

    setattr(holder, name, timed)


def tool(command: list[Any], *_: Any) -> str:
    """Which program a process is."""
    words = [str(word) for word in command[:8]]
    if "mypy" in words:
        return "mypy"
    if "ruff" in words:
        return "ruff format" if "format" in words else "ruff check"
    return "make " + words[3] if words[0] == "make" else words[0]


def main() -> int:
    """Patch the parts, then run the command."""
    from loxodrome.rules import build, command, core, folder, load, settings

    charge(subprocess, "run", tool)
    charge(load, "printed", "read and print the schema")
    charge(load, "schema_of", "make the kinds from the schema")
    charge(load, "_import", "import the rule")
    charge(load, "_limit_searches", "parse the rule again for text searches")
    charge(settings, "read", "read the settings")
    charge(load.Loaded, "said", "declaration and examples as JSON")
    charge(core, "compiler_sources", "read the sources for the key")
    charge(folder, "_digest", "digests of files")
    charge(folder, "write_text", "write files")
    charge(
        core,
        "command",
        lambda name, *_: "the compiler itself" if name == "compile" else f"the native host ({name})",
    )
    charge(core, "try_files", "the native host (try)")
    build.core, build.folder = core, folder
    switch()
    open_parts[0] = "the rest of the command"
    status = command.main()
    switch()
    total = time.monotonic() - STARTED
    parts = {part: [round(1000 * seconds, 1), calls[part]] for part, seconds in spent.most_common()}
    print("STAGES " + json.dumps({"ms": round(1000 * total, 1), "parts": parts}), file=sys.stderr)
    return int(status or 0)


if __name__ == "__main__":
    sys.exit(main())
