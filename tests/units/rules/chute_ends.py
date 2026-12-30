from typing import Any

from loxodrome.rules import (
    AtMost,
    Drawn,
    Example,
    Length,
    Result,
    Skip,
    check,
    draw,
    fails,
    limit,
    meters,
    mm,
    no_verdict,
    rule,
)

from tests.park.kinds import Chute, Pit


@rule("chute.ends", version=2, severity="error")
def chute_ends(
    chute: Chute,
    max_fall_mm: AtMost[Length] = limit(300 * mm, round_to=1 * mm, why="One lands on both feet"),
) -> Result:
    """A chute ends low over the sand.

    Deep sand allows for more, and water for half as much. Where it does not end in the pit, or there is no sand, others
    have to look.
    """
    pit = chute.into
    end = chute.end()
    if not pit.holds(end):
        return Skip("outside the pit")
    depth = pit.depth
    if depth is None:
        return Skip("no sand")
    height = chute.geometry.height_at(end)
    if chute.is_wet:
        height = height * 2
    return check(max(height - depth, Length.zero()) <= max_fall_mm, at=end)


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
    Example("There is no such pit", [_chute(1)], no_verdict("C", "schema")),
]
