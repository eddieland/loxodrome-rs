# a path without an answer
# line 18: the rule can end here without an answer. Return one on every path
# seen by mypy: yes
from tests.park.kinds import Chute
from words import AtMost, Gap, Result, check, height_at, limit, rule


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
    if grade > 0:
        return check(grade <= max_fall_mm_for_each_m)
