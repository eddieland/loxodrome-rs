# `could_grow` with two comparisons
# line 30: could_grow takes a check with one comparison
# seen by mypy: no
from loxodrome.rules import Length, mm

from tests.park.kinds import Chute
from words import AtMost, Gap, Result, Skip, When, check, height_at, limit, rule, setting


@rule(
    "chute.run",
    version=1,
    severity="error",
    exceptions=[When(any_of=[{"staffed": True}, {"has_rail": True}], limits={"max_end_mm": mm(450)})],
)
def chute_run(
    chute: Chute,
    max_start_mm: AtMost[Length] = limit(
        mm(2000), round_to=mm(1), range=(mm(1500), mm(2500)), why="Height of the platform"
    ),
    max_end_mm: AtMost[Length] = limit(mm(300), round_to=mm(1), range=(mm(100), mm(500)), why="One step down"),
    min_run_mm: Length = setting(mm(1000), range=(mm(500), mm(1500)), why="Exclude short steps"),
) -> Result:
    """Both ends of a ride must be low enough."""
    ride = chute.length()
    if ride.rounded("mm") < min_run_mm:
        return Skip("short ride")
    end = height_at(chute, chute.end())
    start = height_at(chute, chute.start())
    return check(start <= max_start_mm, end <= max_end_mm, could_grow=Gap("missing_link", chute))
