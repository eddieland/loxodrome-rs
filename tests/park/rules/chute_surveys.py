from loxodrome.rules import AtMost, Example, Measured, Place, draw, emit, fails, meters, mm, near, rule

from tests.park.kinds import Chute, Frame, Slide, crossings


@rule("chute.surveys", version=1, limit=AtMost("max_missing"), reach=meters(1))
def chute_surveys(chute: Chute) -> Measured:
    """Mark each crossing over a frame where a survey is needed."""
    for frame in near(Frame, chute, meters(1)):
        for at in crossings(chute, frame):
            _survey(chute, frame, at)
    return Measured.nothing()


def _survey(chute: Chute, frame: Frame, at: Place) -> None:
    emit(frame, lambda: Measured(0 if chute.geometry.knows_height(at) else 1).at(at), at)


BEND = draw(Slide, "S", [(1, -1), (1, 0), (1, 1), (3, 1), (3, 0), (3, -1)])
EXAMPLES = [
    Example(
        "Two surveys needed",
        [draw(Chute, "C", [(0, 0), (1, 0), (3, 0), (4, 0)]), BEND],
        fails("C@S#1", 1, at=(1, 0)),
        fails("C@S#2", 1, at=(3, 0)),
    ),
    Example("Even zero is known", [draw(Chute, "C", geometry=[(0, 0, mm(0)), (4, 0, mm(0))]), BEND]),
]
