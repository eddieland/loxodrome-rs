from loxodrome.rules import (
    AtMost,
    Drawn,
    Example,
    Height,
    Length,
    Result,
    Skip,
    When,
    check,
    draw,
    fails,
    height_at,
    limit,
    mm,
    no_verdict,
    rule,
    setting,
)

from tests.park.kinds import Chute


@rule(
    "chute.run",
    version=1,
    severity="error",
    exceptions=[When(any_of=[{"staffed": True}, {"has_rail": True}], limits={"max_end_mm": mm(450)})],
)
def chute_run(
    chute: Chute,
    max_start_mm: AtMost[Height] = limit(
        mm(2000), round_to=mm(1), range=(mm(1500), mm(2500)), why="Height of the platform"
    ),
    max_end_mm: AtMost[Height] = limit(mm(300), round_to=mm(1), range=(mm(100), mm(500)), why="One step down"),
    min_run_mm: Length = setting(mm(1000), range=(mm(500), mm(1500)), why="Exclude short steps"),
) -> Result:
    """Both ends of a ride must be low enough."""
    ride = chute.length()
    if ride.rounded("mm") < min_run_mm:
        return Skip("short ride")
    end = height_at(chute, chute.end())
    start = height_at(chute, chute.start())
    return check(start <= max_start_mm, end <= max_end_mm)


def _ride(start: int, end: int, **flags: bool) -> Drawn:
    return draw(Chute, "C", geometry=[(0, 0, mm(start)), (2, 0, mm(end))], **flags)


def _alone(start: int, end: int) -> Drawn:
    return _ride(start, end, staffed=False, has_rail=False)


EXAMPLES = [
    Example("At both limits", [_alone(2000, 300)]),
    Example("High platform", [_alone(2001, 300)], fails("C", mm(2001), at=(0, 0)).breaking("max_start_mm")),
    Example("High exit", [_alone(1900, 301)], fails("C", mm(301), at=(0, 0)).breaking("max_end_mm")),
    Example("Both high", [_alone(2001, 301)], fails("C", mm(2001), at=(0, 0)).breaking("max_start_mm")),
    Example("Staff", [_ride(1800, 450, staffed=True)]),
    Example("Rail", [_ride(1800, 450, has_rail=True)]),
    Example("Either might help", [_ride(1800, 301)], no_verdict("C", "missing_value")),
    Example("Too high either way", [_ride(1800, 451)], fails("C", mm(451), at=(0, 0)).breaking("max_end_mm")),
    Example("Short step", [draw(Chute, "C", [(0, 0), (0.999, 0)])]),
    Example("Just long enough", [draw(Chute, "C", [(0, 0), (1, 0)])], no_verdict("C", "missing_height")),
]
