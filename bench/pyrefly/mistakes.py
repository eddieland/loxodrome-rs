# ruff: noqa: E501
"""Ordinary mistakes of somebody who writes a rule, one in each. No check of loxodrome's own sees them first."""

START = """from typing import Any

from loxodrome.rules import AtMost, Length, Line, Measured, Place, Point, draw, meters, mm, near, no_verdict, rule

from tests.park.kinds import Chute, Frame, Pit, Post, Slide, Walk

"""


def rule(body: str, kind: str = "Pit", limit: str = 'AtMost("max_mm", Length)', back: str = "Measured") -> str:
    """Put a body into a rule."""
    lines = "\n".join("    " + line for line in body.splitlines())
    return f'{START}\n@rule("park.wrong", version=1, limit={limit})\ndef wrong(it: {kind}) -> {back}:\n    """Go wrong."""\n{lines}\n'


MISTAKES = {
    "A property that is not there": rule("return Measured(it.dept)"),
    "A property of another kind": rule("return Measured(it.depth or mm(0))", "Post"),
    "A value that can be missing": rule("return Measured(it.depth)"),
    "A missing value in a sum": rule("return Measured(it.depth + mm(1))"),
    "A bare number beside a length": rule("return Measured(it.length() + 5)", "Chute"),
    "A length compared with a number": rule(
        "if it.length() > 5:\n    return Measured(mm(1))\nreturn Measured(mm(2))", "Chute"
    ),
    "A weight for a length": rule("from tests.park.kinds import Weight\nreturn Measured(mm(1) + Weight(1, 'kg'))"),
    "A choice that does not exist": rule(
        'if it.age_group == "toddler":\n    return Measured(mm(1))\nreturn Measured(mm(2))', "Post"
    ),
    "A name that is not defined": rule("return Measured(depht)"),
    "A word that is not imported": rule("return Measured(it.length() + feet(1))", "Chute"),
    "A path without an answer": rule("if it.depth:\n    return Measured(it.depth)"),
    "A length instead of a measurement": rule("return mm(3)"),
    "Nearest asked of a drawing": rule("return Measured(mm(1)).at(it.geometry.nearest(it.start()))", "Chute"),
    "A drawn place where a place is needed": rule(
        "return Measured(it.start().distance_to(it.geometry.start()))", "Chute"
    ),
    "A method without its brackets": rule("return Measured(it.length)", "Chute"),
    "A loop over one link": rule("return Measured(len([p for p in it.into]))", "Chute", 'AtMost("max")'),
    "One of several links": rule("return Measured(it.posts.place().distance_to(it.start()))", "Frame"),
    "A helper without types": rule("return Measured(_half(it.length()))", "Chute")
    + "\n\ndef _half(a):\n    return a / 2\n",
    "A helper given the wrong thing": rule("return Measured(_deep(it.start()))", "Chute")
    + "\n\ndef _deep(pit: Pit) -> Length:\n    return pit.depth or mm(0)\n",
    "One argument too many": rule("return Measured(it.length(1))", "Chute"),
    "A text for a number": rule('return Measured(mm("3"))'),
    "An option that is misspelled": rule("return Measured(mm(1), exakt=True)"),
    "A list of anything": rule("found: list = []\nreturn Measured(len(found))", limit='AtMost("max")'),
    "An ignore that ignores nothing": rule("return Measured(mm(1))  # type: ignore[arg-type]"),
    "A value from outside that is anything": rule("import json\nx = json.loads('1')\nreturn x"),
    "A variable set in one branch only": rule("if it.depth:\n    deep = it.depth\nreturn Measured(deep)"),
    "A variable that changes its type": rule("best = mm(1)\nbest = 3\nreturn Measured(best)"),
    "None first, a length later": rule(
        "best = None\nfor post in it.posts:\n    best = post.place().distance_to(it.start())\nreturn Measured(best)",
        "Frame",
    ),
    "A comparison that is never true": rule(
        "if it.is_wet == 1.5 or it.into == 'P':\n    return Measured(mm(1))\nreturn Measured(mm(2))", "Chute"
    ),
    "A second function of the same name": rule("return Measured(_a())")
    + "\n\ndef _a() -> Length:\n    return mm(1)\n\n\ndef _a() -> Length:\n    return mm(2)\n",
}
