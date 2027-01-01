"""A clock for a command that waits for an event, however slow the machine is."""

from pathlib import Path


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
