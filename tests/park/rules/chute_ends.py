from typing import Any

from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, meters, mm, no_verdict, rule
from loxodrome.rules.rule import Drawn

from tests.park.kinds import Chute, Pit


@rule(
    "chute.ends",
    version=1,
    limit=AtMost("max_fall_mm", Length),
)
def chute_ends(chute: Chute) -> Measured:
    """A chute ends low over the sand.

    Deep sand allows for more, and water for half as much. Where it does not end in the pit, or there is no sand, others
    have to look.
    """
    pit = chute.into
    end = chute.end()
    if not pit.holds(end):
        return Measured.nothing()
    depth = pit.depth
    if depth is None:
        return Measured.nothing()
    height = chute.geometry.height_at(end)
    if chute.is_wet:
        height = height * 2
    return Measured(max(height - depth, mm(0))).at(end)


def _chute(height: float, **values: Any) -> Drawn:
    return draw(
        Chute, "C", geometry=[(0, 0, meters(2)), (4, 0, meters(height))], **{"into": "P", "is_wet": False, **values}
    )


def _pit(east: float, **values: Any) -> Drawn:
    around: list[tuple[float, float]] = [(east - 1, -1), (east + 1, -1), (east + 1, 1), (east - 1, 1)]
    return draw(Pit, "P", around, **{"depth": mm(200), **values})


EXAMPLES = [
    Example("Low enough", [_chute(0.5), _pit(4)]),
    Example("Too high", [_chute(0.6), _pit(4)], fails("C", mm(400), at=(4, 0))),
    Example("Lower than the sand is deep", [_chute(0.1), _pit(4)]),
    Example("Fast with water", [_chute(0.3, is_wet=True), _pit(4)], fails("C", mm(400), at=(4, 0))),
    Example("Its top is over the pit", [_chute(1), _pit(0)]),
    Example("There is no sand", [_chute(1), _pit(4, depth=None)]),
    Example(
        "Nobody looked for sand",
        [_chute(1), draw(Pit, "P", [(3, -1), (5, -1), (4, 1)])],
        no_verdict("C", "missing_value"),
    ),
    Example(
        "Nobody measured how high it is",
        [draw(Chute, "C", [(0, 0), (4, 0)], into="P", is_wet=False), _pit(4)],
        no_verdict("C", "missing_height"),
    ),
    Example("There is no such pit", [_chute(1)], no_verdict("C", "missing_thing")),
]
