# `check`, `Pass` or `Fail` returned after `emit`
# line 23: this rule sends its answers with emit(…), so end it with Done()
# seen by mypy: no
from loxodrome.rules import meters, near

from tests.park.kinds import Chute, Frame, crossings
from words import Fail, Pass, Result, emit, knows_height, rule


@rule(
    "chute.surveys",
    version=1,
    reach=meters(1),
    severity="warning",
    why="Every crossing over a frame needs its own height survey.",
)
def chute_surveys(chute: Chute) -> Result:
    """Mark each crossing over a frame where a survey is needed."""
    for frame in near(Frame, chute, meters(1)):
        for place in crossings(chute, frame):
            known = knows_height(chute, place)
            emit(frame, Pass() if known else Fail("survey missing", at=place), along=place)
    return Pass()
