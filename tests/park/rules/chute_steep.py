from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, meters, mm, no_verdict, rule
from loxodrome.rules.rule import Drawn

from tests.park.kinds import Chute


@rule(
    "chute.steep",
    version=1,
    limit=AtMost("max_fall_mm_for_each_m"),
)
def chute_steep(chute: Chute) -> Measured:
    """No stretch of a chute falls or climbs too much for its length, seen from above.

    A stretch is from one drawn position to the next. A finding points at the start of the steepest one, and shows its
    end. A fall on the spot counts for one of 1 mm.
    """
    places = chute.places()
    worst = -1
    at, to = places[0], places[0]
    for one, next_one in zip(places, places[1:]):
        fall = abs(next_one.height() - one.height())
        steep = round(fall.part_of(max(one.distance_to(next_one), mm(1))) * 1000)
        if steep > worst:
            worst, at, to = steep, one, next_one
    return Measured(worst).at(at).show(to=to)


def _chute(*heights: Length) -> Drawn:
    """With a position each 2 m."""
    return draw(Chute, "C", [(2.0 * at, 0) for at in range(len(heights))], heights=list(heights))


EXAMPLES = [
    Example("1.4 m on 2 m", [_chute(meters(1.4), meters(0))]),
    Example(
        "Same slope over 2 m and 200 mm",
        [_chute(mm(1402), meters(0)), draw(Chute, "short", [(0, 0), (0.2, 0)], heights=[mm(140.2), mm(0)])],
        fails("C", 701, at=(0, 0), to=(2, 0)),
        fails("short", 701, at=(0, 0), to=(0.2, 0)),
    ),
    Example(
        "Only its middle is steep",
        [_chute(meters(3), meters(2), meters(0), meters(0))],
        fails("C", 1000, at=(2, 0), to=(4, 0)),
    ),
    Example("Up is as steep as down", [_chute(meters(0), meters(2))], fails("C", 1000, at=(0, 0), to=(2, 0))),
    Example("Nobody measured its heights", [draw(Chute, "C", [(0, 0), (2, 0)])], no_verdict("C", "missing_height")),
]
