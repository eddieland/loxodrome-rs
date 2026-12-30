from loxodrome.rules import (
    AtMost,
    Drawn,
    Example,
    Length,
    Result,
    Slope,
    check,
    draw,
    fails,
    limit,
    meters,
    mm,
    mm_per_m,
    no_verdict,
    rule,
    slope,
)

from tests.park.kinds import Chute


@rule("chute.steep", version=2, severity="warning")
def chute_steep(
    chute: Chute,
    max_grade_mm_per_m: AtMost[Slope] = limit(
        mm_per_m(700), round_to=1 * mm_per_m, why="Children reach the end sitting"
    ),
) -> Result:
    """No stretch of a chute falls or climbs too much for its length, seen from above.

    A stretch is from one drawn position to the next. A finding points at the start of the steepest one, and shows its
    end. A fall on the spot counts for one of 1 mm.
    """
    places = chute.places()
    best_rank = mm_per_m(-1)
    worst = Slope.zero()
    at, to = places[0], places[0]
    for one, next_one in zip(places, places[1:]):
        fall = abs(chute.geometry.height_at(next_one) - chute.geometry.height_at(one))
        grade = slope(fall, max(one.distance_to(next_one), mm(1)))
        # Keep the first segment of a tied rank and its full reading.
        rank = grade.rounded(mm_per_m)
        if rank > best_rank:
            best_rank, worst, at, to = rank, grade, one, next_one
    return check(worst <= max_grade_mm_per_m, at=at, to=to)


def _chute(*heights: Length) -> Drawn:
    """With a position each 2 m."""
    return draw(Chute, "C", geometry=[(2 * i, 0, z) for i, z in enumerate(heights)])


EXAMPLES = [
    Example("1.4 m on 2 m", [_chute(meters(1.4), meters(0))]),
    Example("2 mm more", [_chute(mm(1402), meters(0))], fails("C", mm_per_m(701), at=(0, 0), to=(2, 0))),
    Example(
        "Only its middle is steep",
        [_chute(meters(3), meters(2), meters(0), meters(0))],
        fails("C", mm_per_m(1000), at=(2, 0), to=(4, 0)),
    ),
    Example("Up is as steep as down", [_chute(meters(0), meters(2))], fails("C", mm_per_m(1000), at=(0, 0), to=(2, 0))),
    Example("Nobody measured its heights", [draw(Chute, "C", [(0, 0), (2, 0)])], no_verdict("C", "missing_height")),
]
