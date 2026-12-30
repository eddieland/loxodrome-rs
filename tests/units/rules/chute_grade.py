from loxodrome.rules import (
    AtMost,
    Example,
    Gap,
    Result,
    Slope,
    check,
    draw,
    fails,
    limit,
    mm,
    mm_per_m,
    no_verdict,
    rule,
    slope,
)

from tests.park.kinds import Chute


@rule("chute.grade", version=2, severity="error")
def chute_grade(
    chute: Chute,
    max_grade_mm_per_m: AtMost[Slope] = limit(
        mm_per_m(500), round_to=mm_per_m(1), why="A dry chute needs a gentle average slope"
    ),
) -> Result:
    """Check the average fall of a chute. A wet surface needs a separate survey."""
    if chute.is_wet:
        return Gap("cannot_measure", chute)
    fall = chute.geometry.height_at(chute.start()) - chute.geometry.height_at(chute.end())
    return check(slope(fall, chute.length()) <= max_grade_mm_per_m)


EXAMPLES = [
    Example(
        "A vertical drop and a wet chute do not hide a steep one",
        [
            draw(Chute, "A", geometry=[(0, 0, mm(500)), (0, 0, mm(0))], is_wet=False),
            draw(Chute, "B", [(0, 0), (1, 0)], is_wet=True),
            draw(Chute, "C", geometry=[(0, 0, mm(501)), (1, 0, mm(0))], is_wet=False),
        ],
        no_verdict("A", "schema"),
        no_verdict("B", "cannot_measure"),
        fails("C", mm_per_m(501), at=(0, 0)),
    ),
    Example("At the limit", [draw(Chute, "D", geometry=[(0, 0, mm(500)), (1, 0, mm(0))], is_wet=False)]),
    Example("No survey", [draw(Chute, "E", [(0, 0), (1, 0)])], no_verdict("E", "missing_value")),
]
