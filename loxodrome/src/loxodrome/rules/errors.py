"""What can go wrong, in words for the person who wrote the schema or the rule."""

from __future__ import annotations

import ast
import dis
import json
import linecache
import traceback
from collections.abc import Mapping
from pathlib import Path
from typing import TypeVar

_T = TypeVar("_T")


def unique_names(values: Mapping[str, _T] | None, error: type[Exception] = ValueError) -> dict[str, _T]:
    """Read each pair once, before a lookup can hide a repeated name."""
    result: dict[str, _T] = {}
    if values is not None:
        # Some mappings show only the first value in items().
        many = getattr(values, "getlist", None) or getattr(values, "getall", None)
        for key, value in values.items():
            if key in result or (callable(many) and len(many(key)) > 1):
                raise error(f"Repeated name {json.dumps(key)}. Give each name only once")
            result[key] = value
    return result


class SchemaError(Exception):
    """The schema, a rule or the data does not fit. Nothing is judged then, or this rule is set aside."""


class NoVerdict(Exception):
    """Signal a gap for one measurement.

    Give the reason and the affected thing, for example
    `raise NoVerdict("cannot_measure", tree)`. An unrecognised
    reason raises SchemaError.

    A rule seldom raises it by hand: reading what the data does not have does
    it. The reasons are

    - `missing_value`: this thing has no such value
    - `missing_link`: it has no such link
    - `missing_thing`: a link leads to something that is not on the map, or
      to a thing of a kind that it may not lead to
    - `missing_height`: a line has no heights
    - `too_short`: a line has no positions, or lies too far away
    - `arithmetic`: division by zero or a square root of a negative number
    - `cannot_measure`: the rule cannot measure this particular case
    - `not_in_data`: the map has nothing of the kind that has this property

    `near` can also give `beyond_reach`: it was asked from a thing that a link
    leads to, and that looks farther from what is judged than `reach`. No rule
    raises that by hand.

    To pass on one that you caught, `raise` it as it is: one of a measurement
    says more than these.
    """

    REASONS = (
        "missing_value",
        "missing_link",
        "missing_thing",
        "missing_height",
        "too_short",
        "not_in_data",
        "arithmetic",
        "cannot_measure",
    )

    def __init__(self, reason: str, about: object) -> None:
        if reason not in self.REASONS:
            raise SchemaError(f"there is no reason {reason!r}. There are: {', '.join(self.REASONS)}")
        super().__init__(reason, about)
        self.reason = reason
        self.about = about


def _divided_by_zero(error: Exception) -> bool:
    """Recognise division, including in a helper, without catching a user-raised exception."""
    if type(error) is not ZeroDivisionError:
        return False
    frame = error.__traceback__
    if frame is None:
        return False
    while frame.tb_next is not None:
        frame = frame.tb_next
    code = frame.tb_frame.f_code
    return dis.opname[code.co_code[frame.tb_lasti]].startswith(("BINARY_", "INPLACE_"))


WINDOW = "use a height profile and a positive finite window length, as in heights(line).change_over(m(5))"


def _window_argument(frame: traceback.FrameSummary) -> bool:
    """A unit can overflow while Python is still evaluating the argument."""
    if frame.lineno is None or frame.colno is None:
        return False
    source = "".join(linecache.getlines(frame.filename))
    if "change_over" not in source:
        return False
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    position = (frame.lineno, frame.colno)
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "change_over":
            for arg in call.args:
                if arg.end_lineno is None or arg.end_col_offset is None:
                    continue
                if (arg.lineno, arg.col_offset) <= position < (arg.end_lineno, arg.end_col_offset):
                    return True
    return False


NEAREST = (
    "Write slide.nearest(post.place()). Call nearest on the line itself and place() on the point itself. "
    "A drawing gives Ground where nearest needs Place."
)


def told(wrong: Exception | SystemExit) -> str:
    """A mistake in a file of the user: the last line of theirs that ran, and what Python says."""
    here = Path(__file__).parent
    lines = [line for line in traceback.extract_tb(wrong.__traceback__) if Path(line.filename).parent != here]
    lines = [line for line in lines if not {"site-packages", "importlib"} & set(Path(line.filename).parts)]
    where = f"{lines[-1].filename}:{lines[-1].lineno}: " if lines else ""
    text = f"{where}{type(wrong).__name__}: {wrong}"
    if isinstance(wrong, OverflowError) and lines and _window_argument(lines[-1]):
        return f"{where}OverflowError: {WINDOW}"
    if isinstance(wrong, AttributeError) and wrong.name == "nearest" and type(wrong.obj).__name__.startswith("GeoLine"):
        return f"{text}. {NEAREST}"
    return text
