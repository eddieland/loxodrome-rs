from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, heights, meters, mm, no_verdict, rule

from tests.park.kinds import Chute


@rule(
    "chute.over",
    version=1,
    limit=AtMost("max_fall_mm", Length),
)
def chute_over(chute: Chute) -> Measured:
    """Limit the fall over exactly five meters."""
    fall = heights(chute).change_over(meters(5)).min()
    return Measured(max(mm(0) - fall.value, mm(0))).at(fall.at).show(to=fall.beside)


EXAMPLES = [
    Example(
        "First window ending at the foot",
        [draw(Chute, "C", geometry=[(0, 0, mm(800)), (3, 0, mm(800)), (7, 0, mm(0)), (10, 0, mm(0))])],
        fails("C", mm(800), at=(2, 0), to=(7, 0)),
    ),
    Example("Uphill", [draw(Chute, "C", geometry=[(0, 0, mm(0)), (6, 0, mm(800))])]),
    Example("Short", [draw(Chute, "C", [(0, 0), (4, 0)])], no_verdict("C", "too_short")),
    Example("Missing height", [draw(Chute, "C", [(0, 0), (6, 0)])], no_verdict("C", "missing_height")),
]
