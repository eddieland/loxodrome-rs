"""Optional clocks for bench/instant.py. Loaded only inside the disposable benchmark processes."""

from __future__ import annotations

import os
import subprocess
import sys
from time import monotonic_ns
from typing import Any

from loxodrome.rules import build, core
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import Loaded


def mark(name: str, value: float | None = None) -> None:
    """Append one timestamp or duration across the parent and compiler."""
    with open(os.environ["SAVE_TIMES"], "a") as clock:
        print(name, monotonic_ns() / 1e6 if value is None else value, file=clock)


def wrap(obj: Any, name: str, phase: str, stamp: bool = False) -> None:
    """Measure the original call or record its beginning."""
    call = getattr(obj, name)

    def measured(*args: Any, **kwargs: Any) -> Any:
        start = monotonic_ns()
        if stamp:
            mark(phase)
        answer = call(*args, **kwargs)
        if not stamp:
            mark(phase, (monotonic_ns() - start) / 1e6)
        return answer

    setattr(obj, name, measured)


class TimedRule:
    """Expose the lazy tree build separately from the first guest call."""

    make = core.WatchRule

    def __init__(self, layout: str, module: bytes, *args: Any) -> None:
        self.rule = self.make(layout, module, *args)
        self.layout, self.section = layout, core.rule_section(module)
        self.check, self.lay = self.rule.check, self.rule.lay
        wrap(self, "check", "examples")

    def judge(self, *args: Any) -> Any:
        """Force and time the spatial index once before judging."""
        if "LOX_TRACE" not in os.environ:
            handle = core.open_rule(self.layout, self.section, "", "")
            assert core.judge_near(handle, 0)
            core.drop_rule(handle)
        start = monotonic_ns()
        answer = self.rule.judge(*args)
        mark("judge", (monotonic_ns() - start) / 1e6)
        return answer


if sys.argv[0] == "-m":
    mark("worker")
    wrap(Builds, "stage", "stage")
    wrap(Builds, "_make", "rust")
    if hasattr(core, "finish_rule"):
        wrap(core, "finish_rule", "finish")
    wrap(build, "Use", "lower")
    wrap(Loaded, "said", "lower")
    wrap(core, "command", "compile")
    if sys.argv[-2].endswith(".ts"):
        wrap(subprocess, "run", "ts")
else:
    from loxodrome.rules import watch

    wrap(watch._Watch, "evaluate", "evaluate", True)
    wrap(watch, "_diff", "output", True)
    wrap(subprocess.Popen, "__init__", "launch", True)
    wrap(core, "edit", "load")
    wrap(core, "judge_near", "tree")
    wrap(core, "Measures", "module")
    core.WatchRule = TimedRule
    wrap(core, "WatchRule", "module")
    wrap(watch, "_loop", "ready", True)
