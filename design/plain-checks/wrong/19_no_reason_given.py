# `Fail` or `Skip` without a reason
# line 27: Skip needs its reason as a text: Skip("…")
# seen by mypy: yes
from loxodrome.rules import Length, mm

from tests.park.kinds import Chute
from words import AtMost, Result, Skip, When, check, height_at, limit, rule, setting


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
        return Skip()
    end = height_at(chute, chute.end())
    start = height_at(chute, chute.start())
    return check(start <= max_start_mm, end <= max_end_mm)
