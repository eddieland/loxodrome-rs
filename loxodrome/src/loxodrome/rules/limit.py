"""Stops a rule in plain Python that does not end. A compiled one is stopped by its host."""

from __future__ import annotations

import signal
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import FrameType

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Loaded


class _TooLong(BaseException):
    """No `Exception`, so that `except Exception` does not catch it. A bare `except:` does, but ruff refuses that.

    Other code that a rule calls can catch it as well, so the alarm comes again and again until the rule has ended.
    """


@contextmanager
def within(seconds: float, rule: Loaded) -> Iterator[None]:
    """Limit the time spent inside a block of interpreted Python.

    The alarm uses `seconds` multiplied by the rule's budget in
    `budgets.toml`. On timeout, raise SchemaError with a line number
    when available. The alarm only works on the main thread on systems
    with setitimer. On other threads and Windows the block runs unguarded.
    """
    if not hasattr(signal, "setitimer") or threading.current_thread() is not threading.main_thread():
        yield
        return

    is_over = False

    def stop(_number: int, frame: FrameType | None) -> None:
        if is_over:  # It comes again and again, so also while the last one is told.
            return
        while frame and Path(frame.f_code.co_filename) != rule.file:
            frame = frame.f_back
        raise _TooLong(f", line {frame.f_lineno}" if frame else "")

    seconds *= rule.times
    before = signal.signal(signal.SIGALRM, stop)
    others = signal.setitimer(signal.ITIMER_REAL, seconds, seconds)
    try:
        yield
        is_over = True
    except _TooLong as where:
        is_over = True
        raise SchemaError(
            f"{rule.rule.id}: it takes more than {seconds:g} s, and was at {rule.file}{where}. Look for a loop that "
            "does not end, such as one along links that lead back, or for a loop in a loop. "
            + core.how_to_ask(rule.rule.id, rule.times)
        ) from None
    finally:
        is_over = True
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
        signal.setitimer(signal.ITIMER_REAL, *others)
