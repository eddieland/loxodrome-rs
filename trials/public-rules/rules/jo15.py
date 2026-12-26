from kinds import Highway
from loxodrome.rules import AtMost, Example, Measured, NoVerdict, draw, fails, no_verdict, rule


@rule("trial.jo15", version=1, limit=AtMost("max_excess_lanes"))
def jo15(highway: Highway) -> Measured:
    """Directional lanes fit within the highway's total lane count.

    A missing directional tag contributes zero. An unreadable count is
    omitted from the row, so reading it gives no verdict.
    """
    forward = highway.forward
    backward = highway.backward
    if highway.lanes < 0 or (forward is not None and forward < 0) or (backward is not None and backward < 0):
        raise NoVerdict("missing_value", "lane counts")
    count = 0
    if forward is not None:
        count += forward
    if backward is not None:
        count += backward
    return Measured(count - highway.lanes)


WAY = [(0.0, 0.0), (12.0, 0.0)]

EXAMPLES = [
    Example("G: All lanes accounted for", [draw(Highway, "H", WAY, lanes=3, forward=2, backward=1)]),
    Example(
        "B: One excess lane",
        [draw(Highway, "H", WAY, lanes=3, forward=2, backward=2)],
        fails("H", 1, at=(0, 0)),
    ),
    Example(
        "M: No total",
        [draw(Highway, "H", WAY, forward=2, backward=1)],
        no_verdict("H", "missing_value"),
    ),
    Example("Neither direction tagged", [draw(Highway, "H", WAY, lanes=2, forward=None, backward=None)]),
    Example(
        "Backward alone exceeds the total by two",
        [draw(Highway, "H", WAY, lanes=1, forward=None, backward=3)],
        fails("H", 2, at=(0, 0)),
    ),
    Example("All lanes forward", [draw(Highway, "H", WAY, lanes=2, forward=2, backward=None)]),
    Example("One lane unassigned", [draw(Highway, "H", WAY, lanes=3, forward=1, backward=1)]),
    Example(
        "Malformed backward tag omitted even though forward alone exceeds the total",
        [draw(Highway, "H", WAY, lanes=1, forward=2)],
        no_verdict("H", "missing_value"),
    ),
    Example(
        "Malformed forward tag omitted, backward tag absent",
        [draw(Highway, "H", WAY, lanes=2, backward=None)],
        no_verdict("H", "missing_value"),
    ),
    Example(
        "Negative count", [draw(Highway, "H", WAY, lanes=1, forward=-1, backward=3)], no_verdict("H", "missing_value")
    ),
]
