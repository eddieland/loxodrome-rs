from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from tests.park.kinds import Angle, Chute, turns


@rule("chute.bend", version=1, limit=AtMost("max_bend_deg", Angle))
def chute_bend(chute: Chute) -> Measured:
    """How sharply does the chute turn at its sharpest corner?"""
    worst = Angle(0, "deg")
    at = chute.start()
    for corner, turn in turns(chute):
        if abs(turn) > worst:
            worst, at = abs(turn), corner
    return Measured(worst).at(at)


EXAMPLES = [
    Example("One piece", [draw(Chute, "C", [(0, 0), (10, 0)])]),
    Example("Just under", [draw(Chute, "C", [(0, 0), (10, 0), (10.05, 10)])]),
    Example(
        "Just over to the left",
        [draw(Chute, "C", [(0, 0), (10, 0), (10, 0), (9.95, 10)])],
        fails("C", Angle(90.286, "deg"), at=(10, 0)).within(Angle(5, "mdeg")),
    ),
    Example(
        "Back at the second corner",
        [draw(Chute, "C", [(0, 0), (10, 0), (14, -3), (10, 0)])],
        fails("C", Angle(180, "deg"), at=(14, -3)),
    ),
]
