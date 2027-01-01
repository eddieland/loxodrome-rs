"""A clock for a command that waits for an event, however slow the machine is, and an end for one that hangs."""

import signal
import subprocess
from collections.abc import Sequence
from pathlib import Path


def run_to_end(args: Sequence[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Status, output and errors of a command whose own limit is under test. It usually ends within two seconds.

    After a minute Ctrl-C ends it together with its worker, and the test fails instead of waiting for ever.
    """
    pipe = subprocess.PIPE
    with subprocess.Popen(args, cwd=cwd, env=env, stdout=pipe, stderr=pipe, text=True) as process:
        try:
            out, err = process.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            process.send_signal(signal.SIGINT)
            raise
    return process.returncode, out, err


def clock_from(folder: Path, event: str) -> str:
    """The PYTHONPATH of a command whose Python clocks stand at zero until a file matching event has content.

    Then they are an hour further. No limit can end before the event, and every limit set before it has passed.
    """
    (folder / "clock").mkdir()
    (folder / "clock/sitecustomize.py").write_text(f"""import time
from pathlib import Path

real = time.monotonic
began = False


def monotonic():
    global began
    began = began or any(file.stat().st_size for file in Path({str(folder)!r}).glob({event!r}))
    return real() + 3600 if began else 0.0


time.monotonic = monotonic
""")
    return str(folder / "clock")
