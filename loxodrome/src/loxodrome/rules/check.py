"""Checks a rule with its own examples. The core draws them, also at other places on Earth, and compares."""

from __future__ import annotations

from loxodrome.rules import core
from loxodrome.rules.errors import Diagnostic, SchemaError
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
    return [problem.message for problem in diagnostics(schema, rule)]


def diagnostics(schema: Schema, rule: Loaded) -> list[Diagnostic]:
    """Return each original sentence beside the reason for this refusal."""
    try:
        with within(SECONDS, rule):
            return _check(schema, rule)
    except SchemaError as wrong:
        return [Diagnostic.of(wrong, "ExampleRun")]


def _check(schema: Schema, rule: Loaded) -> list[Diagnostic]:
    try:
        judge = Judge(schema, rule)
    except SchemaError as wrong:
        return [Diagnostic.of(wrong, "Declaration")]
    differences: dict[int, Diagnostic] = {}
    try:
        try:
            count = core.example_count(judge.number)
        except ValueError as error:
            return [Diagnostic.of(error, "NoFailure" if judge.examples else "EmptySuite")]
        for at in range(count):
            example = at * judge.examples // count
            # Once is enough to say for each.
            if example not in differences and (said := _differs(judge, at)):
                differences[example] = said
    except ValueError as error:
        return [Diagnostic.of(error, "ExampleRun")]
    finally:
        judge.close()
    return list(differences.values())


def _differs(judge: Judge, at: int) -> Diagnostic | None:
    before = core.selected()
    try:
        drawn = core.example_open(judge.number, at)
    except ValueError as wrong:
        return Diagnostic.of(wrong, "Drawing")
    try:
        things = core.subjects(judge.judges)
        # And again, backwards: a rule that keeps something can be right in one order only.
        for order in (things, things[::-1]):
            judge.some(order)
            if said := core.example_problem(judge.number, at):
                return Diagnostic(*said)
        return None
    finally:
        core.drop_map(drawn)
        core.select(before)


__all__ = ["check"]
