"""Checks a rule with its own examples. The core draws them, also at other places on Earth, and compares."""

from __future__ import annotations

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.limit import within
from loxodrome.rules.load import Loaded
from loxodrome.rules.run import Judge
from loxodrome.rules.schema import Schema

#: For all examples of a rule. A sound one takes some milliseconds.
SECONDS = 10


def check(schema: Schema, rule: Loaded) -> list[str]:
    """Run a loaded rule's Python examples against the given schema.

    Return a list of differences, empty if none were found. Check that
    the rule actually supplies examples. Use `lox try` for compilation
    and a map run.
    """
    try:
        with within(SECONDS, rule):
            return _check(schema, rule)
    except SchemaError as wrong:
        return [str(wrong)]


def _check(schema: Schema, rule: Loaded) -> list[str]:
    judge = Judge(schema, rule)
    wrong: dict[int, str] = {}
    try:
        count = core.example_count(judge.number)
        for at in range(count):
            example = at * judge.examples // count
            # Once is enough to say for each.
            if example not in wrong and (said := _differs(judge, at)):
                wrong[example] = said
    except ValueError as error:
        return [str(error)]
    finally:
        judge.close()
    return list(wrong.values())


def _differs(judge: Judge, at: int) -> str:
    before = core.selected()
    try:
        drawn = core.example_open(judge.number, at)
    except ValueError as wrong:
        return str(wrong)
    try:
        things = core.subjects(judge.judges)
        # And again, backwards: a rule that keeps something can be right in one order only.
        for order in (things, things[::-1]):
            judge.some(order)
            if said := core.example_differs(judge.number, at):
                return said
        return ""
    finally:
        core.drop_map(drawn)
        core.select(before)


__all__ = ["check"]
