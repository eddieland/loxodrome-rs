from loxodrome.rules import (
    AtMost,
    Example,
    Gap,
    Result,
    check,
    draw,
    fails,
    height_at,
    limit,
    mm,
    no_verdict,
    rule,
)

from tests.park.kinds import Chute


@rule("chute.grade", version=1, severity="error")
def chute_grade(
    chute: Chute, max_fall_mm_for_each_m: AtMost[int] = limit(500, why="A dry chute needs a gentle average slope")
) -> Result:
    """Check the average fall of a chute. A wet surface needs a separate survey."""
    if chute.is_wet:
        return Gap("cannot_measure", chute)
    fall = height_at(chute, chute.start()) - height_at(chute, chute.end())
    run = chute.length()
    grade = round(fall.count("mm") / run.count("m"))
    return check(grade <= max_fall_mm_for_each_m)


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
        fails("C", 501, at=(0, 0)),
    ),
    Example("At the limit", [draw(Chute, "D", geometry=[(0, 0, mm(500)), (1, 0, mm(0))], is_wet=False)]),
    Example("No survey", [draw(Chute, "E", [(0, 0), (1, 0)])], no_verdict("E", "missing_value")),
]
