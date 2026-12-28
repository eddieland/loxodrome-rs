from loxodrome.rules import (
    AtMost,
    Drawn,
    Example,
    Input,
    Length,
    Measured,
    also,
    draw,
    fails,
    mm,
    no_verdict,
    rule,
    setting,
)

from tests.frozen.kinds import Chute


@rule(
    "chute.run",
    version=1,
    limit=AtMost("max_start_mm", Length),
    numbers=[Input("min_run_mm", Length), AtMost("max_end_mm", Length)],
)
def chute_run(chute: Chute) -> Measured:
    """Both ends of a ride must be low enough."""
    if chute.geometry.length().rounded("mm") < setting("min_run_mm", Length):
        return Measured.nothing()
    also("max_end_mm", chute.geometry.height_at(chute.end()))
    return Measured(chute.geometry.height_at(chute.start()))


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
