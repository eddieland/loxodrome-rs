# `return` with nothing
# line 14: this path returns no answer
# seen by mypy: yes
from tests.park.kinds import Chute
from words import AtMost, Result, check, height_at, limit, rule


@rule("chute.grade", version=1, severity="error")
def chute_grade(
    chute: Chute, max_fall_mm_for_each_m: AtMost[int] = limit(500, why="A dry chute needs a gentle average slope")
) -> Result:
    """Check the average fall of a chute. A wet surface needs a separate survey."""
    if chute.is_wet:
        return
    fall = height_at(chute, chute.start()) - height_at(chute, chute.end())
    run = chute.length()
    grade = round(fall.count("mm") / run.count("m"))
    return check(grade <= max_fall_mm_for_each_m)
